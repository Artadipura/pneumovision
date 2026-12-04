"""ONNX inference, risk banding and CAM overlay rendering."""

import base64
import math
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path
from typing import Self

import numpy as np
import onnxruntime as ort
from PIL import Image

from api.config import Settings
from api.metadata import BandSpec, Metadata, load_metadata
from api.preprocess import preprocess

INPUT_NAME = "image"
OUTPUT_NAMES = ("logit", "cam")
# Matches the notebook's CAM figure (jet colormap at alpha 0.35 over the model input).
OVERLAY_ALPHA = 0.35


class ModelContractError(RuntimeError):
    pass


@dataclass(frozen=True)
class Band:
    index: int
    label: str
    observed_rate: float | None


@dataclass(frozen=True)
class Prediction:
    band: Band
    variant: str
    overlay_png: str  # base64-encoded PNG


@dataclass(frozen=True)
class ModelOutput:
    logit: float
    cam: np.ndarray  # float32 [7, 7], non-negative


def sigmoid(z: float) -> float:
    if z >= 0:
        return 1.0 / (1.0 + math.exp(-z))
    e = math.exp(z)
    return e / (1.0 + e)


def assign_band(probability: float, bands: BandSpec) -> Band:
    if probability >= bands.high:
        index = 2
    elif probability >= bands.low:
        index = 1
    else:
        index = 0
    return Band(index=index, label=bands.labels[index], observed_rate=bands.observed_rates[index])


class Model:
    def __init__(self, path: Path) -> None:
        options = ort.SessionOptions()
        options.log_severity_level = 3
        self._session = ort.InferenceSession(str(path), sess_options=options, providers=["CPUExecutionProvider"])
        self._check_signature()

    def run(self, tensor: np.ndarray) -> ModelOutput:
        logit, cam = self._session.run(list(OUTPUT_NAMES), {INPUT_NAME: tensor})
        return ModelOutput(logit=float(logit[0]), cam=np.asarray(cam[0], dtype=np.float32))

    def _check_signature(self) -> None:
        inputs = [i.name for i in self._session.get_inputs()]
        outputs = {o.name for o in self._session.get_outputs()}
        if inputs != [INPUT_NAME] or not set(OUTPUT_NAMES) <= outputs:
            raise ModelContractError(f"model must take {INPUT_NAME!r} and return {OUTPUT_NAMES}; got {inputs} -> {outputs}")


def render_overlay(pixels: np.ndarray, cam: np.ndarray) -> bytes:
    heat = _upsample(_normalise(cam), pixels.shape)
    gray = np.repeat(pixels[..., None].astype(np.float32), 3, axis=2)
    blended = (1 - OVERLAY_ALPHA) * gray + OVERLAY_ALPHA * 255 * _jet(heat)
    buffer = BytesIO()
    Image.fromarray(np.clip(np.rint(blended), 0, 255).astype(np.uint8)).save(buffer, format="PNG", optimize=True)
    return buffer.getvalue()


def _normalise(cam: np.ndarray) -> np.ndarray:
    cam = np.nan_to_num(np.maximum(cam, 0), nan=0.0, posinf=0.0).astype(np.float32)
    return cam / (cam.max() + 1e-8)


def _upsample(cam: np.ndarray, shape: tuple[int, ...]) -> np.ndarray:
    height, width = shape
    resized = Image.fromarray(cam).resize((width, height), Image.BILINEAR)
    return np.clip(np.asarray(resized, dtype=np.float32), 0.0, 1.0)


def _jet(x: np.ndarray) -> np.ndarray:
    """Piecewise-linear approximation of matplotlib's jet, without the matplotlib dependency."""
    channels = [np.clip(1.5 - np.abs(4 * x - offset), 0.0, 1.0) for offset in (3, 2, 1)]
    return np.stack(channels, axis=-1)


class Predictor:
    def __init__(self, metadata: Metadata, model: Model) -> None:
        self._metadata = metadata
        self._model = model

    @classmethod
    def from_settings(cls, settings: Settings) -> Self:
        return cls(load_metadata(settings.metadata_path), Model(settings.model_path))

    @property
    def metadata(self) -> Metadata:
        return self._metadata

    @property
    def variant(self) -> str:
        return self._metadata.variant

    def predict(self, data: bytes) -> Prediction:
        image = preprocess(data, self._metadata.input)
        output = self._model.run(image.tensor)
        band = assign_band(sigmoid(output.logit), self._metadata.bands)
        overlay = base64.b64encode(render_overlay(image.pixels, output.cam)).decode("ascii")
        return Prediction(band=band, variant=self.variant, overlay_png=overlay)

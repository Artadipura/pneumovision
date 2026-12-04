import base64
from io import BytesIO
from pathlib import Path

import numpy as np
import onnx
import pytest
from onnx import TensorProto, helper
from PIL import Image

from api.config import Settings
from api.inference import Model, ModelContractError, Predictor, assign_band, render_overlay, sigmoid
from api.metadata import BandSpec, Metadata, load_metadata
from api.preprocess import preprocess
from scripts.make_dummy_artefacts import DUMMY_METADATA
from tests.images import jpeg_bytes, solid_png

BANDS = BandSpec(labels=("a", "b", "c"), low=0.3, high=0.7, observed_rates=(0.05, 0.62, None), observed_counts=(120, 80, 0))


@pytest.fixture(scope="module")
def metadata(dummy_artefacts: Path) -> Metadata:
    return load_metadata(dummy_artefacts / "metadata.json")


@pytest.fixture(scope="module")
def model(dummy_artefacts: Path) -> Model:
    return Model(dummy_artefacts / "pneumovision.onnx")


@pytest.mark.parametrize(
    ("probability", "index"),
    [(0.0, 0), (0.2999, 0), (0.3, 1), (0.5, 1), (0.6999, 1), (0.7, 2), (1.0, 2)],
)
def test_band_boundaries_follow_metadata_rule(probability: float, index: int) -> None:
    band = assign_band(probability, BANDS)
    assert band.index == index
    assert band.label == BANDS.labels[index]
    assert band.observed_rate == BANDS.observed_rates[index]


def test_band_with_no_observations_has_null_rate() -> None:
    assert assign_band(0.9, BANDS).observed_rate is None


def test_equal_thresholds_collapse_middle_band() -> None:
    bands = BandSpec(labels=("a", "b", "c"), low=0.5, high=0.5, observed_rates=(0.1, None, 0.9), observed_counts=(5, 0, 5))
    assert assign_band(0.4999, bands).index == 0
    assert assign_band(0.5, bands).index == 2


@pytest.mark.parametrize("z", [-1000.0, -30.0, 0.0, 30.0, 1000.0])
def test_sigmoid_is_stable(z: float) -> None:
    p = sigmoid(z)
    assert 0.0 <= p <= 1.0
    assert sigmoid(-z) == pytest.approx(1.0 - p, abs=1e-12)


def test_model_output_shapes(model: Model, metadata: Metadata) -> None:
    out = model.run(preprocess(solid_png(300, 300, 128), metadata.input).tensor)
    assert isinstance(out.logit, float)
    assert out.cam.shape == (7, 7) and out.cam.dtype == np.float32


@pytest.mark.parametrize(("pixel", "expected_band"), [(0, 0), (128, 1), (255, 2)])
def test_dummy_model_spans_all_bands(model: Model, metadata: Metadata, pixel: int, expected_band: int) -> None:
    out = model.run(preprocess(solid_png(300, 300, pixel), metadata.input).tensor)
    assert assign_band(sigmoid(out.logit), metadata.bands).index == expected_band


def test_rejects_model_with_wrong_signature(tmp_path: Path) -> None:
    x = helper.make_tensor_value_info("input", TensorProto.FLOAT, [1, 3, 224, 224])
    y = helper.make_tensor_value_info("output", TensorProto.FLOAT, [1, 3, 224, 224])
    graph = helper.make_graph([helper.make_node("Identity", ["input"], ["output"])], "wrong", [x], [y])
    model = helper.make_model(graph, opset_imports=[helper.make_opsetid("", 17)])
    model.ir_version = 8
    path = tmp_path / "wrong.onnx"
    onnx.save(model, path)
    with pytest.raises(ModelContractError):
        Model(path)


def _decode_png(data: bytes) -> Image.Image:
    image = Image.open(BytesIO(data))
    assert image.format == "PNG"
    return image


@pytest.mark.parametrize(
    "cam",
    [
        pytest.param(np.random.default_rng(0).random((7, 7), dtype=np.float32), id="random"),
        pytest.param(np.zeros((7, 7), dtype=np.float32), id="all-zero"),
        pytest.param(np.full((7, 7), np.nan, dtype=np.float32), id="nan"),
    ],
)
def test_overlay_is_rgb_png_of_model_input_size(cam: np.ndarray) -> None:
    pixels = np.full((224, 224), 100, dtype=np.uint8)
    image = _decode_png(render_overlay(pixels, cam))
    assert image.mode == "RGB" and image.size == (224, 224)


def test_overlay_without_activation_is_tinted_gray() -> None:
    pixels = np.full((224, 224), 100, dtype=np.uint8)
    rgb = np.asarray(_decode_png(render_overlay(pixels, np.zeros((7, 7), dtype=np.float32))))
    assert np.all(rgb[..., 0] < rgb[..., 2]), "zero activation maps to the blue end of jet"


def test_overlay_highlights_the_activated_region() -> None:
    cam = np.zeros((7, 7), dtype=np.float32)
    cam[0, 0] = 1.0
    rgb = np.asarray(_decode_png(render_overlay(np.full((224, 224), 100, dtype=np.uint8), cam))).astype(int)
    assert rgb[5, 5, 0] > rgb[5, 5, 2], "hot corner is red"
    assert rgb[200, 200, 2] > rgb[200, 200, 0], "cold corner is blue"


def test_predictor_end_to_end(dummy_artefacts: Path) -> None:
    predictor = Predictor.from_settings(Settings(artefact_dir=dummy_artefacts, max_upload_bytes=1))
    prediction = predictor.predict(jpeg_bytes(800, 700, "RGB"))
    assert prediction.variant == "v2"
    assert prediction.band.label in DUMMY_METADATA["bands"]["labels"]
    overlay = _decode_png(base64.b64decode(prediction.overlay_png, validate=True))
    assert overlay.size == (224, 224)


def test_predictor_reports_null_rate_for_empty_band(dummy_artefacts: Path) -> None:
    predictor = Predictor.from_settings(Settings(artefact_dir=dummy_artefacts, max_upload_bytes=1))
    prediction = predictor.predict(solid_png(300, 300, 255))
    assert prediction.band.index == 2
    assert prediction.band.observed_rate is None

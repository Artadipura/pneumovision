"""PRD §10 model contract, checked against the dummy and, when present, the shipped artefacts."""

import json
from pathlib import Path

import numpy as np
import onnxruntime as ort
import pytest

from tests.conftest import REAL_ARTEFACTS

REQUIRED_METADATA_KEYS = {"variant", "input", "bands", "calibration", "evaluation", "limitations"}
REQUIRED_INPUT_KEYS = {"size", "crop", "mean", "std"}
REQUIRED_BAND_KEYS = {"labels", "low", "high", "observed"}
CAM_SIZE = 7


@pytest.fixture(params=["dummy", "shipped"])
def artefact_dir(request: pytest.FixtureRequest) -> Path:
    if request.param == "dummy":
        return request.getfixturevalue("dummy_artefacts")
    if not (REAL_ARTEFACTS / "pneumovision.onnx").exists():
        pytest.skip("shipped artefacts not present in api/artefacts/")
    return REAL_ARTEFACTS


def _load_metadata(artefact_dir: Path) -> dict:
    return json.loads((artefact_dir / "metadata.json").read_text(encoding="utf-8"))


def _session(artefact_dir: Path) -> ort.InferenceSession:
    return ort.InferenceSession(str(artefact_dir / "pneumovision.onnx"), providers=["CPUExecutionProvider"])


def test_metadata_has_required_keys(artefact_dir: Path) -> None:
    metadata = _load_metadata(artefact_dir)
    assert REQUIRED_METADATA_KEYS <= metadata.keys()
    assert REQUIRED_INPUT_KEYS <= metadata["input"].keys()
    assert REQUIRED_BAND_KEYS <= metadata["bands"].keys()


def test_input_signature(artefact_dir: Path) -> None:
    size = _load_metadata(artefact_dir)["input"]["size"]
    (image,) = _session(artefact_dir).get_inputs()
    assert image.name == "image"
    assert image.type == "tensor(float)"
    assert len(image.shape) == 4
    assert not isinstance(image.shape[0], int), "batch axis must be dynamic"
    assert image.shape[1:] == [3, size, size]


def test_output_signature(artefact_dir: Path) -> None:
    outputs = {o.name: o for o in _session(artefact_dir).get_outputs()}
    assert outputs.keys() == {"logit", "cam"}
    assert outputs["logit"].type == outputs["cam"].type == "tensor(float)"
    assert len(outputs["logit"].shape) == 1
    assert outputs["cam"].shape[1:] == [CAM_SIZE, CAM_SIZE]


def test_batch_of_two_runs(artefact_dir: Path) -> None:
    size = _load_metadata(artefact_dir)["input"]["size"]
    batch = np.random.default_rng(0).standard_normal((2, 3, size, size)).astype(np.float32)
    logit, cam = _session(artefact_dir).run(["logit", "cam"], {"image": batch})
    assert logit.shape == (2,) and logit.dtype == np.float32
    assert cam.shape == (2, CAM_SIZE, CAM_SIZE) and cam.dtype == np.float32
    assert np.all(cam >= 0)

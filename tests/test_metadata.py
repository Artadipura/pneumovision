import copy
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from api.config import ARTEFACT_DIR_ENV, MAX_UPLOAD_BYTES_ENV, load_settings
from api.metadata import CropBox, MetadataError, load_metadata, parse_metadata
from scripts.make_dummy_artefacts import DUMMY_METADATA

Mutation = Callable[[dict[str, Any]], None]


def _mutated(mutate: Mutation) -> dict[str, Any]:
    raw = copy.deepcopy(DUMMY_METADATA)
    mutate(raw)
    return raw


def test_loads_dummy_metadata(dummy_artefacts: Path) -> None:
    metadata = load_metadata(dummy_artefacts / "metadata.json")
    assert metadata.variant == "v2"
    assert metadata.input.size == 224
    assert metadata.input.crop == CropBox(top=22, bottom=213, left=22, right=202)
    assert metadata.input.crop.as_pil_box() == (22, 22, 202, 213)
    assert metadata.bands.labels == ("tidak terlihat indikasi", "perlu diperiksa", "indikasi kuat")
    assert (metadata.bands.low, metadata.bands.high) == (0.3, 0.7)
    assert metadata.bands.observed_rates == (0.05, 0.62, None)
    assert metadata.bands.observed_counts == (120, 80, 0)
    assert metadata.evaluation.v2.roc_auc == 0.96
    assert metadata.evaluation.size_only.sensitivity is None
    assert (metadata.cam_central_share.v1, metadata.cam_central_share.v2) == (0.47, 0.68)
    assert len(metadata.limitations) == 2


def test_optional_evaluation_entries_may_be_absent() -> None:
    raw = _mutated(lambda m: (m["evaluation"].pop("v1 (edges masked)"), m.pop("cam_central_share")))
    metadata = parse_metadata(raw)
    assert metadata.evaluation.v1_edges_masked is None
    assert metadata.cam_central_share.v1 is None


def test_dummy_flag_defaults_to_false() -> None:
    assert parse_metadata(DUMMY_METADATA).dummy is True
    assert parse_metadata(_mutated(lambda m: m.pop("dummy"))).dummy is False


def test_crop_may_be_null() -> None:
    raw = _mutated(lambda m: m["input"].update(crop=None))
    assert parse_metadata(raw).input.crop is None


@pytest.mark.parametrize(
    "mutate",
    [
        pytest.param(lambda m: m.pop("variant"), id="missing-variant"),
        pytest.param(lambda m: m["input"].pop("mean"), id="missing-mean"),
        pytest.param(lambda m: m["input"].update(size=0), id="zero-size"),
        pytest.param(lambda m: m["input"].update(std=[0.2, 0.0, 0.2]), id="zero-std"),
        pytest.param(lambda m: m["input"].update(mean=[0.5, 0.5]), id="two-channel-mean"),
        pytest.param(lambda m: m["input"]["crop"].update(right=300), id="crop-out-of-bounds"),
        pytest.param(lambda m: m["input"]["crop"].update(top=213), id="crop-empty"),
        pytest.param(lambda m: m["bands"].update(labels=["a", "b"]), id="two-labels"),
        pytest.param(lambda m: m["bands"].update(low=0.8), id="low-above-high"),
        pytest.param(lambda m: m["bands"].update(high=1.5), id="high-above-one"),
        pytest.param(lambda m: m["bands"]["observed"].pop("perlu diperiksa"), id="observed-missing-band"),
        pytest.param(
            lambda m: m["bands"]["observed"]["perlu diperiksa"].update(pneumonia_rate=1.2), id="rate-above-one"
        ),
        pytest.param(lambda m: m["bands"]["observed"]["perlu diperiksa"].update(n=-1), id="negative-count"),
        pytest.param(lambda m: m.pop("evaluation"), id="missing-evaluation"),
        pytest.param(lambda m: m["evaluation"]["v2"].update(roc_auc=1.3), id="auc-above-one"),
        pytest.param(lambda m: m["evaluation"]["v2"].pop("roc_auc"), id="missing-auc"),
        pytest.param(lambda m: m.update(limitations=[]), id="empty-limitations"),
        pytest.param(lambda m: m.update(limitations="one string"), id="string-limitations"),
        pytest.param(lambda m: m.update(dummy="yes"), id="non-bool-dummy"),
    ],
)
def test_rejects_invalid_metadata(mutate: Mutation) -> None:
    with pytest.raises(MetadataError):
        parse_metadata(_mutated(mutate))


def test_unreadable_file_raises_metadata_error(tmp_path: Path) -> None:
    path = tmp_path / "metadata.json"
    path.write_text("{not json", encoding="utf-8")
    with pytest.raises(MetadataError):
        load_metadata(path)
    with pytest.raises(MetadataError):
        load_metadata(tmp_path / "absent.json")


def test_settings_defaults(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(ARTEFACT_DIR_ENV, raising=False)
    monkeypatch.delenv(MAX_UPLOAD_BYTES_ENV, raising=False)
    settings = load_settings()
    assert settings.artefact_dir.parts[-2:] == ("api", "artefacts")
    assert settings.max_upload_bytes == 4 * 1024 * 1024


def test_settings_from_env(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv(ARTEFACT_DIR_ENV, str(tmp_path))
    monkeypatch.setenv(MAX_UPLOAD_BYTES_ENV, "1024")
    settings = load_settings()
    assert settings.metadata_path == tmp_path / "metadata.json"
    assert settings.max_upload_bytes == 1024


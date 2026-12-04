import json
from typing import Any

import pytest
from fastapi.testclient import TestClient

from scripts.make_dummy_artefacts import DUMMY_METADATA
from tests.conftest import REAL_ARTEFACTS

TOP_LEVEL_KEYS = {"variant", "bands", "evaluation", "cam_central_share", "limitations"}
EVALUATION_FIELDS = {"v1": "v1", "v2": "v2", "v1_edges_masked": "v1 (edges masked)", "size_only": "size-only shortcut"}
PRIVATE_KEYS = {"low", "high", "threshold", "calibration", "a", "b", "logit", "probability"}


def _all_keys(node: Any) -> set[str]:
    if isinstance(node, dict):
        return set(node) | {k for value in node.values() for k in _all_keys(value)}
    if isinstance(node, list):
        return {k for item in node for k in _all_keys(item)}
    return set()


def _assert_matches_metadata(body: dict[str, Any], metadata: dict[str, Any]) -> None:
    assert body.keys() == TOP_LEVEL_KEYS
    assert body["variant"] == metadata["variant"]
    labels = metadata["bands"]["labels"]
    assert [band["label"] for band in body["bands"]] == labels
    for band in body["bands"]:
        observed = metadata["bands"]["observed"][band["label"]]
        assert band["n"] == observed["n"]
        assert band["observed_rate"] == observed["pneumonia_rate"]
    for field, key in EVALUATION_FIELDS.items():
        assert body["evaluation"][field]["roc_auc"] == pytest.approx(metadata["evaluation"][key]["roc_auc"])
    assert body["limitations"] == metadata["limitations"]
    assert not _all_keys(body) & PRIVATE_KEYS, "thresholds and calibration must stay private (F6)"


def test_model_info_from_dummy(client: TestClient) -> None:
    response = client.get("/api/model-info")
    assert response.status_code == 200
    assert response.headers["cache-control"] == "public, max-age=300"
    body = response.json()
    _assert_matches_metadata(body, DUMMY_METADATA)
    assert body["bands"][2] == {"label": "indikasi kuat", "n": 0, "observed_rate": None}
    assert body["evaluation"]["size_only"] == {"roc_auc": 0.88, "sensitivity": None, "specificity": None}


def test_model_info_from_shipped_artefacts(real_client: TestClient) -> None:
    metadata = json.loads((REAL_ARTEFACTS / "metadata.json").read_text(encoding="utf-8"))
    _assert_matches_metadata(real_client.get("/api/model-info").json(), metadata)


def test_model_info_is_get_only(client: TestClient) -> None:
    assert client.post("/api/model-info").status_code == 405

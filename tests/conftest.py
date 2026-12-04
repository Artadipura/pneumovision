from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from api import index
from api.config import ARTEFACT_DIR_ENV, MAX_UPLOAD_BYTES_ENV
from scripts.make_dummy_artefacts import build_dummy_artefacts

REPO_ROOT = Path(__file__).resolve().parent.parent
REAL_ARTEFACTS = REPO_ROOT / "api" / "artefacts"


def reset_app_caches() -> None:
    index.get_settings.cache_clear()
    index.get_predictor.cache_clear()


def make_client(monkeypatch: pytest.MonkeyPatch, artefacts: Path, max_bytes: int | None = None) -> TestClient:
    monkeypatch.setenv(ARTEFACT_DIR_ENV, str(artefacts))
    if max_bytes is None:
        monkeypatch.delenv(MAX_UPLOAD_BYTES_ENV, raising=False)
    else:
        monkeypatch.setenv(MAX_UPLOAD_BYTES_ENV, str(max_bytes))
    reset_app_caches()
    return TestClient(index.app)


@pytest.fixture(scope="session")
def dummy_artefacts(tmp_path_factory: pytest.TempPathFactory) -> Path:
    return build_dummy_artefacts(tmp_path_factory.mktemp("artefacts"))


@pytest.fixture
def client(monkeypatch: pytest.MonkeyPatch, dummy_artefacts: Path) -> Iterator[TestClient]:
    with make_client(monkeypatch, dummy_artefacts) as c:
        yield c
    reset_app_caches()


@pytest.fixture
def real_client(monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    if not (REAL_ARTEFACTS / "pneumovision.onnx").exists():
        pytest.skip("shipped artefacts not present in api/artefacts/")
    with make_client(monkeypatch, REAL_ARTEFACTS) as c:
        yield c
    reset_app_caches()

import base64
import tempfile
from collections.abc import Iterator
from io import BytesIO
from pathlib import Path

import pytest
import starlette.formparsers
from fastapi.testclient import TestClient
from PIL import Image

from api import index
from scripts.make_dummy_artefacts import DUMMY_METADATA
from tests.conftest import make_client, reset_app_caches
from tests.images import encode, jpeg_bytes, png_bytes, solid_png

RESPONSE_KEYS = {"band", "band_index", "observed_rate", "variant", "overlay_png"}
SMALL_LIMIT = 200_000


@pytest.fixture
def small_limit_client(monkeypatch: pytest.MonkeyPatch, dummy_artefacts: Path) -> Iterator[TestClient]:
    with make_client(monkeypatch, dummy_artefacts, SMALL_LIMIT) as c:
        yield c
    reset_app_caches()


def _upload(client: TestClient, data: bytes, filename: str = "xray.jpg", field: str = "file"):
    return client.post("/api/predict", files={field: (filename, data, "application/octet-stream")})


def _assert_indonesian_error(response, status: int) -> None:
    assert response.status_code == status
    body = response.json()
    assert body.keys() == {"detail"}
    assert isinstance(body["detail"], str) and body["detail"]


def _padded_png(total_size: int) -> bytes:
    data = png_bytes(300, 300)
    assert len(data) <= total_size
    return data + b"\x00" * (total_size - len(data))


def test_health(client: TestClient) -> None:
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "model": "v2", "dummy": True}


def test_health_reports_shipped_artefacts_as_not_dummy(real_client: TestClient) -> None:
    assert real_client.get("/api/health").json()["dummy"] is False


def test_startup_warns_when_serving_dummy_artefacts(
    monkeypatch: pytest.MonkeyPatch, dummy_artefacts: Path, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level("WARNING", logger="pneumovision"), make_client(monkeypatch, dummy_artefacts):
        pass
    reset_app_caches()
    assert "DUMMY artefacts" in caplog.text


@pytest.mark.parametrize(
    ("data", "filename"),
    [
        pytest.param(jpeg_bytes(900, 800, "RGB"), "xray.jpg", id="jpeg"),
        pytest.param(png_bytes(600, 500, "L"), "xray.png", id="png"),
        pytest.param(png_bytes(600, 500, "L"), "misleading-name.gif", id="filename-ignored"),
    ],
)
def test_predict_returns_prd_schema(client: TestClient, data: bytes, filename: str) -> None:
    response = _upload(client, data, filename)
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    body = response.json()
    assert body.keys() == RESPONSE_KEYS, "no probability or logit may leave the API (PRD F6)"
    assert body["band"] == DUMMY_METADATA["bands"]["labels"][body["band_index"]]
    assert body["variant"] == "v2"
    overlay = Image.open(BytesIO(base64.b64decode(body["overlay_png"], validate=True)))
    assert overlay.format == "PNG" and overlay.size == (224, 224)


@pytest.mark.parametrize(("pixel", "band_index", "rate"), [(0, 0, 0.05), (128, 1, 0.62), (255, 2, None)])
def test_predict_bands_and_observed_rates(client: TestClient, pixel: int, band_index: int, rate: float | None) -> None:
    body = _upload(client, solid_png(300, 300, pixel), "xray.png").json()
    assert body["band_index"] == band_index
    assert body["observed_rate"] == rate


def test_upload_at_limit_is_accepted(small_limit_client: TestClient) -> None:
    assert _upload(small_limit_client, _padded_png(SMALL_LIMIT), "xray.png").status_code == 200


def test_upload_over_limit_is_rejected(small_limit_client: TestClient) -> None:
    _assert_indonesian_error(_upload(small_limit_client, _padded_png(SMALL_LIMIT + 1), "xray.png"), 413)


def test_default_limit_is_4_mb(client: TestClient) -> None:
    oversize = b"\xff\xd8\xff" + b"\x00" * (4 * 1024 * 1024)
    _assert_indonesian_error(_upload(client, oversize), 413)


def test_oversized_body_is_rejected_from_content_length(small_limit_client: TestClient) -> None:
    response = small_limit_client.post(
        "/api/predict",
        content=b"x" * (SMALL_LIMIT * 2),
        headers={"content-type": "multipart/form-data; boundary=abc"},
    )
    _assert_indonesian_error(response, 413)


@pytest.mark.parametrize(
    "data",
    [
        pytest.param(encode(Image.new("RGB", (256, 256)), "GIF"), id="gif"),
        pytest.param(encode(Image.new("RGB", (256, 256)), "WEBP"), id="webp"),
        pytest.param(b"%PDF-1.7 not an image", id="pdf"),
    ],
)
def test_unsupported_file_type_is_415(client: TestClient, data: bytes) -> None:
    _assert_indonesian_error(_upload(client, data), 415)


@pytest.mark.parametrize(
    "data",
    [
        pytest.param(jpeg_bytes(512, 512)[:1500], id="truncated"),
        pytest.param(png_bytes(100, 400), id="too-small"),
    ],
)
def test_undecodable_or_small_image_is_422(client: TestClient, data: bytes) -> None:
    _assert_indonesian_error(_upload(client, data), 422)


def test_missing_file_field_is_422(client: TestClient) -> None:
    _assert_indonesian_error(_upload(client, jpeg_bytes(300, 300), field="image"), 422)


def test_two_file_parts_are_rejected(client: TestClient) -> None:
    image = ("xray.jpg", jpeg_bytes(300, 300), "image/jpeg")
    response = client.post("/api/predict", files=[("file", image), ("file", image)])
    _assert_indonesian_error(response, 422)


def test_non_multipart_body_is_415(client: TestClient) -> None:
    _assert_indonesian_error(client.post("/api/predict", json={"file": "abc"}), 415)


def test_malformed_multipart_is_422(client: TestClient) -> None:
    response = client.post(
        "/api/predict",
        content=b"--abc\r\nthis is not a valid part",
        headers={"content-type": "multipart/form-data; boundary=abc"},
    )
    _assert_indonesian_error(response, 422)


def test_unknown_route_and_method_are_indonesian(client: TestClient) -> None:
    _assert_indonesian_error(client.get("/api/nope"), 404)
    _assert_indonesian_error(client.get("/api/predict"), 405)


def test_upload_never_touches_disk(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    def forbidden(*_: object, **__: object) -> None:
        raise AssertionError("upload was spooled to a temporary file")

    for name in ("SpooledTemporaryFile", "TemporaryFile", "NamedTemporaryFile", "mkstemp"):
        monkeypatch.setattr(tempfile, name, forbidden)
    monkeypatch.setattr(starlette.formparsers, "SpooledTemporaryFile", forbidden)
    large = _padded_png(3 * 1024 * 1024)
    assert _upload(client, large, "xray.png").status_code == 200


def test_unexpected_error_is_generic_and_does_not_log_image(
    monkeypatch: pytest.MonkeyPatch, dummy_artefacts: Path, caplog: pytest.LogCaptureFixture
) -> None:
    secret = b"\xff\xd8\xff" + b"SECRET-PIXELS" * 50

    def explode(data: bytes) -> None:
        raise RuntimeError(data.decode("latin-1"))

    make_client(monkeypatch, dummy_artefacts)
    monkeypatch.setattr(index.get_predictor(), "predict", explode)
    with TestClient(index.app, raise_server_exceptions=False) as client:
        response = _upload(client, secret)
    reset_app_caches()
    _assert_indonesian_error(response, 500)
    assert "SECRET-PIXELS" not in response.text
    assert "SECRET-PIXELS" not in caplog.text

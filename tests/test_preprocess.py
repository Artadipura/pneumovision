from io import BytesIO
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from api import preprocess as preprocess_module
from api.errors import UnprocessableImageError, UnsupportedMediaTypeError
from api.metadata import InputSpec, load_metadata
from api.preprocess import preprocess
from tests.images import encode, jpeg_bytes, png_bytes, solid_png


@pytest.fixture(scope="module")
def spec(dummy_artefacts: Path) -> InputSpec:
    return load_metadata(dummy_artefacts / "metadata.json").input


@pytest.mark.parametrize(
    "data",
    [
        pytest.param(encode(Image.new("L", (256, 256)), "GIF"), id="gif"),
        pytest.param(encode(Image.new("RGB", (256, 256)), "BMP"), id="bmp"),
        pytest.param(encode(Image.new("RGB", (256, 256)), "WEBP"), id="webp"),
        pytest.param(b"hello, this is not an image", id="text"),
        pytest.param(b"", id="empty"),
    ],
)
def test_rejects_unsupported_formats(data: bytes, spec: InputSpec) -> None:
    with pytest.raises(UnsupportedMediaTypeError):
        preprocess(data, spec)


@pytest.mark.parametrize(
    "data",
    [
        pytest.param(b"\xff\xd8\xff" + b"\x00" * 512, id="jpeg-magic-garbage"),
        pytest.param(b"\x89PNG\r\n\x1a\n" + b"\x00" * 512, id="png-magic-garbage"),
        pytest.param(png_bytes(512, 512)[:2000], id="truncated-png"),
        pytest.param(jpeg_bytes(512, 512)[:2000], id="truncated-jpeg"),
        pytest.param(png_bytes(127, 400), id="too-narrow"),
        pytest.param(jpeg_bytes(400, 127), id="too-short"),
    ],
)
def test_rejects_unprocessable_images(data: bytes, spec: InputSpec) -> None:
    with pytest.raises(UnprocessableImageError) as excinfo:
        preprocess(data, spec)
    assert excinfo.value.status_code == 422


def test_rejects_oversized_resolution(spec: InputSpec, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(preprocess_module, "MAX_PIXELS", 300 * 300)
    with pytest.raises(UnprocessableImageError, match="terlalu besar"):
        preprocess(png_bytes(400, 400), spec)


def test_accepts_minimum_side(spec: InputSpec) -> None:
    assert preprocess(png_bytes(128, 128), spec).pixels.shape == (224, 224)


@pytest.mark.parametrize(
    "data",
    [
        pytest.param(jpeg_bytes(2000, 1800, "RGB"), id="jpeg-rgb-large"),
        pytest.param(jpeg_bytes(640, 480, "L"), id="jpeg-l"),
        pytest.param(jpeg_bytes(800, 700, "CMYK"), id="jpeg-cmyk"),
        pytest.param(png_bytes(600, 500, "RGBA"), id="png-rgba"),
        pytest.param(png_bytes(600, 500, "LA"), id="png-la"),
        pytest.param(png_bytes(600, 500, "I;16"), id="png-16bit"),
        pytest.param(png_bytes(600, 500, "P"), id="png-palette"),
    ],
)
def test_output_shapes_and_dtypes(data: bytes, spec: InputSpec) -> None:
    result = preprocess(data, spec)
    assert result.pixels.shape == (224, 224) and result.pixels.dtype == np.uint8
    assert result.tensor.shape == (1, 3, 224, 224) and result.tensor.dtype == np.float32


def test_normalisation_uses_metadata_mean_and_std(spec: InputSpec) -> None:
    tensor = preprocess(solid_png(300, 300, 128), spec).tensor
    expected = [(128 / 255 - m) / s for m, s in zip(spec.mean, spec.std, strict=True)]
    np.testing.assert_allclose(tensor[0, :, 100, 100], expected, rtol=1e-6)
    assert np.ptp(tensor[0], axis=(1, 2)).max() == 0


def test_crop_is_applied_only_when_configured(spec: InputSpec) -> None:
    left_half_white = np.zeros((224, 224), dtype=np.uint8)
    left_half_white[:, :20] = 255
    data = encode(Image.fromarray(left_half_white), "PNG")
    cropped = preprocess(data, spec).pixels
    uncropped = preprocess(data, InputSpec(size=224, crop=None, mean=spec.mean, std=spec.std)).pixels
    assert cropped[:, 0].max() == 0, "the white strip lies outside the crop box"
    assert uncropped[:, 0].min() == 255


def test_input_bytes_are_not_mutated(spec: InputSpec) -> None:
    data = jpeg_bytes(500, 500)
    snapshot = bytes(data)
    preprocess(data, spec)
    assert data == snapshot
    assert Image.open(BytesIO(data)).size == (500, 500)

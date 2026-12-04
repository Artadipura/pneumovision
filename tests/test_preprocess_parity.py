"""Parity between api.preprocess and the training notebook (PRD F2).

`_notebook_*` below are copied from notebooks/pneumovision.ipynb (cells "Setup", "Preprocessing",
"Data pipeline") with torch replaced by the equivalent float32 NumPy ops. Do not "improve" them:
they are the reference. In particular the draft size is size * 2, as in the notebook.

The real-image fixture, once exported, is `api/artefacts/parity.npz` with
`data` (uint8, concatenated original file bytes), `offsets` (int64, n + 1 boundaries into `data`)
and `expected` (uint8 [n, size, size], the notebook's training-cache arrays).
"""

from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from api.metadata import CropBox, InputSpec, load_metadata
from api.preprocess import preprocess
from tests.conftest import REAL_ARTEFACTS
from tests.images import jpeg_bytes, png_bytes

PARITY_FIXTURE = REAL_ARTEFACTS / "parity.npz"
MIN_REAL_IMAGES = 16

CASES = {
    "jpeg-rgb-2000x1800": lambda: jpeg_bytes(2000, 1800, "RGB", seed=1),
    "jpeg-l-1700x1500": lambda: jpeg_bytes(1700, 1500, "L", seed=2),
    "jpeg-l-1000x900": lambda: jpeg_bytes(1000, 900, "L", seed=3),
    "jpeg-l-300x260": lambda: jpeg_bytes(300, 260, "L", seed=4),
    "jpeg-cmyk-1200x1000": lambda: jpeg_bytes(1200, 1000, "CMYK", seed=5),
    "png-l-900x700": lambda: png_bytes(900, 700, "L", seed=6),
    "png-rgb-640x480": lambda: png_bytes(640, 480, "RGB", seed=7),
    "png-rgba-512x512": lambda: png_bytes(512, 512, "RGBA", seed=8),
    "png-16bit-600x500": lambda: png_bytes(600, 500, "I;16", seed=9),
    "png-palette-400x400": lambda: png_bytes(400, 400, "P", seed=10),
}


def _notebook_load_gray(path: Path, size: int) -> Image.Image:
    with Image.open(path) as im:
        im.draft("L", (size * 2, size * 2))
        return im.convert("L").resize((size, size), Image.BILINEAR)


def _notebook_crop_edges(img: Image.Image, size: int, crop: CropBox) -> Image.Image:
    box = (crop.left, crop.top, crop.right, crop.bottom)
    return img.crop(box).resize((size, size), Image.BILINEAR)


def _notebook_preprocess(path: Path, spec: InputSpec) -> np.ndarray:
    img = _notebook_load_gray(path, spec.size)
    if spec.crop is not None:
        img = _notebook_crop_edges(img, spec.size, spec.crop)
    return np.asarray(img, dtype=np.uint8)


def _notebook_to_tensor(arr: np.ndarray, spec: InputSpec) -> np.ndarray:
    x = np.repeat((arr.astype(np.float32) / np.float32(255))[None], 3, axis=0)
    mean = np.asarray(spec.mean, dtype=np.float32)[:, None, None]
    std = np.asarray(spec.std, dtype=np.float32)[:, None, None]
    return (x - mean) / std


@pytest.fixture(scope="module", params=["crop", "no-crop"])
def spec(request: pytest.FixtureRequest, dummy_artefacts: Path) -> InputSpec:
    shipped = load_metadata(dummy_artefacts / "metadata.json").input
    if request.param == "crop":
        return shipped
    return InputSpec(size=shipped.size, crop=None, mean=shipped.mean, std=shipped.std)


@pytest.fixture(scope="module")
def image_files(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Path]:
    root = tmp_path_factory.mktemp("parity")
    files = {}
    for name, build in CASES.items():
        files[name] = root / name
        files[name].write_bytes(build())
    return files


@pytest.mark.parametrize("case", CASES)
def test_matches_notebook_on_synthetic_images(case: str, spec: InputSpec, image_files: dict[str, Path]) -> None:
    path = image_files[case]
    expected = _notebook_preprocess(path, spec)
    result = preprocess(path.read_bytes(), spec)
    np.testing.assert_array_equal(result.pixels, expected)
    np.testing.assert_allclose(result.tensor[0], _notebook_to_tensor(expected, spec), rtol=0, atol=1e-6)


def test_large_jpeg_cases_are_sensitive_to_draft_factor(spec: InputSpec, image_files: dict[str, Path]) -> None:
    """Guards the guard: if draft did not change pixels, parity could not catch a factor change."""
    path = image_files["jpeg-rgb-2000x1800"]
    with Image.open(path) as im:
        no_draft = np.asarray(im.convert("L").resize((spec.size, spec.size), Image.BILINEAR))
    with Image.open(path) as im:
        im.draft("L", (spec.size, spec.size))
        draft_1x = np.asarray(im.convert("L").resize((spec.size, spec.size), Image.BILINEAR))
    draft_2x = np.asarray(_notebook_load_gray(path, spec.size))
    assert not np.array_equal(draft_2x, no_draft)
    assert not np.array_equal(draft_2x, draft_1x)


@pytest.mark.skipif(not PARITY_FIXTURE.exists(), reason="real-image parity fixture not exported yet (PRD §11)")
def test_matches_notebook_cache_on_real_test_images() -> None:
    metadata = load_metadata(REAL_ARTEFACTS / "metadata.json")
    fixture = np.load(PARITY_FIXTURE, allow_pickle=False)
    data, offsets, expected = fixture["data"], fixture["offsets"], fixture["expected"]
    assert len(expected) >= MIN_REAL_IMAGES
    assert len(offsets) == len(expected) + 1
    for i, want in enumerate(expected):
        file_bytes = data[offsets[i] : offsets[i + 1]].tobytes()
        np.testing.assert_array_equal(preprocess(file_bytes, metadata.input).pixels, want)

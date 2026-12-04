"""Image preprocessing. Must stay byte-identical to `load_gray` / `crop_edges` in the notebook."""

from dataclasses import dataclass
from io import BytesIO

import numpy as np
from PIL import Image

from api.errors import UnprocessableImageError, UnsupportedMediaTypeError
from api.metadata import CropBox, InputSpec

MIN_SIDE_PX = 128
MAX_PIXELS = 40_000_000
# The notebook calls im.draft("L", (size * 2, size * 2)); the factor is locked by the parity test.
DRAFT_FACTOR = 2

_SIGNATURES = {
    "JPEG": b"\xff\xd8\xff",
    "PNG": b"\x89PNG\r\n\x1a\n",
}


@dataclass(frozen=True)
class Preprocessed:
    pixels: np.ndarray  # uint8 [size, size], the image the model sees (after crop)
    tensor: np.ndarray  # float32 [1, 3, size, size], normalised model input


def preprocess(data: bytes, spec: InputSpec) -> Preprocessed:
    expected_format = sniff_format(data)
    try:
        with Image.open(BytesIO(data)) as image:
            _check_decoded(image, expected_format)
            gray = load_gray(image, spec.size)
        if spec.crop is not None:
            gray = crop_edges(gray, spec.crop, spec.size)
    except UnprocessableImageError:
        raise
    except (OSError, SyntaxError, ValueError, Image.DecompressionBombError) as exc:
        raise UnprocessableImageError("Gambar tidak dapat dibaca. Pastikan berkas tidak rusak.") from exc
    pixels = np.asarray(gray, dtype=np.uint8)
    return Preprocessed(pixels=pixels, tensor=to_tensor(pixels, spec))


def sniff_format(data: bytes) -> str:
    for fmt, signature in _SIGNATURES.items():
        if data.startswith(signature):
            return fmt
    raise UnsupportedMediaTypeError("Format berkas tidak didukung. Gunakan gambar JPEG atau PNG.")


def load_gray(image: Image.Image, size: int) -> Image.Image:
    image.draft("L", (size * DRAFT_FACTOR, size * DRAFT_FACTOR))
    return image.convert("L").resize((size, size), Image.BILINEAR)


def crop_edges(gray: Image.Image, crop: CropBox, size: int) -> Image.Image:
    return gray.crop(crop.as_pil_box()).resize((size, size), Image.BILINEAR)


def to_tensor(pixels: np.ndarray, spec: InputSpec) -> np.ndarray:
    mean = np.asarray(spec.mean, dtype=np.float32)[:, None, None]
    std = np.asarray(spec.std, dtype=np.float32)[:, None, None]
    scaled = pixels.astype(np.float32) / np.float32(255)
    return ((scaled[None] - mean) / std)[None].astype(np.float32)


def _check_decoded(image: Image.Image, expected_format: str) -> None:
    if image.format != expected_format:
        raise UnprocessableImageError("Gambar tidak dapat dibaca. Pastikan berkas tidak rusak.")
    width, height = image.size
    if width * height > MAX_PIXELS:
        raise UnprocessableImageError("Resolusi gambar terlalu besar untuk diproses.")
    if min(width, height) < MIN_SIDE_PX:
        raise UnprocessableImageError(f"Gambar terlalu kecil. Sisi terpendek minimal {MIN_SIDE_PX} piksel.")

"""Synthetic test images: textured enough that resampling and draft differences change pixels."""

from io import BytesIO

import numpy as np
from PIL import Image


def textured_array(width: int, height: int, channels: int = 1, seed: int = 0) -> np.ndarray:
    rng = np.random.default_rng(seed)
    yy, xx = np.mgrid[0:height, 0:width]
    base = 127 + 60 * np.sin(xx / 17.0) * np.cos(yy / 23.0) + 40 * (xx / width - yy / height)
    noise = rng.normal(0, 25, size=(height, width, channels))
    arr = np.clip(base[..., None] + noise, 0, 255).astype(np.uint8)
    return arr[..., 0] if channels == 1 else arr


def encode(image: Image.Image, fmt: str, **params: object) -> bytes:
    buffer = BytesIO()
    image.save(buffer, format=fmt, **params)
    return buffer.getvalue()


def jpeg_bytes(width: int, height: int, mode: str = "L", seed: int = 0) -> bytes:
    channels = {"L": 1, "RGB": 3, "CMYK": 4}[mode]
    image = Image.fromarray(textured_array(width, height, channels, seed), mode=mode)
    return encode(image, "JPEG", quality=90)


def png_bytes(width: int, height: int, mode: str = "L", seed: int = 0) -> bytes:
    if mode == "I;16":
        image = Image.fromarray(textured_array(width, height, 1, seed).astype(np.uint16) * 257)
    elif mode == "P":
        image = Image.fromarray(textured_array(width, height, 3, seed), mode="RGB").convert("P")
    else:
        channels = {"L": 1, "LA": 2, "RGB": 3, "RGBA": 4}[mode]
        image = Image.fromarray(textured_array(width, height, channels, seed), mode=mode)
    return encode(image, "PNG")


def solid_png(width: int, height: int, value: int) -> bytes:
    return encode(Image.new("L", (width, height), value), "PNG")

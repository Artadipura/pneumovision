import os
from dataclasses import dataclass
from pathlib import Path

DEFAULT_ARTEFACT_DIR = Path(__file__).resolve().parent / "artefacts"
# Below Vercel's ~4.5 MB request body cap, so oversize uploads get our 413 rather than the platform's.
DEFAULT_MAX_UPLOAD_BYTES = 4 * 1024 * 1024

ARTEFACT_DIR_ENV = "PNEUMOVISION_ARTEFACTS"
MAX_UPLOAD_BYTES_ENV = "PNEUMOVISION_MAX_UPLOAD_BYTES"


@dataclass(frozen=True)
class Settings:
    artefact_dir: Path
    max_upload_bytes: int

    @property
    def model_path(self) -> Path:
        return self.artefact_dir / "pneumovision.onnx"

    @property
    def metadata_path(self) -> Path:
        return self.artefact_dir / "metadata.json"


def load_settings() -> Settings:
    artefact_dir = Path(os.environ.get(ARTEFACT_DIR_ENV, DEFAULT_ARTEFACT_DIR))
    max_upload_bytes = int(os.environ.get(MAX_UPLOAD_BYTES_ENV, DEFAULT_MAX_UPLOAD_BYTES))
    if max_upload_bytes <= 0:
        raise ValueError(f"{MAX_UPLOAD_BYTES_ENV} must be positive")
    return Settings(artefact_dir=artefact_dir, max_upload_bytes=max_upload_bytes)

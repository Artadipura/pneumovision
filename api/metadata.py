"""Typed, validated view of metadata.json. Invalid metadata fails at startup, not per request."""

import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

BAND_COUNT = 3
CHANNELS = 3
# metadata.json evaluation keys, as written by the notebook, mapped to stable field names.
EVALUATION_KEYS = {
    "v1": "v1",
    "v2": "v2",
    "v1_edges_masked": "v1 (edges masked)",
    "size_only": "size-only shortcut",
}


class MetadataError(ValueError):
    pass


@dataclass(frozen=True)
class CropBox:
    top: int
    bottom: int
    left: int
    right: int

    def as_pil_box(self) -> tuple[int, int, int, int]:
        return (self.left, self.top, self.right, self.bottom)


@dataclass(frozen=True)
class InputSpec:
    size: int
    crop: CropBox | None
    mean: tuple[float, ...]
    std: tuple[float, ...]


@dataclass(frozen=True)
class BandSpec:
    labels: tuple[str, ...]
    low: float
    high: float
    observed_rates: tuple[float | None, ...]
    observed_counts: tuple[int, ...]


@dataclass(frozen=True)
class Scores:
    roc_auc: float
    sensitivity: float | None
    specificity: float | None


@dataclass(frozen=True)
class Evaluation:
    v1: Scores | None
    v2: Scores | None
    v1_edges_masked: Scores | None
    size_only: Scores | None


@dataclass(frozen=True)
class CamCentralShare:
    v1: float | None
    v2: float | None


@dataclass(frozen=True)
class Metadata:
    variant: str
    input: InputSpec
    bands: BandSpec
    evaluation: Evaluation
    cam_central_share: CamCentralShare
    limitations: tuple[str, ...]
    # Set only by scripts/make_dummy_artefacts.py; the notebook never writes it.
    dummy: bool = False


def load_metadata(path: Path) -> Metadata:
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise MetadataError(f"cannot read {path}: {exc}") from exc
    return parse_metadata(raw)


def parse_metadata(raw: Mapping[str, Any]) -> Metadata:
    try:
        variant = raw["variant"]
        input_spec = _parse_input(raw["input"])
        bands = _parse_bands(raw["bands"])
        evaluation = _parse_evaluation(raw["evaluation"])
        cam_share = _parse_cam_share(raw.get("cam_central_share") or {})
        limitations = _parse_limitations(raw["limitations"])
    except (KeyError, TypeError) as exc:
        raise MetadataError(f"malformed metadata: missing or invalid {exc}") from exc
    if not isinstance(variant, str) or not variant:
        raise MetadataError("variant must be a non-empty string")
    dummy = raw.get("dummy", False)
    if not isinstance(dummy, bool):
        raise MetadataError("dummy must be a boolean when present")
    return Metadata(
        variant=variant,
        input=input_spec,
        bands=bands,
        evaluation=evaluation,
        cam_central_share=cam_share,
        limitations=limitations,
        dummy=dummy,
    )


def _parse_input(raw: Mapping[str, Any]) -> InputSpec:
    size = raw["size"]
    if not isinstance(size, int) or size <= 0:
        raise MetadataError("input.size must be a positive integer")
    crop = None if raw["crop"] is None else _parse_crop(raw["crop"], size)
    mean = _float_triplet(raw["mean"], "input.mean")
    std = _float_triplet(raw["std"], "input.std")
    if any(s <= 0 for s in std):
        raise MetadataError("input.std must be positive")
    return InputSpec(size=size, crop=crop, mean=mean, std=std)


def _parse_crop(raw: Mapping[str, Any], size: int) -> CropBox:
    box = CropBox(top=int(raw["top"]), bottom=int(raw["bottom"]), left=int(raw["left"]), right=int(raw["right"]))
    if not (0 <= box.top < box.bottom <= size and 0 <= box.left < box.right <= size):
        raise MetadataError(f"input.crop {box} lies outside a {size}x{size} image")
    return box


def _float_triplet(raw: Sequence[Any], name: str) -> tuple[float, ...]:
    values = tuple(float(v) for v in raw)
    if len(values) != CHANNELS:
        raise MetadataError(f"{name} must have {CHANNELS} values")
    return values


def _parse_bands(raw: Mapping[str, Any]) -> BandSpec:
    labels = tuple(raw["labels"])
    if len(labels) != BAND_COUNT or not all(isinstance(label, str) and label for label in labels):
        raise MetadataError(f"bands.labels must be {BAND_COUNT} non-empty strings")
    low, high = float(raw["low"]), float(raw["high"])
    if not 0.0 <= low <= high <= 1.0:
        raise MetadataError("bands must satisfy 0 <= low <= high <= 1")
    observed = raw["observed"]
    rates = tuple(_observed_rate(observed, label) for label in labels)
    counts = tuple(_observed_count(observed, label) for label in labels)
    return BandSpec(labels=labels, low=low, high=high, observed_rates=rates, observed_counts=counts)


def _observed_rate(observed: Mapping[str, Any], label: str) -> float | None:
    if label not in observed:
        raise MetadataError(f"bands.observed has no entry for '{label}'")
    rate = observed[label]["pneumonia_rate"]
    if rate is None:
        return None
    rate = float(rate)
    if not 0.0 <= rate <= 1.0:
        raise MetadataError(f"bands.observed['{label}'].pneumonia_rate must be within [0, 1]")
    return rate


def _observed_count(observed: Mapping[str, Any], label: str) -> int:
    count = observed[label]["n"]
    if not isinstance(count, int) or count < 0:
        raise MetadataError(f"bands.observed['{label}'].n must be a non-negative integer")
    return count


def _parse_evaluation(raw: Mapping[str, Any]) -> Evaluation:
    entries = {field: raw.get(key) for field, key in EVALUATION_KEYS.items()}
    return Evaluation(**{field: None if entry is None else _parse_scores(entry, field) for field, entry in entries.items()})


def _parse_scores(raw: Mapping[str, Any], name: str) -> Scores:
    roc_auc = _unit_interval(raw["roc_auc"], f"evaluation.{name}.roc_auc")
    sensitivity, specificity = (
        None if raw.get(key) is None else _unit_interval(raw[key], f"evaluation.{name}.{key}")
        for key in ("sensitivity", "specificity")
    )
    return Scores(roc_auc=roc_auc, sensitivity=sensitivity, specificity=specificity)


def _parse_cam_share(raw: Mapping[str, Any]) -> CamCentralShare:
    v1, v2 = (None if raw.get(k) is None else _unit_interval(raw[k], f"cam_central_share.{k}") for k in ("v1", "v2"))
    return CamCentralShare(v1=v1, v2=v2)


def _parse_limitations(raw: Sequence[Any]) -> tuple[str, ...]:
    if isinstance(raw, str) or not raw or not all(isinstance(item, str) and item for item in raw):
        raise MetadataError("limitations must be a non-empty list of non-empty strings")
    return tuple(raw)


def _unit_interval(value: Any, name: str) -> float:
    number = float(value)
    if not 0.0 <= number <= 1.0:
        raise MetadataError(f"{name} must be within [0, 1]")
    return number

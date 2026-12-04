"""Build a dummy pneumovision.onnx and metadata.json that honour the PRD model contract.

The graph has no learned weights but is deterministic: the logit is the mean of the
normalised input and the CAM is a 32x32 average pool of it, so dark images land in the
lowest band and bright images in the highest.
"""

import argparse
import json
from pathlib import Path
from typing import Any

import onnx
from onnx import TensorProto, helper

OPSET = 17
IR_VERSION = 8
SIZE = 224
CAM_SIZE = 7
POOL = SIZE // CAM_SIZE

DUMMY_METADATA: dict[str, Any] = {
    "name": "PneumoVision",
    "variant": "v2",
    "dummy": True,
    "architecture": "dummy graph for backend tests, not a trained model",
    "input": {
        "size": SIZE,
        "crop": {"top": 22, "bottom": 213, "left": 22, "right": 202},
        "mean": [0.485, 0.456, 0.406],
        "std": [0.229, 0.224, 0.225],
        "steps": [
            "PIL draft('L', 448x448)",
            "convert L",
            "resize 224 bilinear",
            "crop box",
            "resize 224 bilinear",
            "/255",
            "repeat to 3 channels",
            "normalize",
        ],
    },
    "outputs": {"logit": "pneumonia logit", "cam": "7x7 class activation map, relu(w·A)"},
    "bands": {
        "labels": ["tidak terlihat indikasi", "perlu diperiksa", "indikasi kuat"],
        "low": 0.3,
        "high": 0.7,
        "rule": "p<low → band0; low≤p<high → band1; p≥high → band2 (p = sigmoid(logit))",
        "observed": {
            "tidak terlihat indikasi": {"n": 120, "pneumonia_rate": 0.05},
            "perlu diperiksa": {"n": 80, "pneumonia_rate": 0.62},
            "indikasi kuat": {"n": 0, "pneumonia_rate": None},
        },
        "method": "dummy",
    },
    "calibration": {"type": "platt", "a": 1.0, "b": 0.0, "ece_raw": 0.0, "ece_platt": 0.0},
    "evaluation": {
        "v1": {"threshold": 0.9, "roc_auc": 0.95, "sensitivity": 0.96, "specificity": 0.81},
        "v2": {"threshold": 0.9, "roc_auc": 0.96, "sensitivity": 0.98, "specificity": 0.78},
        "v1 (edges masked)": {"threshold": 0.9, "roc_auc": 0.90, "sensitivity": 0.99, "specificity": 0.43},
        "size-only shortcut": {"roc_auc": 0.88},
    },
    "cam_central_share": {"v1": 0.47, "v2": 0.68},
    "limitations": [
        "Dummy artefact for backend tests, not a diagnostic device.",
        "Second dummy limitation.",
    ],
}


def build_model() -> onnx.ModelProto:
    image = helper.make_tensor_value_info("image", TensorProto.FLOAT, ["batch", 3, SIZE, SIZE])
    logit = helper.make_tensor_value_info("logit", TensorProto.FLOAT, ["batch"])
    cam = helper.make_tensor_value_info("cam", TensorProto.FLOAT, ["batch", CAM_SIZE, CAM_SIZE])
    nodes = [
        helper.make_node("ReduceMean", ["image"], ["logit"], axes=[1, 2, 3], keepdims=0),
        helper.make_node("AveragePool", ["image"], ["pooled"], kernel_shape=[POOL, POOL], strides=[POOL, POOL]),
        helper.make_node("ReduceMean", ["pooled"], ["cam_raw"], axes=[1], keepdims=0),
        helper.make_node("Relu", ["cam_raw"], ["cam"]),
    ]
    graph = helper.make_graph(nodes, "pneumovision_dummy", [image], [logit, cam])
    model = helper.make_model(graph, opset_imports=[helper.make_opsetid("", OPSET)])
    model.ir_version = IR_VERSION
    onnx.checker.check_model(model, full_check=True)
    return model


def build_dummy_artefacts(out_dir: Path) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    onnx.save(build_model(), out_dir / "pneumovision.onnx")
    (out_dir / "metadata.json").write_text(
        json.dumps(DUMMY_METADATA, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    return out_dir


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, default=Path(".dummy-artefacts"))
    out = build_dummy_artefacts(parser.parse_args().out)
    print(f"dummy artefacts written to {out.resolve()}")


if __name__ == "__main__":
    main()

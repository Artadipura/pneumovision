"""Checks on the Vercel setup: routing, the function bundle and runtime dependencies (N2)."""

import ast
import json
import re
import sys

from tests.conftest import REPO_ROOT

VERCEL = json.loads((REPO_ROOT / "vercel.json").read_text(encoding="utf-8"))
API_DIR = REPO_ROOT / "api"
# Import name to distribution name where they differ.
DISTRIBUTIONS = {"PIL": "pillow", "python_multipart": "python-multipart"}
# Installed with fastapi.
TRANSITIVE = {"pydantic", "starlette"}


def test_api_requests_are_rewritten_to_the_fastapi_function() -> None:
    assert {"source": "/api/(.*)", "destination": "/api/index"} in VERCEL["rewrites"]
    assert (API_DIR / "index.py").is_file()


def test_functions_config_targets_the_module_that_defines_the_app() -> None:
    # The FastAPI preset bundles one entrypoint and ignores api/, so the "functions" key only
    # matches when the preset is "Other" (framework null).
    assert "framework" in VERCEL and VERCEL["framework"] is None
    for pattern in VERCEL["functions"]:
        source = (REPO_ROOT / pattern).read_text(encoding="utf-8")
        assert re.search(r"^app = FastAPI\(", source, re.MULTILINE), f"{pattern} must define the FastAPI app"


def test_everything_else_is_served_from_public() -> None:
    assert VERCEL["outputDirectory"] == "public"
    assert (REPO_ROOT / "public" / "index.html").is_file()


def test_function_bundle_ships_the_model_and_metadata() -> None:
    included = VERCEL["functions"]["api/index.py"]["includeFiles"]
    for name in ("pneumovision.onnx", "metadata.json"):
        assert name in included
        assert (API_DIR / "artefacts" / name).is_file()


def _third_party_imports() -> set[str]:
    names: set[str] = set()
    for path in API_DIR.glob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Import):
                names.update(alias.name.split(".")[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                names.add(node.module.split(".")[0])
    return {name for name in names if name != "api" and name not in sys.stdlib_module_names}


def test_runtime_requirements_cover_every_backend_import() -> None:
    lines = (REPO_ROOT / "requirements.txt").read_text(encoding="utf-8").splitlines()
    pinned = {re.split(r"[=<>~\[]", line)[0].strip().lower() for line in lines if line.strip()}
    missing = {
        name
        for name in _third_party_imports() - TRANSITIVE
        if DISTRIBUTIONS.get(name, name).lower() not in pinned
    }
    assert not missing, f"add to requirements.txt: {sorted(missing)}"
    assert "torch" not in pinned, "N2: no PyTorch at runtime"


def test_python_version_is_pinned_to_a_vercel_runtime() -> None:
    pinned = (REPO_ROOT / ".python-version").read_text(encoding="utf-8").strip()
    assert pinned == "3.12"
    assert f'requires-python = "=={pinned}.*"' in (REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8")


def test_pyproject_declares_the_same_runtime_dependencies() -> None:
    import tomllib

    project = tomllib.loads((REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    lines = (REPO_ROOT / "requirements.txt").read_text(encoding="utf-8").splitlines()
    assert sorted(project["dependencies"]) == sorted(line.strip() for line in lines if line.strip())

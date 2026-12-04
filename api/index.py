import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal

from fastapi import Depends, FastAPI, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from starlette.exceptions import HTTPException as StarletteHTTPException

from api.config import Settings, load_settings
from api.errors import InputError
from api.inference import Predictor
from api.metadata import Metadata, Scores
from api.upload import read_upload

logger = logging.getLogger("pneumovision")

UPLOAD_FIELD = "file"
PUBLIC_DIR = Path(__file__).resolve().parent.parent / "public"
HTTP_MESSAGES = {
    404: "Alamat tidak ditemukan.",
    405: "Metode tidak diizinkan untuk alamat ini.",
}


class HealthResponse(BaseModel):
    status: Literal["ok"]
    model: str
    dummy: bool


class PredictResponse(BaseModel):
    band: str
    band_index: int
    observed_rate: float | None
    variant: str
    overlay_png: str


class ErrorResponse(BaseModel):
    detail: str


class BandInfo(BaseModel):
    label: str
    n: int
    observed_rate: float | None


class ScoresInfo(BaseModel):
    roc_auc: float
    sensitivity: float | None
    specificity: float | None


class EvaluationInfo(BaseModel):
    v1: ScoresInfo | None
    v2: ScoresInfo | None
    v1_edges_masked: ScoresInfo | None
    size_only: ScoresInfo | None


class CamShareInfo(BaseModel):
    v1: float | None
    v2: float | None


class ModelInfoResponse(BaseModel):
    """Public slice of metadata.json. Thresholds and calibration are probabilities and stay private (F6)."""

    variant: str
    bands: list[BandInfo]
    evaluation: EvaluationInfo
    cam_central_share: CamShareInfo
    limitations: list[str]


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return load_settings()


@lru_cache(maxsize=1)
def get_predictor() -> Predictor:
    return Predictor.from_settings(get_settings())


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    predictor = get_predictor()
    if predictor.metadata.dummy:
        logger.warning("serving DUMMY artefacts from %s; results are not from a trained model", get_settings().artefact_dir)
    yield


app = FastAPI(
    title="PneumoVision API",
    lifespan=lifespan,
    docs_url="/api/docs",
    openapi_url="/api/openapi.json",
    redoc_url=None,
)

SettingsDep = Annotated[Settings, Depends(get_settings)]
PredictorDep = Annotated[Predictor, Depends(get_predictor)]
ERROR_RESPONSES = {code: {"model": ErrorResponse} for code in (413, 415, 422)}


@app.get("/api/health", response_model=HealthResponse)
def health(predictor: PredictorDep) -> HealthResponse:
    return HealthResponse(status="ok", model=predictor.variant, dummy=predictor.metadata.dummy)


def build_model_info(metadata: Metadata) -> ModelInfoResponse:
    bands = metadata.bands
    evaluation = metadata.evaluation
    return ModelInfoResponse(
        variant=metadata.variant,
        bands=[
            BandInfo(label=label, n=n, observed_rate=rate)
            for label, n, rate in zip(bands.labels, bands.observed_counts, bands.observed_rates, strict=True)
        ],
        evaluation=EvaluationInfo(
            v1=_scores_info(evaluation.v1),
            v2=_scores_info(evaluation.v2),
            v1_edges_masked=_scores_info(evaluation.v1_edges_masked),
            size_only=_scores_info(evaluation.size_only),
        ),
        cam_central_share=CamShareInfo(v1=metadata.cam_central_share.v1, v2=metadata.cam_central_share.v2),
        limitations=list(metadata.limitations),
    )


def _scores_info(scores: Scores | None) -> ScoresInfo | None:
    if scores is None:
        return None
    return ScoresInfo(roc_auc=scores.roc_auc, sensitivity=scores.sensitivity, specificity=scores.specificity)


@app.get("/api/model-info", response_model=ModelInfoResponse)
def model_info(predictor: PredictorDep) -> JSONResponse:
    body = build_model_info(predictor.metadata)
    return JSONResponse(body.model_dump(), headers={"Cache-Control": "public, max-age=300"})


@app.post("/api/predict", response_model=PredictResponse, responses=ERROR_RESPONSES)
async def predict(request: Request, settings: SettingsDep, predictor: PredictorDep) -> JSONResponse:
    data = await read_upload(request, UPLOAD_FIELD, settings.max_upload_bytes)
    prediction = await run_in_threadpool(predictor.predict, data)
    body = PredictResponse(
        band=prediction.band.label,
        band_index=prediction.band.index,
        observed_rate=prediction.band.observed_rate,
        variant=prediction.variant,
        overlay_png=prediction.overlay_png,
    )
    return JSONResponse(body.model_dump(), headers={"Cache-Control": "no-store"})


@app.exception_handler(InputError)
async def handle_input_error(_: Request, exc: InputError) -> JSONResponse:
    return JSONResponse({"detail": exc.message}, status_code=exc.status_code)


@app.exception_handler(RequestValidationError)
async def handle_validation_error(_: Request, __: RequestValidationError) -> JSONResponse:
    return JSONResponse({"detail": "Permintaan tidak valid."}, status_code=422)


@app.exception_handler(StarletteHTTPException)
async def handle_http_error(_: Request, exc: StarletteHTTPException) -> JSONResponse:
    message = HTTP_MESSAGES.get(exc.status_code, "Permintaan tidak dapat diproses.")
    return JSONResponse({"detail": message}, status_code=exc.status_code, headers=exc.headers)


@app.exception_handler(Exception)
async def handle_unexpected_error(_: Request, exc: Exception) -> JSONResponse:
    # Log the type only: the request may carry an image, and N3 forbids it reaching the logs.
    logger.error("unhandled %s", type(exc).__name__)
    return JSONResponse({"detail": "Terjadi kesalahan pada server. Silakan coba lagi."}, status_code=500)


def serve_frontend(target: FastAPI, directory: Path) -> bool:
    """Serve the static frontend from the app for local development.

    On Vercel public/ is served by the static layer and is absent from the function bundle, so
    nothing is installed there. The files are the router's fallback rather than a Mount at "/":
    a Mount fully matches every path and would turn wrong-method API calls into 404 instead of 405.
    """
    if not directory.is_dir():
        return False
    target.router.default = StaticFiles(directory=directory, html=True)
    return True


serve_frontend(app, PUBLIC_DIR)

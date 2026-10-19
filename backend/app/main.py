"""FastAPI application.

Responsibilities, and nothing more:
  * build configuration
  * initialise the database
  * load the detection model exactly once (lifespan)
  * register routers
  * configure CORS
  * expose /health
  * translate domain errors into consistent HTTP responses

Inference, persistence and validation live in their own modules; this file only
wires them together.
"""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.config import get_settings
from app.database.connection import init_database
from app.database.repository import DetectionRepository
from app.routes import detect as detect_route
from app.routes import history as history_route
from app.schemas.detection import HealthResponse
from app.services.detection_service import DetectionService, build_detector
from app.utils.image_validation import ImageValidationError

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)-8s %(name)s: %(message)s",
)
logger = logging.getLogger("detecto")

settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup / shutdown.

    Anything that is expensive or must happen once belongs here: creating the
    schema and loading model weights. Loading the model inside a request
    handler would re-read several megabytes of weights on every call.
    """
    logger.info("Starting %s v%s", settings.app_name, settings.version)

    try:
        init_database(settings.database_path)
    except Exception as exc:  # noqa: BLE001
        logger.error(
            "Database initialisation failed at %s: %s\n"
            "Check DATABASE_PATH and that the parent directory is writable.",
            settings.database_path,
            exc,
        )
        raise

    repository = DetectionRepository(settings.database_path)

    detector = None
    if settings.model_enabled:
        try:
            detector = build_detector(settings)
            logger.info("Model ready: %s", detector.describe())
        except Exception as exc:  # noqa: BLE001
            # A clear diagnostic beats a stack trace buried in a request.
            logger.error(
                "Model initialisation failed: %s\n"
                "The API will start but /detect will return 503. Fix MODEL_PATH or set "
                "MODEL_ENABLED=false to silence this.",
                exc,
            )
            detector = None
    else:
        logger.warning("MODEL_ENABLED=false - starting without a detector.")

    app.state.settings = settings
    app.state.detector = detector
    app.state.repository = repository
    app.state.service = DetectionService(detector, repository, settings)

    yield

    app.state.detector = None
    app.state.service = None
    logger.info("Shutdown complete.")


app = FastAPI(
    title=settings.app_name,
    version=settings.version,
    description=(
        "Real-time person detection and counting API. Upload a JPEG or PNG to "
        "POST /detect to get bounding boxes, confidence scores and a stored "
        "history record. GET /history returns past detections."
    ),
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=False,
    allow_methods=["GET", "POST", "DELETE", "OPTIONS"],
    allow_headers=["*"],
)


@app.exception_handler(ImageValidationError)
async def validation_error_handler(request: Request, exc: ImageValidationError) -> JSONResponse:
    """Turn a validation failure into a useful, consistent 4xx response."""
    logger.info("Rejected upload on %s: %s (%s)", request.url.path, exc, exc.code)
    return JSONResponse(status_code=exc.status, content={"detail": str(exc), "code": exc.code})


@app.get("/health", response_model=HealthResponse, tags=["system"])
def health(request: Request) -> HealthResponse:
    """Readiness probe.

    Reports whether the model is loaded. Deliberately exposes no filesystem
    paths, thresholds or credentials.
    """
    detector = getattr(request.app.state, "detector", None)
    return HealthResponse(
        status="ok",
        service=settings.app_name,
        version=settings.version,
        model_ready=detector is not None,
        model=detector.describe() if detector is not None else None,
    )


app.include_router(detect_route.router, tags=["detection"])
app.include_router(history_route.router, tags=["history"])

import logging
import math
import uuid
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text
from app.api.endpoints import public_router, router
from app.api.auth_routes import auth_router
from app.api.portfolio_routes import portfolio_router
from app.core.config import ALLOWED_ORIGINS, VEKTOR_ENV
from app.models.database import engine, Base, run_schema_migrations
from app.services.auth_service import ensure_default_superadmin

logger = logging.getLogger("vektor.api")

Base.metadata.create_all(bind=engine)
run_schema_migrations()
ensure_default_superadmin()

_is_prod = VEKTOR_ENV == "production"
app = FastAPI(
    title="Terminal Financiera API",
    docs_url=None if _is_prod else "/docs",
    redoc_url=None if _is_prod else "/redoc",
    openapi_url=None if _is_prod else "/openapi.json",
)


def _sanitize_validation_obj(obj):
    if isinstance(obj, float) and not math.isfinite(obj):
        return str(obj)
    if isinstance(obj, dict):
        return {k: _sanitize_validation_obj(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_sanitize_validation_obj(v) for v in obj]
    return obj


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(_request: Request, exc: RequestValidationError):
    return JSONResponse(
        status_code=422,
        content={"detail": _sanitize_validation_obj(exc.errors())},
    )

app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["X-Reporting-Currency", "X-Request-ID"],
)


@app.middleware("http")
async def add_request_id_header(request: Request, call_next):
    req_id = request.headers.get("X-Request-ID") or uuid.uuid4().hex[:12]
    response = await call_next(request)
    response.headers["X-Request-ID"] = req_id
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    if _is_prod:
        response.headers.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
    return response

app.include_router(auth_router, prefix="/api/v1")
app.include_router(portfolio_router, prefix="/api/v1")
app.include_router(public_router, prefix="/api/v1")
app.include_router(router, prefix="/api/v1")


@app.get("/")
def read_root():
    return {"status": "online", "message": "API de Terminal Financiera operando."}


@app.api_route("/ping", methods=["GET", "HEAD"])
def ping():
    """Endpoint ultraliviano para keep-alive de Render sin despertar ni consultar Neon."""
    return {"status": "ok"}


@app.get("/health")
def health_check():
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return {"status": "ok", "database": "ok"}
    except Exception:
        logger.exception("Healthcheck DB failure")
        return JSONResponse(status_code=503, content={"status": "error", "database": "unreachable"})
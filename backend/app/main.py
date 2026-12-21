import logging
from contextlib import asynccontextmanager
from threading import Thread

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.ai.llm import is_configured
from app.ai.router.intent import routes
from app.api import (
    accounts,
    auth,
    billing_products,
    chat,
    inventory,
    pricebooks,
    products,
    sales,
    stores,
    users,
)
from app.config import get_settings
from app.errors import install_error_handlers


# --------------------------------------------------
# Application Logging
# --------------------------------------------------

_app_log = logging.getLogger("app")

if not _app_log.handlers:
    _handler = logging.StreamHandler()
    _handler.setFormatter(
        logging.Formatter(
            "%(asctime)s %(levelname)s %(name)s: %(message)s",
            "%H:%M:%S",
        )
    )
    _app_log.addHandler(_handler)
    _app_log.setLevel(logging.INFO)
    _app_log.propagate = False


# --------------------------------------------------
# Application Lifespan
# --------------------------------------------------

@asynccontextmanager
async def lifespan(_: FastAPI):
    # Warm up the embedding model in the background.
    if is_configured():
        Thread(
            target=routes.search,
            args=("warm up",),
            daemon=True,
        ).start()

    yield


# --------------------------------------------------
# FastAPI Application
# --------------------------------------------------

app = FastAPI(
    title="SuperMart AI",
    lifespan=lifespan,
)


# --------------------------------------------------
# Catch-All Exception Middleware
# (Added BEFORE CORSMiddleware so CORS wraps it)
# --------------------------------------------------

@app.middleware("http")
async def catch_unhandled_exceptions(request: Request, call_next):
    try:
        return await call_next(request)
    except Exception:
        _app_log.exception(
            "Unhandled error on %s %s",
            request.method,
            request.url.path,
        )
        return JSONResponse(
            {
                "error": {
                    "code": "internal_error",
                    "message": "Internal server error",
                }
            },
            status_code=500,
        )


# --------------------------------------------------
# CORS Configuration
# --------------------------------------------------

settings = get_settings()

cors_origins = [
    origin.strip().rstrip("/")
    for origin in settings.cors_origins.split(",")
    if origin.strip()
]

# Explicitly include the production frontend.
production_frontend = "https://supermart-ai.vercel.app"

if production_frontend not in cors_origins:
    cors_origins.append(production_frontend)

# Remove duplicate origins.
cors_origins = list(dict.fromkeys(cors_origins))

_app_log.info("CORS allowed origins: %s", cors_origins)

app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# --------------------------------------------------
# Error Handlers
# --------------------------------------------------

install_error_handlers(app)


# --------------------------------------------------
# API Routers
# --------------------------------------------------

api_routers = (
    auth,
    stores,
    users,
    products,
    pricebooks,
    inventory,
    accounts,
    sales,
    billing_products,
    chat,
)

for module in api_routers:
    app.include_router(
        module.router,
        prefix="/api",
    )


# --------------------------------------------------
# Health Check
# --------------------------------------------------

@app.get("/api/health")
def health() -> dict:
    return {
        "status": "ok",
    }


# --------------------------------------------------
# Root Endpoint
# --------------------------------------------------

@app.get("/")
async def root():
    return {
        "status": "success",
        "message": "supermart-ai API is running",
        "docs": "/docs",
    }

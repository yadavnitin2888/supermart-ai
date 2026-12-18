import logging
from contextlib import asynccontextmanager
from threading import Thread

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.ai.llm import is_configured
from app.ai.router.intent import routes
from app.api import accounts, auth, billing_products, chat, inventory, pricebooks, products, sales, stores, users
from app.config import get_settings
from app.errors import install_error_handlers

# The app's own messages, such as one line per model call, at INFO. Libraries stay at their defaults.
_app_log = logging.getLogger("app")
if not _app_log.handlers:
    _handler = logging.StreamHandler()
    _handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s", "%H:%M:%S"))
    _app_log.addHandler(_handler)
    _app_log.setLevel(logging.INFO)
    _app_log.propagate = False


@asynccontextmanager
async def lifespan(_: FastAPI):
    # Load the embedding model now, in the background, so the first question does not wait for it.
    if is_configured():
        Thread(target=routes.search, args=("warm up",), daemon=True).start()
    yield


app = FastAPI(title="SuperMart AI", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[origin.strip() for origin in get_settings().cors_origins.split(",")],
    allow_methods=["*"],
    allow_headers=["*"],
)
install_error_handlers(app)

for module in (auth, stores, users, products, pricebooks, inventory, accounts, sales, billing_products, chat):
    app.include_router(module.router, prefix="/api")


@app.get("/api/health")
def health() -> dict:
    return {"status": "ok"}

@app.get("/")
async def root():
    return {
        "status": "success",
        "message": "supermart-ai API is running",
        "docs": "/docs"
    }


from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from backend.auth import router as auth_router
from backend.bingo_api import router as bingo_router
from backend.bingo_studio import router as studio_router
from backend.bingo_database import (
    init_bingo_db,
    init_publication_db
)


# ============================================================
# APPLICATION
# ============================================================

app = FastAPI(
    title="Milk and Cookies Activities",
    version="1.0.0",
    docs_url=None,
    redoc_url=None,
    openapi_url=None
)


# ============================================================
# HEALTH CHECK
# ============================================================

@app.get("/api/health")
async def health_check():

    return {
        "status": "online",
        "application": "Milk and Cookies Activities",
        "version": "1.0.0"
    }


# ============================================================
# API ROUTERS
# ============================================================

app.include_router(auth_router)
app.include_router(bingo_router)
app.include_router(studio_router)
from backend.bingo_hub_api import router as hub_router
app.include_router(hub_router)

# ============================================================
# DATABASE INITIALIZATION
# ============================================================


@app.on_event("startup")
def initialize_database():

    print("[DATABASE] Initializing Bingo database...", flush=True)

    init_bingo_db()

    print("[DATABASE] Bingo database ready.", flush=True)

    init_publication_db()

    print("[DATABASE] Publication database ready.", flush=True)


# ============================================================
# FRONTEND
# ============================================================

BASE_DIR = Path(__file__).resolve().parent.parent

FRONTEND_DIR = BASE_DIR / "frontend" / "dist"

if FRONTEND_DIR.is_dir():

    app.mount(
        "/",
        StaticFiles(
            directory=str(FRONTEND_DIR),
            html=True
        ),
        name="frontend"
    )

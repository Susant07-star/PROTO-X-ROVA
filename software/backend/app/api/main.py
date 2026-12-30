"""FastAPI application entrypoint, async lifespan, and conditional React SPA static mount."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
import logging
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, Response

from app.api.deps import create_services
from app.api.routes import router
from app.core.config import Settings

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Start and stop ROVA services cleanly with the FastAPI server lifecycle."""
    settings: Settings = getattr(app.state, "settings_override", None) or Settings()
    client_factory = getattr(app.state, "gemini_client_factory", None)
    services = create_services(settings, gemini_client_factory=client_factory)
    app.state.services = services

    await services.reminders.start()
    await services.hardware.start()
    await services.vision.start()
    logger.info(
        "PROTO-X-ROVA v2 started (mode=%s, model=%s, auth_required=%s)",
        settings.rova_mode,
        settings.gemini_live_model,
        settings.auth_required,
    )
    try:
        yield
    finally:
        await services.live.stop_session()
        await services.vision.stop()
        await services.hardware.stop()
        await services.reminders.stop()
        logger.info("PROTO-X-ROVA v2 shut down cleanly")


app = FastAPI(
    title="PROTO-X-ROVA v2",
    version="2.0.0",
    description="Online Gemini Live Robotics Control & Telemetry Backend",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(router)


def _resolve_spa_file(dist_dir: Path, rel_path: str) -> Path | None:
    """Safely resolve a static file or index.html inside dist_dir without path traversal."""
    index_file = dist_dir / "index.html"
    if not index_file.is_file():
        return None
    dist_resolved = dist_dir.resolve()
    if rel_path:
        candidate = (dist_dir / rel_path).resolve()
        if candidate.is_relative_to(dist_resolved) and candidate.is_file():
            return candidate
    return index_file


@app.get("/", include_in_schema=False)
@app.get("/{full_path:path}", include_in_schema=False)
async def serve_frontend(request: Request, full_path: str = "") -> Response:
    """Serve built React SPA from software/frontend/dist/ when present."""
    if full_path.startswith(("api/", "ws/")) or full_path in ("api", "ws"):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not found")

    settings: Settings = request.app.state.services.settings
    target = _resolve_spa_file(settings.frontend_dist_dir, full_path)
    if target is not None:
        return FileResponse(target)

    if full_path:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Frontend not built")

    return JSONResponse(
        {
            "name": "PROTO-X-ROVA v2",
            "status": "running",
            "frontend_built": False,
            "docs": "/docs",
        }
    )

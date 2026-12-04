from __future__ import annotations

import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.core.config import get_settings
from app.core.database import get_db_conn
from app.routers import admin, ai_interpret, auth, capture, dashboard, reports

settings = get_settings()

app = FastAPI(
    title="GlymphoCare BI API (PSQI + DTI-ALPS)",
    description="Plataforma analitica de Inteligencia de Negocios para Calidad del Sueno (PSQI) y Limpieza Cerebral (DTI-ALPS) - UNT Grupo G5",
    version="2.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(capture.router)
app.include_router(dashboard.router)
app.include_router(reports.router)
app.include_router(ai_interpret.router)
app.include_router(admin.router)


@app.get("/api/health")
def health():
    with get_db_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT COUNT(*) AS n FROM glympho_dw.dim_participante")
            parts = int(cur.fetchone()["n"])
            cur.execute("SELECT COUNT(*) AS n FROM glympho_dw.hecho_evaluacion_psqi")
            psqi_cnt = int(cur.fetchone()["n"])
            cur.execute("SELECT COUNT(*) AS n FROM glympho_dw.hecho_limpieza_cerebral_alps")
            alps_cnt = int(cur.fetchone()["n"])
    return {
        "status": "ok",
        "database": "postgresql",
        "version": "2.0.0",
        "participantes": parts,
        "evaluaciones_psqi": psqi_cnt,
        "mediciones_alps": alps_cnt,
    }


FRONTEND_DIST = ROOT_DIR / "frontend" / "dist"
if FRONTEND_DIST.is_dir():
    assets_dir = FRONTEND_DIST / "assets"
    if assets_dir.is_dir():
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

    _dist_root = FRONTEND_DIST.resolve()

    @app.get("/{full_path:path}", include_in_schema=False)
    def serve_spa(full_path: str):
        if full_path == "api" or full_path.startswith("api/"):
            raise HTTPException(status_code=404, detail="Endpoint no encontrado.")
        if full_path:
            candidate = (_dist_root / full_path).resolve()
            if candidate.is_relative_to(_dist_root) and candidate.is_file():
                return FileResponse(candidate)
        return FileResponse(_dist_root / "index.html")

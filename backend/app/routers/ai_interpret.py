from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from app.core.config import get_settings
from app.core.database import get_db_conn
from app.core.security import get_current_user
from app.routers.dashboard import compute_executive_payload, compute_participant_detail
from app.services.llm_service import generate_ai_interpretation
from etl.run_etl import run_etl

router = APIRouter(prefix="/api/ai", tags=["ai"])


class InterpretRequest(BaseModel):
    scope: str = "cohort"  # cohort | participant
    codigo: Optional[str] = None
    facultad: Optional[str] = None


@router.post("/interpret")
async def interpret_sleep(body: InterpretRequest, user=Depends(get_current_user)):
    settings = get_settings()
    with get_db_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT valor FROM glympho_oltp.configuracion_sistema WHERE clave = 'gemini_api_key'")
            row = cur.fetchone()
            runtime_key = row["valor"] if row else ""

        if body.scope == "participant":
            if not body.codigo:
                raise HTTPException(status_code=400, detail="Debe indicar codigo de participante.")
            if user["rol"] == "participante" and user.get("participante_codigo") != body.codigo:
                raise HTTPException(status_code=403, detail="Solo puede interpretar su propio perfil.")

            detail = compute_participant_detail(conn, body.codigo)
            pid = detail["participante"]["participante_id"]
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT recomendacion_id FROM glympho_oltp.recomendacion_generada WHERE participante_id = %s ORDER BY recomendacion_id DESC LIMIT 1",
                    (pid,),
                )
                rec_r = cur.fetchone()
                rec_id = int(rec_r["recomendacion_id"]) if rec_r else None

            payload = {
                "codigo": detail["participante"]["codigo"],
                "facultad": detail["participante"]["facultad"],
                "carrera": detail["participante"]["carrera"],
                "kpis": detail["kpis"],
                "componentes": detail["componentes_actuales"],
                "alerts": detail["alerts"],
            }
            res = await generate_ai_interpretation(
                "participant",
                payload,
                runtime_api_key=runtime_key,
                participante_id=pid,
                recomendacion_id=rec_id,
            )
            if pid:
                run_etl(origen="ai_participant", dsn=settings.pg_dsn, participante_id=pid)
            return res

        filters = {"facultad": body.facultad} if body.facultad else {}
        summary = compute_executive_payload(conn, filters)
        fac_id = None
        if body.facultad:
            with conn.cursor() as cur:
                cur.execute("SELECT facultad_id FROM glympho_oltp.facultad WHERE nombre_facultad = %s", (body.facultad,))
                fr = cur.fetchone()
                fac_id = int(fr["facultad_id"]) if fr else None

        payload = {
            "n_participantes": summary["n_participantes"],
            "facultad_foco": body.facultad,
            "kpis": {
                "tasa_mala_calidad_pct": summary["kpis"]["kpi_01"]["valor"],
                "tasa_evolucion_fav_psqi_pct": summary["kpis"]["kpi_02"]["valor_psqi"],
                "brecha_kpi03": summary["kpis"]["kpi_03"]["valor"],
                "spearman_rho": summary["kpis"]["kpi_03"]["spearman_rho"],
                "tasa_alps_preservado_pct": summary["kpis"]["kpi_04"]["valor"],
                "tasa_alertas_criticas_pct": summary["kpis"]["kpi_05"]["valor"],
            },
            "alerts": summary["rules_summary"],
        }
        return await generate_ai_interpretation(
            "cohort",
            payload,
            runtime_api_key=runtime_key,
            facultad_id=fac_id,
        )

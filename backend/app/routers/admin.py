from __future__ import annotations

import sys
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

ROOT_DIR = Path(__file__).resolve().parent.parent.parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from app.core.config import get_settings
from app.core.database import get_db_conn
from app.core.security import require_roles
from etl.run_etl import run_etl

router = APIRouter(prefix="/api/admin", tags=["admin"])
admin_only = require_roles(["admin"])


class RulePayload(BaseModel):
    codigo_regla: str
    nombre_regla: str
    umbral_condicion: str
    kpi_objetivo: str
    operador: str
    umbral_valor: float
    severidad: str  # Informativa | Moderada | Critica
    tipo_recomendacion: str
    texto_recomendacion: str
    referencia_cientifica: str = "Buysse et al. (1989); Taoka et al. (2017)"
    activo: bool = True


class RoleUpdatePayload(BaseModel):
    rol: str
    activo: Optional[bool] = None


class AiConfigPayload(BaseModel):
    gemini_api_key: str = ""


@router.get("/rules")
def list_rules(user=Depends(admin_only)):
    with get_db_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT * FROM glympho_oltp.regla_decision ORDER BY regla_id")
            rows = cur.fetchall()
    return [
        {**r, "umbral_valor": float(r["umbral_valor"]), "actualizado_en": r["actualizado_en"].isoformat()}
        for r in rows
    ]


@router.post("/rules")
def create_rule(body: RulePayload, user=Depends(admin_only)):
    with get_db_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO glympho_oltp.regla_decision (
                    codigo_regla, nombre_regla, umbral_condicion, kpi_objetivo, operador,
                    umbral_valor, severidad, tipo_recomendacion, texto_recomendacion,
                    referencia_cientifica, activo
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                RETURNING *
                """,
                (
                    body.codigo_regla.strip().upper(),
                    body.nombre_regla.strip(),
                    body.umbral_condicion.strip(),
                    body.kpi_objetivo.strip().upper(),
                    body.operador.strip(),
                    body.umbral_valor,
                    body.severidad,
                    body.tipo_recomendacion.strip(),
                    body.texto_recomendacion.strip(),
                    body.referencia_cientifica.strip(),
                    body.activo,
                ),
            )
            created = cur.fetchone()
        conn.commit()
    return {**created, "umbral_valor": float(created["umbral_valor"]), "actualizado_en": created["actualizado_en"].isoformat()}


@router.put("/rules/{regla_id}")
def update_rule(regla_id: int, body: RulePayload, user=Depends(admin_only)):
    with get_db_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                UPDATE glympho_oltp.regla_decision
                SET codigo_regla = %s, nombre_regla = %s, umbral_condicion = %s,
                    kpi_objetivo = %s, operador = %s, umbral_valor = %s,
                    severidad = %s, tipo_recomendacion = %s, texto_recomendacion = %s,
                    referencia_cientifica = %s, activo = %s, actualizado_en = NOW()
                WHERE regla_id = %s
                RETURNING *
                """,
                (
                    body.codigo_regla.strip().upper(),
                    body.nombre_regla.strip(),
                    body.umbral_condicion.strip(),
                    body.kpi_objetivo.strip().upper(),
                    body.operador.strip(),
                    body.umbral_valor,
                    body.severidad,
                    body.tipo_recomendacion.strip(),
                    body.texto_recomendacion.strip(),
                    body.referencia_cientifica.strip(),
                    body.activo,
                    regla_id,
                ),
            )
            updated = cur.fetchone()
        conn.commit()
    if not updated:
        raise HTTPException(status_code=404, detail="Regla no encontrada.")
    return {**updated, "umbral_valor": float(updated["umbral_valor"]), "actualizado_en": updated["actualizado_en"].isoformat()}


@router.delete("/rules/{regla_id}")
def delete_rule(regla_id: int, user=Depends(admin_only)):
    with get_db_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM glympho_oltp.regla_decision WHERE regla_id = %s RETURNING regla_id", (regla_id,))
            deleted = cur.fetchone()
        conn.commit()
    if not deleted:
        raise HTTPException(status_code=404, detail="Regla no encontrada.")
    return {"deleted": regla_id}


@router.get("/ai-logs")
def list_ai_logs(user=Depends(admin_only)):
    with get_db_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT i.interpretacion_id, i.modelo_llm, i.nivel_resumen, i.estado_validacion,
                       i.resumen_texto, i.fecha_generacion, p.codigo_anonimo AS participante_codigo
                FROM glympho_oltp.interpretacion_gemini i
                LEFT JOIN glympho_oltp.participante p ON p.participante_id = i.participante_id
                ORDER BY i.interpretacion_id DESC
                LIMIT 25
                """
            )
            rows = cur.fetchall()
    return [{**r, "fecha_generacion": r["fecha_generacion"].isoformat()} for r in rows]


@router.get("/users")
def list_users(user=Depends(admin_only)):
    with get_db_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT u.id, u.email, u.nombre_display, u.rol, u.activo, u.creado_en,
                       p.codigo_anonimo AS participante_codigo
                FROM glympho_oltp.usuario u
                LEFT JOIN glympho_oltp.participante p ON p.usuario_id = u.id
                ORDER BY u.id
                """
            )
            rows = cur.fetchall()
    return [{**r, "creado_en": r["creado_en"].isoformat()} for r in rows]


@router.patch("/users/{user_id}/role")
def update_user_role(user_id: int, body: RoleUpdatePayload, user=Depends(admin_only)):
    if body.rol not in ("participante", "investigador", "analista", "admin"):
        raise HTTPException(status_code=400, detail="Rol invalido.")
    with get_db_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                UPDATE glympho_oltp.usuario
                SET rol = %s, activo = COALESCE(%s, activo)
                WHERE id = %s
                RETURNING id, email, nombre_display, rol, activo
                """,
                (body.rol, body.activo, user_id),
            )
            updated = cur.fetchone()
        conn.commit()
    if not updated:
        raise HTTPException(status_code=404, detail="Usuario no encontrado.")
    return updated


@router.post("/etl/run")
def trigger_etl(user=Depends(admin_only)):
    settings = get_settings()
    return run_etl(origen=f"admin_panel:{user['email']}", dsn=settings.pg_dsn)


@router.get("/etl/logs")
def etl_logs(user=Depends(admin_only)):
    with get_db_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT * FROM glympho_dw.etl_ejecucion_log ORDER BY id DESC LIMIT 20")
            rows = cur.fetchall()
    return [
        {**r, "inicio": r["inicio"].isoformat(), "fin": r["fin"].isoformat() if r["fin"] else None}
        for r in rows
    ]


@router.get("/ai-config")
def get_ai_config(user=Depends(admin_only)):
    settings = get_settings()
    with get_db_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT valor FROM glympho_oltp.configuracion_sistema WHERE clave = 'gemini_api_key'")
            row = cur.fetchone()
    db_key = row["valor"] if row else ""
    effective = db_key or settings.gemini_api_key
    return {
        "configured": bool(effective),
        "model": settings.gemini_model,
        "masked_key": (effective[:6] + "..." + effective[-4:]) if len(effective) > 10 else "",
    }


@router.put("/ai-config")
def set_ai_config(body: AiConfigPayload, user=Depends(admin_only)):
    with get_db_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO glympho_oltp.configuracion_sistema (clave, valor, actualizado_en)
                VALUES ('gemini_api_key', %s, NOW())
                ON CONFLICT (clave) DO UPDATE SET valor = EXCLUDED.valor, actualizado_en = NOW()
                """,
                (body.gemini_api_key.strip(),),
            )
        conn.commit()
    return {"configured": bool(body.gemini_api_key.strip())}

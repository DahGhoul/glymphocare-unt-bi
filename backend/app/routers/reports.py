from __future__ import annotations

import json
import re
import time
from datetime import date
from decimal import Decimal
from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from pydantic import BaseModel

from app.core.database import get_db_conn
from app.core.security import get_current_user, require_roles
from app.services.pdf_service import export_report_csv, export_report_pdf
from app.services.reports_service import generate_report_data

router = APIRouter(prefix="/api/reports", tags=["reports"])
report_roles = require_roles(["analista", "admin"])


class ExportRequest(BaseModel):
    report_type: str  # facultades | evolucion | asociacion_reglas
    format: str       # pdf | csv
    filters: Dict[str, Any] = {}


@router.get("/preview/{report_type}")
def preview_report(
    report_type: str,
    facultad: Optional[str] = Query(default=None),
    carrera: Optional[str] = Query(default=None),
    ciclo: Optional[int] = Query(default=None),
    sexo: Optional[str] = Query(default=None),
    user=Depends(report_roles),
):
    if report_type not in ("facultades", "evolucion", "asociacion_reglas"):
        raise HTTPException(status_code=400, detail="Tipo de reporte no valido.")
    filters = {
        "facultad": facultad or None,
        "carrera": carrera or None,
        "ciclo": ciclo,
        "sexo": sexo or None,
    }
    with get_db_conn() as conn:
        return generate_report_data(conn, report_type, filters)


@router.post("/export")
def export_report(body: ExportRequest, user=Depends(report_roles)):
    if body.report_type not in ("facultades", "evolucion", "asociacion_reglas"):
        raise HTTPException(status_code=400, detail="Tipo de reporte no valido.")
    if body.format not in ("pdf", "csv"):
        raise HTTPException(status_code=400, detail="Formato debe ser 'pdf' o 'csv'.")

    with get_db_conn() as conn:
        report = generate_report_data(conn, body.report_type, body.filters)
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO glympho_oltp.reporte_generado (usuario_id, tipo, formato, parametros_json)
                VALUES (%s, %s, %s, %s::jsonb)
                """,
                (user["id"], body.report_type, body.format, json.dumps(body.filters, default=str)),
            )
        conn.commit()

    if body.format == "csv":
        content = export_report_csv(report)
        media = "text/csv; charset=utf-8"
        ext = "csv"
    else:
        content = export_report_pdf(report)
        media = "application/pdf"
        ext = "pdf"

    filename = f"glymphocare_{body.report_type}_{date.today().isoformat()}.{ext}"
    return Response(
        content=content,
        media_type=media,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/history")
def report_history(user=Depends(report_roles)):
    with get_db_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT r.id, r.tipo, r.formato, r.fecha, u.nombre_display AS generado_por
                FROM glympho_oltp.reporte_generado r
                LEFT JOIN glympho_oltp.usuario u ON u.id = r.usuario_id
                ORDER BY r.id DESC
                LIMIT 20
                """
            )
            rows = cur.fetchall()
    return [{**r, "fecha": r["fecha"].isoformat()} for r in rows]


SQL_EVIDENCE_QUERIES: Dict[str, Dict[str, str]] = {
    "kpi01_facultades": {
        "title": "KPI-01 · Mala calidad del sueño (PSQI > 5) por Facultad y Carrera",
        "description": "Calcula SUM(Indicador_Mal_Dormidor) / SUM(Cantidad_Evaluaciones_PSQI) desde hecho_evaluacion_psqi sin duplicar por componente.",
        "sql": """SELECT dp.facultad, dp.carrera,
       SUM(h.cantidad_evaluaciones_psqi) AS evals_psqi,
       SUM(h.indicador_mal_dormidor) AS malos_dormidores,
       ROUND(SUM(h.indicador_mal_dormidor) * 100.0 / NULLIF(SUM(h.cantidad_evaluaciones_psqi), 0), 2) AS kpi01_pct_mala_calidad,
       ROUND(AVG(h.puntaje_global_psqi)::numeric, 2) AS psqi_promedio
FROM glympho_dw.hecho_evaluacion_psqi h
JOIN glympho_dw.dim_participante dp ON dp.participante_key = h.participante_key
GROUP BY dp.facultad, dp.carrera
ORDER BY kpi01_pct_mala_calidad DESC;""",
    },
    "kpi02_evolucion": {
        "title": "KPI-02 · Evolución individual favorable NULL-safe (PSQI y DTI-ALPS)",
        "description": "Evalua seguimientos con >= 2 mediciones: Delta PSQI < 0 (mejora sueño) y Delta ALPS > 0 (mejora glinfática).",
        "sql": """SELECT dp.facultad,
       COUNT(h.indicador_evolucion_favorable_psqi) AS seguimientos_psqi,
       SUM(h.indicador_evolucion_favorable_psqi) AS favorables_psqi,
       ROUND(SUM(h.indicador_evolucion_favorable_psqi)*100.0 / NULLIF(COUNT(h.indicador_evolucion_favorable_psqi),0), 1) AS kpi02_psqi_pct
FROM glympho_dw.hecho_evaluacion_psqi h
JOIN glympho_dw.dim_participante dp ON dp.participante_key = h.participante_key
GROUP BY dp.facultad
ORDER BY kpi02_psqi_pct DESC;""",
    },
    "kpi03_brecha_alps": {
        "title": "KPI-03 · Brecha de deterioro glinfático (Cruce 1 a 1 PSQI vs. DTI-ALPS)",
        "description": "Drill-across de última medición vigente por participante comparando ALPS en buenos (<=5) vs. malos (>5) dormidores.",
        "sql": """WITH ult_p AS (
  SELECT DISTINCT ON (h.participante_key) h.participante_key, h.puntaje_global_psqi, h.indicador_mal_dormidor
  FROM glympho_dw.hecho_evaluacion_psqi h
  JOIN glympho_dw.dim_tiempo dt ON dt.tiempo_key = h.tiempo_key
  ORDER BY h.participante_key, dt.fecha DESC
),
ult_a AS (
  SELECT DISTINCT ON (a.participante_key) a.participante_key, a.indice_dti_alps
  FROM glympho_dw.hecho_limpieza_cerebral_alps a
  JOIN glympho_dw.dim_tiempo dt ON dt.tiempo_key = a.tiempo_key
  ORDER BY a.participante_key, dt.fecha DESC
)
SELECT COUNT(*) AS participantes_emparejados,
       ROUND(AVG(ua.indice_dti_alps) FILTER (WHERE up.indicador_mal_dormidor = 0)::numeric, 4) AS alps_buenos,
       ROUND(AVG(ua.indice_dti_alps) FILTER (WHERE up.indicador_mal_dormidor = 1)::numeric, 4) AS alps_malos,
       ROUND((AVG(ua.indice_dti_alps) FILTER (WHERE up.indicador_mal_dormidor = 0)
            - AVG(ua.indice_dti_alps) FILTER (WHERE up.indicador_mal_dormidor = 1))::numeric, 4) AS brecha_kpi03,
       ROUND(CORR(up.puntaje_global_psqi, ua.indice_dti_alps)::numeric, 4) AS pearson_r
FROM ult_p up
JOIN ult_a ua ON ua.participante_key = up.participante_key;""",
    },
    "kpi04_protocolos_alps": {
        "title": "KPI-04 · Función glinfática preservada (DTI-ALPS >= 1.30) por Pipeline",
        "description": "Consulta sobre hecho_limpieza_cerebral_alps y dim_neuroimagen_roi (FSL / alps).",
        "sql": """SELECT r.pipeline, r.roi_descripcion,
       SUM(a.cantidad_mediciones_alps) AS total_mediciones,
       SUM(a.indicador_alps_preservado) AS alps_preservados,
       ROUND(SUM(a.indicador_alps_preservado)*100.0 / NULLIF(SUM(a.cantidad_mediciones_alps),0), 1) AS kpi04_pct_preservado,
       ROUND(AVG(a.indice_dti_alps)::numeric, 4) AS alps_promedio
FROM glympho_dw.hecho_limpieza_cerebral_alps a
JOIN glympho_dw.dim_neuroimagen_roi r ON r.neuroimagen_roi_key = a.neuroimagen_roi_key
GROUP BY r.pipeline, r.roi_descripcion;""",
    },
    "kpi05_reglas_ia": {
        "title": "KPI-05 · Auditoría de Reglas Deterministas e Interpretaciones Gemini",
        "description": "Conteo de recomendaciones, alertas críticas y validaciones IA en hecho_recomendacion_ia.",
        "sql": """SELECT reg.codigo_regla, reg.severidad, ia.estado_validacion,
       SUM(f.cantidad_recomendaciones) AS recomendaciones,
       SUM(f.cantidad_alertas_criticas) AS alertas_criticas,
       SUM(f.cantidad_interpretaciones_validadas) AS ia_aprobadas
FROM glympho_dw.hecho_recomendacion_ia f
JOIN glympho_dw.dim_regla_decision reg ON reg.regla_decision_key = f.regla_decision_key
JOIN glympho_dw.dim_interpretacion_ia ia ON ia.interpretacion_ia_key = f.interpretacion_ia_key
GROUP BY reg.codigo_regla, reg.severidad, ia.estado_validacion
ORDER BY recomendaciones DESC;""",
    },
    "psqi_componentes_c1_c7": {
        "title": "PSQI · Desglose de los 7 Componentes (C1–C7) en Grano Puro",
        "description": "Identifica qué componentes (latencia, eficiencia, duración, disfunción) están más alterados (>= 2).",
        "sql": """SELECT dc.codigo, dc.nombre_componente, dc.dominio_sueno,
       COUNT(*) AS evaluaciones,
       ROUND(AVG(hd.puntaje_componente_psqi)::numeric, 2) AS promedio_0_3,
       SUM(hd.indicador_componente_alterado) AS alterados_ge_2,
       ROUND(AVG(hd.indicador_componente_alterado)*100.0, 1) AS pct_alterados
FROM glympho_dw.hecho_detalle_componente_psqi hd
JOIN glympho_dw.dim_componente_psqi dc ON dc.componente_psqi_key = hd.componente_psqi_key
GROUP BY dc.codigo, dc.nombre_componente, dc.dominio_sueno
ORDER BY dc.codigo;""",
    },
}


class SqlRunRequest(BaseModel):
    query_id: str | None = None
    custom_sql: str | None = None


_FORBIDDEN_SQL = re.compile(
    r"\b(INSERT|UPDATE|DELETE|DROP|ALTER|TRUNCATE|CREATE|GRANT|REVOKE|COPY|EXECUTE|CALL|VACUUM|MERGE)\b",
    re.IGNORECASE,
)


def _validate_readonly_sql(raw_sql: str) -> str:
    sql = raw_sql.strip().rstrip(";").strip()
    if not sql:
        raise HTTPException(status_code=400, detail="La consulta SQL está vacía.")
    if ";" in sql:
        raise HTTPException(status_code=400, detail="Solo se permite una sentencia SELECT por ejecución.")
    if not re.match(r"^(SELECT|WITH)\b", sql, re.IGNORECASE):
        raise HTTPException(status_code=400, detail="Solo se permiten consultas de lectura (SELECT / WITH).")
    if _FORBIDDEN_SQL.search(sql):
        raise HTTPException(status_code=400, detail="Consulta rechazada: contiene palabras clave de escritura.")
    return sql


@router.get("/sql-evidence")
def list_sql_evidence(user=Depends(get_current_user)):
    return [
        {"id": k, "title": v["title"], "description": v["description"], "sql": v["sql"]}
        for k, v in SQL_EVIDENCE_QUERIES.items()
    ]


@router.post("/sql-evidence/run")
def run_sql_evidence(body: SqlRunRequest, user=Depends(get_current_user)):
    if body.custom_sql and body.custom_sql.strip():
        sql_to_run = _validate_readonly_sql(body.custom_sql)
        title = "Consulta SQL personalizada (solo lectura)"
        qid = "custom"
    else:
        spec = SQL_EVIDENCE_QUERIES.get(body.query_id or "")
        if not spec:
            raise HTTPException(status_code=400, detail="Consulta SQL no autorizada.")
        sql_to_run = spec["sql"]
        title = spec["title"]
        qid = body.query_id or "preset"

    t0 = time.perf_counter()
    try:
        with get_db_conn() as conn:
            with conn.cursor() as cur:
                cur.execute("SET LOCAL TRANSACTION READ ONLY")
                cur.execute("SET LOCAL statement_timeout = '5000'")
                cur.execute(sql_to_run)
                raw_rows = cur.fetchall()
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Error SQL: {str(exc).splitlines()[0]}")
    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 1)

    columns = list(raw_rows[0].keys()) if raw_rows else []
    clean_rows = [
        {k: (float(v) if isinstance(v, Decimal) else v) for k, v in r.items()}
        for r in raw_rows[:500]
    ]

    return {
        "query_id": qid,
        "title": title,
        "sql": sql_to_run,
        "columns": columns,
        "rows": clean_rows,
        "row_count": len(clean_rows),
        "elapsed_ms": elapsed_ms,
        "engine": "Amazon RDS · PostgreSQL 16 (glympho_dw)",
    }

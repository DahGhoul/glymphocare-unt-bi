from __future__ import annotations

from datetime import date
from typing import Any, Dict, List, Optional, Tuple

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from app.core.database import get_db_conn
from app.core.security import get_current_user
from app.services.rules_engine import evaluate_rules
from app.services.stats_service import boxplot_stats, compute_psqi_alps_association
from etl.psqi_calculator import compute_dti_alps

router = APIRouter(prefix="/api/dashboard", tags=["dashboard"])


class VerifyAlpsRequest(BaseModel):
    dxx_proy: float = Field(gt=0.05, le=3.0)
    dxx_asoc: float = Field(gt=0.05, le=3.0)
    dyy_proy: float = Field(gt=0.05, le=3.0)
    dzz_asoc: float = Field(gt=0.05, le=3.0)
    indice_reportado: Optional[float] = Field(default=None, ge=0.5, le=3.0)


def _extract_filters(
    date_from: Optional[date] = None,
    date_to: Optional[date] = None,
    facultad: Optional[str] = None,
    carrera: Optional[str] = None,
    ciclo: Optional[int] = None,
    sexo: Optional[str] = None,
    categoria_psqi: Optional[str] = None,
    pipeline: Optional[str] = None,
    dia_semana: Optional[str] = None,
) -> Dict[str, Any]:
    return {
        "date_from": date_from,
        "date_to": date_to,
        "facultad": facultad or None,
        "carrera": carrera or None,
        "ciclo": ciclo,
        "sexo": sexo or None,
        "categoria_psqi": categoria_psqi or None,
        "pipeline": pipeline or None,
        "dia_semana": dia_semana or None,
    }


def _where_psqi(filters: Dict[str, Any]) -> Tuple[str, List[Any]]:
    clauses: List[str] = []
    params: List[Any] = []
    if filters.get("date_from"):
        clauses.append("dt.fecha >= %s")
        params.append(filters["date_from"])
    if filters.get("date_to"):
        clauses.append("dt.fecha <= %s")
        params.append(filters["date_to"])
    if filters.get("dia_semana"):
        clauses.append("dt.dia_semana = %s")
        params.append(filters["dia_semana"])
    if filters.get("facultad"):
        clauses.append("dp.facultad = %s")
        params.append(filters["facultad"])
    if filters.get("carrera"):
        clauses.append("dp.carrera = %s")
        params.append(filters["carrera"])
    if filters.get("ciclo"):
        clauses.append("dp.ciclo_academico = %s")
        params.append(int(filters["ciclo"]))
    if filters.get("sexo"):
        clauses.append("dp.sexo = %s")
        params.append(filters["sexo"])
    if filters.get("categoria_psqi"):
        clauses.append("dcat.categoria_psqi = %s")
        params.append(filters["categoria_psqi"])
    return ("WHERE " + " AND ".join(clauses), params) if clauses else ("", [])


def _where_alps(filters: Dict[str, Any]) -> Tuple[str, List[Any]]:
    clauses: List[str] = []
    params: List[Any] = []
    if filters.get("date_from"):
        clauses.append("dt.fecha >= %s")
        params.append(filters["date_from"])
    if filters.get("date_to"):
        clauses.append("dt.fecha <= %s")
        params.append(filters["date_to"])
    if filters.get("dia_semana"):
        clauses.append("dt.dia_semana = %s")
        params.append(filters["dia_semana"])
    if filters.get("facultad"):
        clauses.append("dp.facultad = %s")
        params.append(filters["facultad"])
    if filters.get("carrera"):
        clauses.append("dp.carrera = %s")
        params.append(filters["carrera"])
    if filters.get("ciclo"):
        clauses.append("dp.ciclo_academico = %s")
        params.append(int(filters["ciclo"]))
    if filters.get("sexo"):
        clauses.append("dp.sexo = %s")
        params.append(filters["sexo"])
    if filters.get("pipeline"):
        clauses.append("droi.pipeline = %s")
        params.append(filters["pipeline"])
    return ("WHERE " + " AND ".join(clauses), params) if clauses else ("", [])


def _where_part_only(filters: Dict[str, Any]) -> Tuple[str, List[Any]]:
    clauses: List[str] = []
    params: List[Any] = []
    if filters.get("facultad"):
        clauses.append("dp.facultad = %s")
        params.append(filters["facultad"])
    if filters.get("carrera"):
        clauses.append("dp.carrera = %s")
        params.append(filters["carrera"])
    if filters.get("ciclo"):
        clauses.append("dp.ciclo_academico = %s")
        params.append(int(filters["ciclo"]))
    if filters.get("sexo"):
        clauses.append("dp.sexo = %s")
        params.append(filters["sexo"])
    return ("WHERE " + " AND ".join(clauses), params) if clauses else ("", [])


def _semaforo_bajo_es_mejor(val: Optional[float], green_max: float, yellow_max: float) -> str:
    if val is None:
        return "neutral"
    if val <= green_max:
        return "verde"
    if val <= yellow_max:
        return "amarillo"
    return "rojo"


def _semaforo_alto_es_mejor(val: Optional[float], green_min: float, yellow_min: float) -> str:
    if val is None:
        return "neutral"
    if val >= green_min:
        return "verde"
    if val >= yellow_min:
        return "amarillo"
    return "rojo"


@router.get("/filters")
def get_filter_options(user=Depends(get_current_user)):
    with get_db_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT DISTINCT facultad FROM glympho_dw.dim_participante ORDER BY facultad")
            facultades = [r["facultad"] for r in cur.fetchall()]

            cur.execute("SELECT DISTINCT carrera, facultad FROM glympho_dw.dim_participante ORDER BY facultad, carrera")
            carreras = cur.fetchall()

            cur.execute("SELECT DISTINCT ciclo_academico FROM glympho_dw.dim_participante ORDER BY ciclo_academico")
            ciclos = [r["ciclo_academico"] for r in cur.fetchall()]

            cur.execute("SELECT DISTINCT sexo FROM glympho_dw.dim_participante ORDER BY sexo")
            sexos = [r["sexo"] for r in cur.fetchall()]

            cur.execute("SELECT categoria_psqi FROM glympho_dw.dim_categoria_psqi ORDER BY orden")
            categorias_psqi = [r["categoria_psqi"] for r in cur.fetchall()]

            cur.execute("SELECT DISTINCT pipeline FROM glympho_dw.dim_neuroimagen_roi ORDER BY pipeline")
            pipelines = [r["pipeline"] for r in cur.fetchall()]

            cur.execute("SELECT DISTINCT dia_semana_num, dia_semana FROM glympho_dw.dim_tiempo ORDER BY dia_semana_num")
            dias_semana = [r["dia_semana"] for r in cur.fetchall()]

            cur.execute("SELECT MIN(fecha) AS min_f, MAX(fecha) AS max_f FROM glympho_dw.dim_tiempo")
            dr = cur.fetchone()
    return {
        "facultades": facultades,
        "carreras": carreras,
        "ciclos": ciclos,
        "sexos": sexos,
        "categorias_psqi": categorias_psqi,
        "pipelines": pipelines,
        "dias_semana": dias_semana,
        "date_range": {
            "min": dr["min_f"].isoformat() if dr and dr["min_f"] else None,
            "max": dr["max_f"].isoformat() if dr and dr["max_f"] else None,
        },
    }


def compute_executive_payload(conn, filters: Dict[str, Any]) -> Dict[str, Any]:
    w_psqi, p_psqi = _where_psqi(filters)
    w_alps, p_alps = _where_alps(filters)
    w_part, p_part = _where_part_only(filters)

    with conn.cursor() as cur:
        # KPI-01 + KPI-02 PSQI
        cur.execute(
            f"""
            SELECT
                COUNT(DISTINCT h.participante_key) AS n_part_psqi,
                COALESCE(SUM(h.cantidad_evaluaciones_psqi), 0) AS total_evals,
                COALESCE(SUM(h.indicador_mal_dormidor), 0) AS malos_evals,
                AVG(h.puntaje_global_psqi) AS avg_psqi,
                COUNT(h.indicador_evolucion_favorable_psqi) AS seg_psqi,
                COALESCE(SUM(h.indicador_evolucion_favorable_psqi), 0) AS fav_psqi
            FROM glympho_dw.hecho_evaluacion_psqi h
            JOIN glympho_dw.dim_tiempo dt ON dt.tiempo_key = h.tiempo_key
            JOIN glympho_dw.dim_participante dp ON dp.participante_key = h.participante_key
            JOIN glympho_dw.dim_categoria_psqi dcat ON dcat.categoria_psqi_key = h.categoria_psqi_key
            {w_psqi}
            """,
            p_psqi,
        )
        r_psqi = cur.fetchone()

        # KPI-04 + KPI-02 ALPS
        cur.execute(
            f"""
            SELECT
                COUNT(DISTINCT a.participante_key) AS n_part_alps,
                COALESCE(SUM(a.cantidad_mediciones_alps), 0) AS total_alps,
                COALESCE(SUM(a.indicador_alps_preservado), 0) AS alps_preservados,
                AVG(a.indice_dti_alps) AS avg_alps,
                COUNT(a.indicador_evolucion_favorable_alps) AS seg_alps,
                COALESCE(SUM(a.indicador_evolucion_favorable_alps), 0) AS fav_alps
            FROM glympho_dw.hecho_limpieza_cerebral_alps a
            JOIN glympho_dw.dim_tiempo dt ON dt.tiempo_key = a.tiempo_key
            JOIN glympho_dw.dim_participante dp ON dp.participante_key = a.participante_key
            JOIN glympho_dw.dim_neuroimagen_roi droi ON droi.neuroimagen_roi_key = a.neuroimagen_roi_key
            {w_alps}
            """,
            p_alps,
        )
        r_alps = cur.fetchone()

        # KPI-03 (drill-across 1 a 1 ultima medicion vigente)
        cur.execute(
            f"""
            WITH ult_p AS (
                SELECT DISTINCT ON (h.participante_key)
                    h.participante_key, h.puntaje_global_psqi, h.indicador_mal_dormidor
                FROM glympho_dw.hecho_evaluacion_psqi h
                JOIN glympho_dw.dim_tiempo dt ON dt.tiempo_key = h.tiempo_key
                JOIN glympho_dw.dim_participante dp ON dp.participante_key = h.participante_key
                JOIN glympho_dw.dim_categoria_psqi dcat ON dcat.categoria_psqi_key = h.categoria_psqi_key
                {w_psqi}
                ORDER BY h.participante_key, dt.fecha DESC
            ),
            ult_a AS (
                SELECT DISTINCT ON (a.participante_key)
                    a.participante_key, a.indice_dti_alps
                FROM glympho_dw.hecho_limpieza_cerebral_alps a
                JOIN glympho_dw.dim_tiempo dt ON dt.tiempo_key = a.tiempo_key
                JOIN glympho_dw.dim_participante dp ON dp.participante_key = a.participante_key
                JOIN glympho_dw.dim_neuroimagen_roi droi ON droi.neuroimagen_roi_key = a.neuroimagen_roi_key
                {w_alps}
                ORDER BY a.participante_key, dt.fecha DESC
            )
            SELECT up.puntaje_global_psqi, up.indicador_mal_dormidor, ua.indice_dti_alps
            FROM ult_p up
            JOIN ult_a ua ON ua.participante_key = up.participante_key
            """,
            p_psqi + p_alps,
        )
        paired = cur.fetchall()
        good_alps = [float(r["indice_dti_alps"]) for r in paired if r["indicador_mal_dormidor"] == 0]
        poor_alps = [float(r["indice_dti_alps"]) for r in paired if r["indicador_mal_dormidor"] == 1]
        mean_good = round(sum(good_alps) / len(good_alps), 4) if good_alps else None
        mean_poor = round(sum(poor_alps) / len(poor_alps), 4) if poor_alps else None
        brecha_kpi03 = (
            round(mean_good - mean_poor, 4)
            if (mean_good is not None and mean_poor is not None)
            else None
        )
        assoc = compute_psqi_alps_association(
            [float(r["puntaje_global_psqi"]) for r in paired],
            [float(r["indice_dti_alps"]) for r in paired],
        )

        # KPI-05 (Recomendaciones y alertas criticas)
        cur.execute(
            f"""
            SELECT
                COALESCE(SUM(f.cantidad_recomendaciones), 0) AS total_recs,
                COALESCE(SUM(f.cantidad_alertas_criticas), 0) AS total_criticas,
                COALESCE(SUM(f.cantidad_interpretaciones_validadas), 0) AS total_ia_ok
            FROM glympho_dw.hecho_recomendacion_ia f
            JOIN glympho_dw.dim_participante dp ON dp.participante_key = f.participante_key
            {w_part}
            """,
            p_part,
        )
        r_rec = cur.fetchone()

        # Total interpretaciones reales en OLTP (incluye nivel Cohorte/Facultad/Individual)
        cur.execute(
            """
            SELECT
                COUNT(*) FILTER (WHERE estado_validacion = 'APROBADA') AS aprobadas,
                COUNT(*) FILTER (WHERE estado_validacion = 'RECHAZADA') AS rechazadas
            FROM glympho_oltp.interpretacion_gemini
            """
        )
        ia_audit = cur.fetchone()

        # Comparativa por Facultad
        cur.execute(
            f"""
            WITH psqi_fac AS (
                SELECT
                    dp.facultad,
                    COUNT(DISTINCT h.participante_key) AS participantes,
                    SUM(h.cantidad_evaluaciones_psqi) AS evals,
                    ROUND(AVG(h.puntaje_global_psqi)::numeric, 2) AS psqi_prom,
                    ROUND(SUM(h.indicador_mal_dormidor) * 100.0 / NULLIF(SUM(h.cantidad_evaluaciones_psqi), 0), 1) AS tasa_mala
                FROM glympho_dw.hecho_evaluacion_psqi h
                JOIN glympho_dw.dim_tiempo dt ON dt.tiempo_key = h.tiempo_key
                JOIN glympho_dw.dim_participante dp ON dp.participante_key = h.participante_key
                JOIN glympho_dw.dim_categoria_psqi dcat ON dcat.categoria_psqi_key = h.categoria_psqi_key
                {w_psqi}
                GROUP BY dp.facultad
            ),
            alps_fac AS (
                SELECT
                    dp.facultad,
                    SUM(a.cantidad_mediciones_alps) AS meds,
                    ROUND(AVG(a.indice_dti_alps)::numeric, 4) AS alps_prom,
                    ROUND(SUM(a.indicador_alps_preservado) * 100.0 / NULLIF(SUM(a.cantidad_mediciones_alps), 0), 1) AS tasa_preservado
                FROM glympho_dw.hecho_limpieza_cerebral_alps a
                JOIN glympho_dw.dim_tiempo dt ON dt.tiempo_key = a.tiempo_key
                JOIN glympho_dw.dim_participante dp ON dp.participante_key = a.participante_key
                JOIN glympho_dw.dim_neuroimagen_roi droi ON droi.neuroimagen_roi_key = a.neuroimagen_roi_key
                {w_alps}
                GROUP BY dp.facultad
            )
            SELECT
                COALESCE(pf.facultad, af.facultad) AS facultad,
                COALESCE(pf.participantes, 0) AS participantes,
                COALESCE(pf.evals, 0) AS evaluaciones_psqi,
                pf.psqi_prom,
                pf.tasa_mala,
                COALESCE(af.meds, 0) AS mediciones_alps,
                af.alps_prom,
                af.tasa_preservado
            FROM psqi_fac pf
            FULL OUTER JOIN alps_fac af ON af.facultad = pf.facultad
            ORDER BY tasa_mala DESC NULLS LAST
            """,
            p_psqi + p_alps,
        )
        by_facultad = [
            {
                "facultad": r["facultad"],
                "participantes": int(r["participantes"]),
                "evaluaciones_psqi": int(r["evaluaciones_psqi"]),
                "psqi_promedio": float(r["psqi_prom"]) if r["psqi_prom"] is not None else None,
                "tasa_mala_calidad_pct": float(r["tasa_mala"]) if r["tasa_mala"] is not None else None,
                "mediciones_alps": int(r["mediciones_alps"]),
                "alps_promedio": float(r["alps_prom"]) if r["alps_prom"] is not None else None,
                "tasa_alps_preservado_pct": float(r["tasa_preservado"]) if r["tasa_preservado"] is not None else None,
            }
            for r in cur.fetchall()
        ]

        # Tendencia temporal (por fecha de corte)
        cur.execute(
            f"""
            WITH t_psqi AS (
                SELECT dt.anio, dt.mes, dt.mes_nombre,
                       ROUND(AVG(h.puntaje_global_psqi)::numeric, 2) AS psqi_prom,
                       ROUND(SUM(h.indicador_mal_dormidor)*100.0/NULLIF(SUM(h.cantidad_evaluaciones_psqi),0), 1) AS tasa_mala
                FROM glympho_dw.hecho_evaluacion_psqi h
                JOIN glympho_dw.dim_tiempo dt ON dt.tiempo_key = h.tiempo_key
                JOIN glympho_dw.dim_participante dp ON dp.participante_key = h.participante_key
                JOIN glympho_dw.dim_categoria_psqi dcat ON dcat.categoria_psqi_key = h.categoria_psqi_key
                {w_psqi}
                GROUP BY dt.anio, dt.mes, dt.mes_nombre
            ),
            t_alps AS (
                SELECT dt.anio, dt.mes, dt.mes_nombre,
                       ROUND(AVG(a.indice_dti_alps)::numeric, 4) AS alps_prom
                FROM glympho_dw.hecho_limpieza_cerebral_alps a
                JOIN glympho_dw.dim_tiempo dt ON dt.tiempo_key = a.tiempo_key
                JOIN glympho_dw.dim_participante dp ON dp.participante_key = a.participante_key
                JOIN glympho_dw.dim_neuroimagen_roi droi ON droi.neuroimagen_roi_key = a.neuroimagen_roi_key
                {w_alps}
                GROUP BY dt.anio, dt.mes, dt.mes_nombre
            )
            SELECT
                COALESCE(tp.anio, ta.anio) AS anio,
                COALESCE(tp.mes, ta.mes) AS mes,
                COALESCE(tp.mes_nombre, ta.mes_nombre) AS mes_nombre,
                tp.psqi_prom,
                tp.tasa_mala,
                ta.alps_prom
            FROM t_psqi tp
            FULL OUTER JOIN t_alps ta ON ta.anio = tp.anio AND ta.mes = tp.mes
            ORDER BY anio, mes
            """,
            p_psqi + p_alps,
        )
        timeline = [
            {
                "periodo": f"{r['mes_nombre']} {r['anio']}",
                "psqi_promedio": float(r["psqi_prom"]) if r["psqi_prom"] is not None else None,
                "tasa_mala_calidad_pct": float(r["tasa_mala"]) if r["tasa_mala"] is not None else None,
                "alps_promedio": float(r["alps_prom"]) if r["alps_prom"] is not None else None,
            }
            for r in cur.fetchall()
        ]

        # Resumen de reglas disparadas
        cur.execute(
            f"""
            SELECT reg.codigo_regla, reg.nombre_regla, reg.severidad, ord.texto_recomendacion,
                   SUM(f.cantidad_recomendaciones) AS disparos
            FROM glympho_dw.hecho_recomendacion_ia f
            JOIN glympho_dw.dim_regla_decision reg ON reg.regla_decision_key = f.regla_decision_key
            JOIN glympho_oltp.regla_decision ord ON ord.regla_id = reg.regla_id_oltp
            JOIN glympho_dw.dim_participante dp ON dp.participante_key = f.participante_key
            {w_part}
            GROUP BY reg.codigo_regla, reg.nombre_regla, reg.severidad, ord.texto_recomendacion
            ORDER BY disparos DESC
            """,
            p_part,
        )
        rules_summary = [
            {
                "codigo_regla": r["codigo_regla"],
                "nombre_regla": r["nombre_regla"],
                "severidad": r["severidad"],
                "texto_recomendacion": r["texto_recomendacion"],
                "disparos": int(r["disparos"]),
            }
            for r in cur.fetchall()
        ]

    tot_evals = int(r_psqi["total_evals"])
    malos_evals = int(r_psqi["malos_evals"])
    tasa_mala = round(malos_evals * 100.0 / tot_evals, 1) if tot_evals else None

    seg_psqi = int(r_psqi["seg_psqi"])
    fav_psqi = int(r_psqi["fav_psqi"])
    tasa_fav_psqi = round(fav_psqi * 100.0 / seg_psqi, 1) if seg_psqi else None

    seg_alps = int(r_alps["seg_alps"])
    fav_alps = int(r_alps["fav_alps"])
    tasa_fav_alps = round(fav_alps * 100.0 / seg_alps, 1) if seg_alps else None

    tot_alps = int(r_alps["total_alps"])
    pres_alps = int(r_alps["alps_preservados"])
    tasa_pres_alps = round(pres_alps * 100.0 / tot_alps, 1) if tot_alps else None

    tot_recs = int(r_rec["total_recs"])
    crit_recs = int(r_rec["total_criticas"])
    tasa_criticas = round(crit_recs * 100.0 / tot_recs, 1) if tot_recs else None

    # Componente C1-C7 mas alterado bajo los mismos filtros
    top_comp = None
    with conn.cursor() as cur2:
        w_comp, p_comp = _where_psqi({k: v for k, v in filters.items() if k != "categoria_psqi"})
        cur2.execute(
            f"""
            SELECT dc.codigo, dc.nombre_componente,
                   ROUND(AVG(hd.puntaje_componente_psqi)::numeric, 2) AS prom,
                   ROUND(AVG(hd.indicador_componente_alterado)*100.0, 1) AS pct_alt
            FROM glympho_dw.hecho_detalle_componente_psqi hd
            JOIN glympho_dw.dim_componente_psqi dc ON dc.componente_psqi_key = hd.componente_psqi_key
            JOIN glympho_dw.dim_tiempo dt ON dt.tiempo_key = hd.tiempo_key
            JOIN glympho_dw.dim_participante dp ON dp.participante_key = hd.participante_key
            {w_comp}
            GROUP BY dc.codigo, dc.nombre_componente
            ORDER BY pct_alt DESC, prom DESC
            LIMIT 1
            """,
            p_comp,
        )
        top_comp = cur2.fetchone()

    insights: List[Dict[str, str]] = []
    if len(by_facultad) >= 2:
        worst_f = max(by_facultad, key=lambda x: x["tasa_mala_calidad_pct"] or 0)
        best_f = min(by_facultad, key=lambda x: x["tasa_mala_calidad_pct"] or 100)
        insights.append({
            "titulo": "Comparativa entre Facultades UNT (KPI-01)",
            "detalle": (
                f"{worst_f['facultad']} concentra la mayor proporción de malos dormidores ({worst_f['tasa_mala_calidad_pct']}%, "
                f"ALPS prom. {worst_f['alps_promedio'] or '–'}), frente a {best_f['facultad']} ({best_f['tasa_mala_calidad_pct']}%, "
                f"ALPS prom. {best_f['alps_promedio'] or '–'})."
            ),
            "tipo": "warn",
        })
    if top_comp:
        insights.append({
            "titulo": f"Componente PSQI más deteriorado: {top_comp['codigo']} ({top_comp['nombre_componente']})",
            "detalle": (
                f"El {float(top_comp['pct_alt']):.1f}% de evaluaciones supera el umbral de alteración (>= 2/3) "
                f"con media de {float(top_comp['prom']):.2f}/3, explicando el mayor peso sobre el puntaje global."
            ),
            "tipo": "crit" if float(top_comp["pct_alt"]) >= 40 else "info",
        })
    if assoc["spearman_rho"] is not None:
        insights.append({
            "titulo": "Asociación Descriptiva PSQI vs. DTI-ALPS (KPI-03)",
            "detalle": (
                f"Correlación Spearman rho = {assoc['spearman_rho']} (p = {assoc['spearman_p']}) en n = {assoc['n']} pares: "
                f"los buenos dormidores (<=5) registran ALPS promedio {mean_good or '–'} vs. {mean_poor or '–'} en malos dormidores "
                f"(brecha de {brecha_kpi03 or '–'})."
            ),
            "tipo": "crit" if (brecha_kpi03 or 0) >= 0.15 else "info",
        })
    if seg_psqi > 0:
        insights.append({
            "titulo": "Seguimiento Longitudinal Individual (KPI-02)",
            "detalle": (
                f"El {tasa_fav_psqi}% ({fav_psqi}/{seg_psqi}) redujo su PSQI respecto a su medición previa, mientras que el "
                f"{tasa_fav_alps or 0}% ({fav_alps}/{seg_alps} seguimientos con >=2 MRI-DTI) incrementó su índice DTI-ALPS."
            ),
            "tipo": "ok" if (tasa_fav_psqi or 0) >= 70 else "info",
        })

    return {
        "n_participantes": max(int(r_psqi["n_part_psqi"]), int(r_alps["n_part_alps"])),
        "total_evaluaciones_psqi": tot_evals,
        "total_mediciones_alps": tot_alps,
        "insights": insights,
        "kpis": {
            "kpi_01": {
                "codigo": "KPI-01",
                "nombre": "Tasa de mala calidad del sueno (PSQI > 5)",
                "valor": tasa_mala,
                "unidad": "%",
                "estado": _semaforo_bajo_es_mejor(tasa_mala, 30.0, 50.0),
                "detalle": f"{malos_evals} de {tot_evals} evaluaciones · PSQI prom: {round(float(r_psqi['avg_psqi']), 2) if r_psqi['avg_psqi'] is not None else '–'} pts",
            },
            "kpi_02": {
                "codigo": "KPI-02",
                "nombre": "Evolucion individual favorable (PSQI / ALPS)",
                "valor_psqi": tasa_fav_psqi,
                "valor_alps": tasa_fav_alps,
                "estado": _semaforo_alto_es_mejor(tasa_fav_psqi, 70.0, 45.0),
                "detalle": f"PSQI: {fav_psqi}/{seg_psqi} · ALPS: {fav_alps}/{seg_alps} seguimientos",
            },
            "kpi_03": {
                "codigo": "KPI-03",
                "nombre": "Brecha de deterioro glinfatico (PSQI-ALPS)",
                "valor": brecha_kpi03,
                "spearman_rho": assoc["spearman_rho"],
                "spearman_p": assoc["spearman_p"],
                "estado": _semaforo_bajo_es_mejor(brecha_kpi03, 0.049, 0.149),
                "detalle": f"Buenos <=5: {mean_good or '–'} vs Malos >5: {mean_poor or '–'} (n={assoc['n']})",
            },
            "kpi_04": {
                "codigo": "KPI-04",
                "nombre": "Funcion glinfatica preservada (ALPS >= 1.30)",
                "valor": tasa_pres_alps,
                "unidad": "%",
                "estado": _semaforo_alto_es_mejor(tasa_pres_alps, 75.0, 50.0),
                "detalle": f"{pres_alps} de {tot_alps} mediciones · ALPS prom: {round(float(r_alps['avg_alps']), 3) if r_alps['avg_alps'] is not None else '–'}",
            },
            "kpi_05": {
                "codigo": "KPI-05",
                "nombre": "Tasa de alertas criticas de seguimiento",
                "valor": tasa_criticas,
                "unidad": "%",
                "estado": _semaforo_bajo_es_mejor(tasa_criticas, 15.0, 30.0),
                "detalle": f"{crit_recs} criticas / {tot_recs} reglas · {int(ia_audit['aprobadas'])} IA aprobadas",
            },
        },
        "by_facultad": by_facultad,
        "timeline": timeline,
        "rules_summary": rules_summary,
        "ia_audit_counts": {
            "aprobadas": int(ia_audit["aprobadas"]),
            "rechazadas": int(ia_audit["rechazadas"]),
        },
    }


@router.get("/executive")
def executive_dashboard(
    date_from: Optional[date] = Query(default=None),
    date_to: Optional[date] = Query(default=None),
    facultad: Optional[str] = Query(default=None),
    carrera: Optional[str] = Query(default=None),
    ciclo: Optional[int] = Query(default=None),
    sexo: Optional[str] = Query(default=None),
    categoria_psqi: Optional[str] = Query(default=None),
    pipeline: Optional[str] = Query(default=None),
    dia_semana: Optional[str] = Query(default=None),
    user=Depends(get_current_user),
):
    filters = _extract_filters(date_from, date_to, facultad, carrera, ciclo, sexo, categoria_psqi, pipeline, dia_semana)
    with get_db_conn() as conn:
        return compute_executive_payload(conn, filters)


@router.get("/psqi")
def subjective_psqi_dashboard(
    date_from: Optional[date] = Query(default=None),
    date_to: Optional[date] = Query(default=None),
    facultad: Optional[str] = Query(default=None),
    carrera: Optional[str] = Query(default=None),
    ciclo: Optional[int] = Query(default=None),
    sexo: Optional[str] = Query(default=None),
    categoria_psqi: Optional[str] = Query(default=None),
    dia_semana: Optional[str] = Query(default=None),
    user=Depends(get_current_user),
):
    filters = _extract_filters(date_from, date_to, facultad, carrera, ciclo, sexo, categoria_psqi, None, dia_semana)
    w_psqi, p_psqi = _where_psqi(filters)

    with get_db_conn() as conn:
        with conn.cursor() as cur:
            # 1. Distribucion 4 categorias graduales + dicotomica
            cur.execute(
                f"""
                SELECT dcat.categoria_psqi, dcat.clasificacion_dicotomica, dcat.orden,
                       COUNT(*) AS cantidad
                FROM glympho_dw.hecho_evaluacion_psqi h
                JOIN glympho_dw.dim_tiempo dt ON dt.tiempo_key = h.tiempo_key
                JOIN glympho_dw.dim_participante dp ON dp.participante_key = h.participante_key
                JOIN glympho_dw.dim_categoria_psqi dcat ON dcat.categoria_psqi_key = h.categoria_psqi_key
                {w_psqi}
                GROUP BY dcat.categoria_psqi, dcat.clasificacion_dicotomica, dcat.orden
                ORDER BY dcat.orden
                """,
                p_psqi,
            )
            cats_raw = cur.fetchall()
            tot_c = sum(int(r["cantidad"]) for r in cats_raw)
            distribution_4cat = [
                {
                    "categoria": r["categoria_psqi"],
                    "dicotomica": r["clasificacion_dicotomica"],
                    "cantidad": int(r["cantidad"]),
                    "porcentaje": round(int(r["cantidad"]) * 100.0 / tot_c, 1) if tot_c else 0.0,
                }
                for r in cats_raw
            ]

            # 2. Desglose obligatorio por componente C1-C7 (Hecho 2)
            # Reutilizamos filtros aplicables a hecho_detalle_componente_psqi (sin categoria_psqi)
            w_comp, p_comp = _where_psqi({k: v for k, v in filters.items() if k != "categoria_psqi"})
            cur.execute(
                f"""
                SELECT
                    dc.codigo,
                    dc.nombre_componente,
                    dc.dominio_sueno,
                    COUNT(*) AS n,
                    ROUND(AVG(hd.puntaje_componente_psqi)::numeric, 2) AS promedio,
                    SUM(hd.indicador_componente_alterado) AS alterados,
                    ROUND(AVG(hd.indicador_componente_alterado) * 100.0, 1) AS pct_alterados
                FROM glympho_dw.hecho_detalle_componente_psqi hd
                JOIN glympho_dw.dim_componente_psqi dc ON dc.componente_psqi_key = hd.componente_psqi_key
                JOIN glympho_dw.dim_tiempo dt ON dt.tiempo_key = hd.tiempo_key
                JOIN glympho_dw.dim_participante dp ON dp.participante_key = hd.participante_key
                {w_comp}
                GROUP BY dc.codigo, dc.nombre_componente, dc.dominio_sueno
                ORDER BY dc.codigo
                """,
                p_comp,
            )
            components_breakdown = [
                {
                    "codigo": r["codigo"],
                    "nombre": r["nombre_componente"],
                    "dominio": r["dominio_sueno"],
                    "n": int(r["n"]),
                    "promedio": float(r["promedio"]),
                    "alterados": int(r["alterados"]),
                    "pct_alterados": float(r["pct_alterados"]),
                }
                for r in cur.fetchall()
            ]

            # 3. Boxplot de PSQI global por Facultad
            cur.execute(
                f"""
                SELECT dp.facultad, h.puntaje_global_psqi
                FROM glympho_dw.hecho_evaluacion_psqi h
                JOIN glympho_dw.dim_tiempo dt ON dt.tiempo_key = h.tiempo_key
                JOIN glympho_dw.dim_participante dp ON dp.participante_key = h.participante_key
                JOIN glympho_dw.dim_categoria_psqi dcat ON dcat.categoria_psqi_key = h.categoria_psqi_key
                {w_psqi}
                ORDER BY dp.facultad
                """,
                p_psqi,
            )
            by_fac: Dict[str, List[float]] = {}
            for r in cur.fetchall():
                by_fac.setdefault(r["facultad"], []).append(float(r["puntaje_global_psqi"]))
            fac_names = list(by_fac.keys())
            boxplots = [boxplot_stats(by_fac[f]) for f in fac_names]

            # 4. Top 10 estudiantes con mayor riesgo PSQI + componentes alterados (>=2)
            cur.execute(
                f"""
                WITH ult_ev AS (
                    SELECT DISTINCT ON (h.participante_key)
                        h.evaluacion_id_oltp,
                        h.participante_key,
                        dp.codigo_anonimo,
                        dp.facultad,
                        dp.carrera,
                        h.puntaje_global_psqi,
                        h.delta_psqi_individual,
                        dcat.categoria_psqi
                    FROM glympho_dw.hecho_evaluacion_psqi h
                    JOIN glympho_dw.dim_tiempo dt ON dt.tiempo_key = h.tiempo_key
                    JOIN glympho_dw.dim_participante dp ON dp.participante_key = h.participante_key
                    JOIN glympho_dw.dim_categoria_psqi dcat ON dcat.categoria_psqi_key = h.categoria_psqi_key
                    {w_psqi}
                    ORDER BY h.participante_key, dt.fecha DESC
                ),
                ult_alps AS (
                    SELECT DISTINCT ON (a.participante_key)
                        a.participante_key, a.indice_dti_alps
                    FROM glympho_dw.hecho_limpieza_cerebral_alps a
                    JOIN glympho_dw.dim_tiempo dt ON dt.tiempo_key = a.tiempo_key
                    ORDER BY a.participante_key, dt.fecha DESC
                ),
                crit_comps AS (
                    SELECT hd.evaluacion_id_oltp,
                           STRING_AGG(dc.codigo || ':' || hd.puntaje_componente_psqi, ', ' ORDER BY dc.codigo) AS comp_str
                    FROM glympho_dw.hecho_detalle_componente_psqi hd
                    JOIN glympho_dw.dim_componente_psqi dc ON dc.componente_psqi_key = hd.componente_psqi_key
                    WHERE hd.indicador_componente_alterado = 1
                    GROUP BY hd.evaluacion_id_oltp
                )
                SELECT ue.codigo_anonimo, ue.facultad, ue.carrera, ue.puntaje_global_psqi,
                       ue.delta_psqi_individual, ue.categoria_psqi, ua.indice_dti_alps,
                       COALESCE(cc.comp_str, 'Ninguno >= 2') AS componentes_alterados
                FROM ult_ev ue
                LEFT JOIN ult_alps ua ON ua.participante_key = ue.participante_key
                LEFT JOIN crit_comps cc ON cc.evaluacion_id_oltp = ue.evaluacion_id_oltp
                ORDER BY ue.puntaje_global_psqi DESC, ua.indice_dti_alps ASC NULLS LAST
                LIMIT 10
                """,
                p_psqi,
            )
            top_risk = [
                {
                    "codigo": r["codigo_anonimo"],
                    "facultad": r["facultad"],
                    "carrera": r["carrera"],
                    "psqi_global": int(r["puntaje_global_psqi"]),
                    "delta_psqi": int(r["delta_psqi_individual"]) if r["delta_psqi_individual"] is not None else None,
                    "categoria_psqi": r["categoria_psqi"],
                    "indice_alps": float(r["indice_dti_alps"]) if r["indice_dti_alps"] is not None else None,
                    "componentes_alterados": r["componentes_alterados"],
                }
                for r in cur.fetchall()
            ]

    return {
        "distribution_4cat": distribution_4cat,
        "components_breakdown": components_breakdown,
        "faculty_boxplot": {"facultades": fac_names, "boxplots": boxplots},
        "top_risk": top_risk,
    }


@router.get("/alps")
def glymphatic_alps_dashboard(
    date_from: Optional[date] = Query(default=None),
    date_to: Optional[date] = Query(default=None),
    facultad: Optional[str] = Query(default=None),
    carrera: Optional[str] = Query(default=None),
    ciclo: Optional[int] = Query(default=None),
    sexo: Optional[str] = Query(default=None),
    categoria_psqi: Optional[str] = Query(default=None),
    pipeline: Optional[str] = Query(default=None),
    dia_semana: Optional[str] = Query(default=None),
    user=Depends(get_current_user),
):
    filters = _extract_filters(date_from, date_to, facultad, carrera, ciclo, sexo, categoria_psqi, pipeline, dia_semana)
    w_psqi, p_psqi = _where_psqi(filters)
    w_alps, p_alps = _where_alps(filters)

    with get_db_conn() as conn:
        with conn.cursor() as cur:
            # Cruce drill-across 1 a 1 de ultima medicion vigente (PSQI vs DTI-ALPS)
            cur.execute(
                f"""
                WITH ult_p AS (
                    SELECT DISTINCT ON (h.participante_key)
                        h.participante_key,
                        dp.codigo_anonimo,
                        dp.facultad,
                        dp.carrera,
                        h.puntaje_global_psqi,
                        h.indicador_mal_dormidor,
                        dcat.categoria_psqi
                    FROM glympho_dw.hecho_evaluacion_psqi h
                    JOIN glympho_dw.dim_tiempo dt ON dt.tiempo_key = h.tiempo_key
                    JOIN glympho_dw.dim_participante dp ON dp.participante_key = h.participante_key
                    JOIN glympho_dw.dim_categoria_psqi dcat ON dcat.categoria_psqi_key = h.categoria_psqi_key
                    {w_psqi}
                    ORDER BY h.participante_key, dt.fecha DESC
                ),
                ult_a AS (
                    SELECT DISTINCT ON (a.participante_key)
                        a.participante_key,
                        a.indice_dti_alps,
                        a.indicador_alps_preservado,
                        a.difusividad_perivascular_x,
                        a.difusividad_referencia_yz,
                        droi.pipeline
                    FROM glympho_dw.hecho_limpieza_cerebral_alps a
                    JOIN glympho_dw.dim_tiempo dt ON dt.tiempo_key = a.tiempo_key
                    JOIN glympho_dw.dim_participante dp ON dp.participante_key = a.participante_key
                    JOIN glympho_dw.dim_neuroimagen_roi droi ON droi.neuroimagen_roi_key = a.neuroimagen_roi_key
                    {w_alps}
                    ORDER BY a.participante_key, dt.fecha DESC
                )
                SELECT up.*, ua.indice_dti_alps, ua.indicador_alps_preservado,
                       ua.difusividad_perivascular_x, ua.difusividad_referencia_yz, ua.pipeline
                FROM ult_p up
                JOIN ult_a ua ON ua.participante_key = up.participante_key
                ORDER BY up.codigo_anonimo
                """,
                p_psqi + p_alps,
            )
            paired = cur.fetchall()

            scatter_points = [
                {
                    "codigo": r["codigo_anonimo"],
                    "facultad": r["facultad"],
                    "carrera": r["carrera"],
                    "psqi_global": int(r["puntaje_global_psqi"]),
                    "indice_alps": float(r["indice_dti_alps"]),
                    "es_mal_dormidor": bool(r["indicador_mal_dormidor"]),
                    "categoria_psqi": r["categoria_psqi"],
                    "pipeline": r["pipeline"],
                }
                for r in paired
            ]

            assoc = compute_psqi_alps_association(
                [p["psqi_global"] for p in scatter_points],
                [p["indice_alps"] for p in scatter_points],
            )
            good_vals = [p["indice_alps"] for p in scatter_points if not p["es_mal_dormidor"]]
            poor_vals = [p["indice_alps"] for p in scatter_points if p["es_mal_dormidor"]]
            m_good = round(sum(good_vals) / len(good_vals), 4) if good_vals else None
            m_poor = round(sum(poor_vals) / len(poor_vals), 4) if poor_vals else None
            brecha = round(m_good - m_poor, 4) if (m_good is not None and m_poor is not None) else None

            # Por categoria PSQI
            by_cat_map: Dict[str, List[float]] = {}
            for p in scatter_points:
                by_cat_map.setdefault(p["categoria_psqi"], []).append(p["indice_alps"])
            cat_order = [
                "Buena calidad (0-5)",
                "Mala calidad leve/moderada (6-10)",
                "Bastante mala (11-15)",
                "Mala calidad severa (16-21)",
            ]
            by_category = []
            for cat in cat_order:
                vals = by_cat_map.get(cat, [])
                if vals:
                    by_category.append(
                        {
                            "categoria": cat,
                            "n": len(vals),
                            "alps_promedio": round(sum(vals) / len(vals), 4),
                            "boxplot": boxplot_stats(vals),
                        }
                    )

            # Por pipeline DTI
            cur.execute(
                f"""
                SELECT droi.pipeline, droi.roi_descripcion, droi.param_adquisicion,
                       COUNT(*) AS mediciones,
                       ROUND(AVG(a.indice_dti_alps)::numeric, 4) AS alps_prom,
                       ROUND(SUM(a.indicador_alps_preservado)*100.0/NULLIF(COUNT(*),0), 1) AS pct_preservado
                FROM glympho_dw.hecho_limpieza_cerebral_alps a
                JOIN glympho_dw.dim_tiempo dt ON dt.tiempo_key = a.tiempo_key
                JOIN glympho_dw.dim_participante dp ON dp.participante_key = a.participante_key
                JOIN glympho_dw.dim_neuroimagen_roi droi ON droi.neuroimagen_roi_key = a.neuroimagen_roi_key
                {w_alps}
                GROUP BY droi.pipeline, droi.roi_descripcion, droi.param_adquisicion
                ORDER BY mediciones DESC
                """,
                p_alps,
            )
            by_pipeline = [
                {
                    "pipeline": r["pipeline"],
                    "roi_descripcion": r["roi_descripcion"],
                    "param_adquisicion": r["param_adquisicion"],
                    "mediciones": int(r["mediciones"]),
                    "alps_promedio": float(r["alps_prom"]),
                    "pct_preservado": float(r["pct_preservado"]),
                }
                for r in cur.fetchall()
            ]

    return {
        "limitacion_conceptual": (
            "El Indice DTI-ALPS es un marcador subrogado no invasivo sensible, pero no especifico, "
            "que aproxima la difusividad del agua a lo largo de los espacios perivasculares y no mide directamente "
            "el aclaramiento molecular. Los registros mostrados son mediciones de cohorte academica para analisis BI."
        ),
        "scatter_points": scatter_points,
        "stats": {
            **assoc,
            "mean_alps_good": m_good,
            "mean_alps_poor": m_poor,
            "brecha_kpi03": brecha,
            "umbral_preservado": 1.30,
        },
        "by_category": by_category,
        "by_pipeline": by_pipeline,
    }


@router.post("/verify-alps")
def verify_alps_formula(body: VerifyAlpsRequest, user=Depends(get_current_user)):
    """Verificador matematico determinista de la formula DTI-ALPS (sin ML ni prediccion)."""
    try:
        res = compute_dti_alps(
            body.dxx_proy,
            body.dxx_asoc,
            body.dyy_proy,
            body.dzz_asoc,
            indice_reportado=body.indice_reportado,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {
        **res,
        "formula": "Indice ALPS = media(Dxx_proy, Dxx_asoc) / media(Dyy_proy, Dzz_asoc)",
        "umbral_preservado": 1.30,
    }


@router.get("/participants")
def list_participants(
    facultad: Optional[str] = Query(default=None),
    carrera: Optional[str] = Query(default=None),
    search: Optional[str] = Query(default=None),
    user=Depends(get_current_user),
):
    clauses: List[str] = []
    params: List[Any] = []
    if user["rol"] == "participante":
        clauses.append("dp.codigo_anonimo = %s")
        params.append(user.get("participante_codigo"))
    if facultad:
        clauses.append("dp.facultad = %s")
        params.append(facultad)
    if carrera:
        clauses.append("dp.carrera = %s")
        params.append(carrera)
    if search:
        clauses.append("dp.codigo_anonimo ILIKE %s")
        params.append(f"%{search.strip()}%")
    where_sql = ("WHERE " + " AND ".join(clauses)) if clauses else ""

    with get_db_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                f"""
                WITH ult_p AS (
                    SELECT DISTINCT ON (h.participante_key)
                        h.participante_key, h.puntaje_global_psqi, h.delta_psqi_individual, dcat.categoria_psqi
                    FROM glympho_dw.hecho_evaluacion_psqi h
                    JOIN glympho_dw.dim_tiempo dt ON dt.tiempo_key = h.tiempo_key
                    JOIN glympho_dw.dim_categoria_psqi dcat ON dcat.categoria_psqi_key = h.categoria_psqi_key
                    ORDER BY h.participante_key, dt.fecha DESC
                ),
                ult_a AS (
                    SELECT DISTINCT ON (a.participante_key)
                        a.participante_key, a.indice_dti_alps, a.delta_alps_individual, a.indicador_alps_preservado
                    FROM glympho_dw.hecho_limpieza_cerebral_alps a
                    JOIN glympho_dw.dim_tiempo dt ON dt.tiempo_key = a.tiempo_key
                    ORDER BY a.participante_key, dt.fecha DESC
                ),
                crit AS (
                    SELECT participante_key, SUM(cantidad_alertas_criticas) AS alertas_criticas
                    FROM glympho_dw.hecho_recomendacion_ia
                    GROUP BY participante_key
                )
                SELECT dp.codigo_anonimo, dp.facultad, dp.carrera, dp.ciclo_academico, dp.edad, dp.sexo,
                       up.puntaje_global_psqi, up.delta_psqi_individual, up.categoria_psqi,
                       ua.indice_dti_alps, ua.delta_alps_individual, ua.indicador_alps_preservado,
                       COALESCE(c.alertas_criticas, 0) AS alertas_criticas
                FROM glympho_dw.dim_participante dp
                LEFT JOIN ult_p up ON up.participante_key = dp.participante_key
                LEFT JOIN ult_a ua ON ua.participante_key = dp.participante_key
                LEFT JOIN crit c ON c.participante_key = dp.participante_key
                {where_sql}
                ORDER BY dp.codigo_anonimo
                """,
                params,
            )
            return [
                {
                    "codigo": r["codigo_anonimo"],
                    "facultad": r["facultad"],
                    "carrera": r["carrera"],
                    "ciclo": int(r["ciclo_academico"]),
                    "edad": int(r["edad"]),
                    "sexo": r["sexo"],
                    "psqi_global": int(r["puntaje_global_psqi"]) if r["puntaje_global_psqi"] is not None else None,
                    "delta_psqi": int(r["delta_psqi_individual"]) if r["delta_psqi_individual"] is not None else None,
                    "categoria_psqi": r["categoria_psqi"],
                    "indice_alps": float(r["indice_dti_alps"]) if r["indice_dti_alps"] is not None else None,
                    "delta_alps": float(r["delta_alps_individual"]) if r["delta_alps_individual"] is not None else None,
                    "alps_preservado": bool(r["indicador_alps_preservado"]) if r["indicador_alps_preservado"] is not None else None,
                    "alertas_criticas": int(r["alertas_criticas"]),
                }
                for r in cur.fetchall()
            ]


def compute_participant_detail(conn, codigo: str) -> Dict[str, Any]:
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT participante_id_oltp, participante_key, codigo_anonimo, sexo, anio_nac, edad,
                   rango_edad, ciclo_academico, carrera, facultad
            FROM glympho_dw.dim_participante
            WHERE codigo_anonimo = %s
            """,
            (codigo,),
        )
        part = cur.fetchone()
        if not part:
            raise HTTPException(status_code=404, detail="Participante no encontrado.")

        pkey = part["participante_key"]
        pid = part["participante_id_oltp"]

        # Serie temporal PSQI + componentes
        cur.execute(
            """
            SELECT h.evaluacion_id_oltp, dt.fecha, h.puntaje_global_psqi, h.indicador_mal_dormidor,
                   h.delta_psqi_individual, h.indicador_evolucion_favorable_psqi, dcat.categoria_psqi
            FROM glympho_dw.hecho_evaluacion_psqi h
            JOIN glympho_dw.dim_tiempo dt ON dt.tiempo_key = h.tiempo_key
            JOIN glympho_dw.dim_categoria_psqi dcat ON dcat.categoria_psqi_key = h.categoria_psqi_key
            WHERE h.participante_key = %s
            ORDER BY dt.fecha ASC
            """,
            (pkey,),
        )
        psqi_rows = cur.fetchall()

        cur.execute(
            """
            SELECT hd.evaluacion_id_oltp, dc.codigo, dc.nombre_componente, hd.puntaje_componente_psqi
            FROM glympho_dw.hecho_detalle_componente_psqi hd
            JOIN glympho_dw.dim_componente_psqi dc ON dc.componente_psqi_key = hd.componente_psqi_key
            WHERE hd.participante_key = %s
            ORDER BY hd.evaluacion_id_oltp, dc.codigo
            """,
            (pkey,),
        )
        comp_by_ev: Dict[int, Dict[str, int]] = {}
        comp_names: Dict[str, str] = {}
        for r in cur.fetchall():
            comp_by_ev.setdefault(r["evaluacion_id_oltp"], {})[r["codigo"]] = int(r["puntaje_componente_psqi"])
            comp_names[r["codigo"]] = r["nombre_componente"]

        psqi_history = [
            {
                "fecha": r["fecha"].isoformat(),
                "psqi_global": int(r["puntaje_global_psqi"]),
                "es_mal_dormidor": bool(r["indicador_mal_dormidor"]),
                "categoria_psqi": r["categoria_psqi"],
                "delta_psqi": int(r["delta_psqi_individual"]) if r["delta_psqi_individual"] is not None else None,
                "evolucion_favorable": (
                    bool(r["indicador_evolucion_favorable_psqi"])
                    if r["indicador_evolucion_favorable_psqi"] is not None
                    else None
                ),
                "componentes": comp_by_ev.get(r["evaluacion_id_oltp"], {}),
            }
            for r in psqi_rows
        ]

        # Serie temporal DTI-ALPS con difusividades crudas de OLTP
        cur.execute(
            """
            SELECT dt.fecha, a.difusividad_perivascular_x, a.difusividad_referencia_yz,
                   a.indice_dti_alps, a.indicador_alps_preservado, a.delta_alps_individual,
                   a.indicador_evolucion_favorable_alps, droi.pipeline, droi.roi_descripcion,
                   o.dxx_proy, o.dxx_asoc, o.dyy_proy, o.dzz_asoc
            FROM glympho_dw.hecho_limpieza_cerebral_alps a
            JOIN glympho_dw.dim_tiempo dt ON dt.tiempo_key = a.tiempo_key
            JOIN glympho_dw.dim_neuroimagen_roi droi ON droi.neuroimagen_roi_key = a.neuroimagen_roi_key
            LEFT JOIN glympho_oltp.medicion_dti_alps o ON o.alps_id = a.alps_id_oltp
            WHERE a.participante_key = %s
            ORDER BY dt.fecha ASC
            """,
            (pkey,),
        )
        alps_history = [
            {
                "fecha": r["fecha"].isoformat(),
                "dxx_proy": float(r["dxx_proy"]) if r["dxx_proy"] is not None else None,
                "dxx_asoc": float(r["dxx_asoc"]) if r["dxx_asoc"] is not None else None,
                "dyy_proy": float(r["dyy_proy"]) if r["dyy_proy"] is not None else None,
                "dzz_asoc": float(r["dzz_asoc"]) if r["dzz_asoc"] is not None else None,
                "dif_x": float(r["difusividad_perivascular_x"]),
                "dif_yz": float(r["difusividad_referencia_yz"]),
                "indice_alps": float(r["indice_dti_alps"]),
                "preservado": bool(r["indicador_alps_preservado"]),
                "delta_alps": float(r["delta_alps_individual"]) if r["delta_alps_individual"] is not None else None,
                "evolucion_favorable": (
                    bool(r["indicador_evolucion_favorable_alps"])
                    if r["indicador_evolucion_favorable_alps"] is not None
                    else None
                ),
                "pipeline": r["pipeline"],
                "roi_descripcion": r["roi_descripcion"],
            }
            for r in cur.fetchall()
        ]

        # Comparativa C1-C7 primera vs ultima medicion
        first_comps = psqi_history[0]["componentes"] if psqi_history else {}
        last_comps = psqi_history[-1]["componentes"] if psqi_history else {}
        c1_c7_comparison = [
            {
                "codigo": code,
                "nombre": comp_names.get(code, code),
                "inicial": first_comps.get(code),
                "actual": last_comps.get(code),
            }
            for code in ("C1", "C2", "C3", "C4", "C5", "C6", "C7")
        ]

        # Evaluar motor de reglas en vivo con estado vigente
        cur.execute("SELECT * FROM glympho_oltp.regla_decision WHERE activo = TRUE ORDER BY regla_id")
        rules = cur.fetchall()
        cur.execute("SELECT PERCENTILE_CONT(0.25) WITHIN GROUP (ORDER BY indice_dti_alps) AS p25 FROM glympho_dw.hecho_limpieza_cerebral_alps")
        p25_row = cur.fetchone()
        alps_p25 = float(p25_row["p25"]) if p25_row and p25_row["p25"] is not None else 1.30

        last_psqi_val = psqi_history[-1]["psqi_global"] if psqi_history else None
        last_psqi_cat = psqi_history[-1]["categoria_psqi"] if psqi_history else None
        last_delta_psqi = psqi_history[-1]["delta_psqi"] if psqi_history else None
        if last_delta_psqi is None and len(psqi_history) >= 2:
            last_delta_psqi = psqi_history[-1]["psqi_global"] - psqi_history[-2]["psqi_global"]

        last_alps_val = alps_history[-1]["indice_alps"] if alps_history else None
        last_delta_alps = alps_history[-1]["delta_alps"] if alps_history else None
        if last_delta_alps is None and len(alps_history) >= 2:
            last_delta_alps = round(alps_history[-1]["indice_alps"] - alps_history[-2]["indice_alps"], 4)

        metrics_for_rules = {
            "PSQI": last_psqi_val,
            "ALPS": last_alps_val,
            "DELTA_PSQI": last_delta_psqi,
            "DELTA_ALPS": last_delta_alps,
            "ALPS_P25": alps_p25,
            **last_comps,
        }
        alerts = evaluate_rules(metrics_for_rules, rules)

        # Hallazgos individuales estructurados (incluso cuando no hay alertas de riesgo)
        individual_insights: List[Dict[str, str]] = []
        if last_psqi_val is not None:
            psqi_ini = psqi_history[0]["psqi_global"]
            individual_insights.append({
                "titulo": f"Categoría PSQI Vigente: {last_psqi_cat}",
                "detalle": (
                    f"Inició en {psqi_ini}/21 pts y cerró en {last_psqi_val}/21 pts "
                    + (
                        f"(Δ último corte = {last_delta_psqi:+d} pts: evolución favorable)."
                        if (last_delta_psqi or 0) < 0
                        else f"(Δ último corte = {last_delta_psqi:+d} pts: deterioro respecto al corte previo)."
                        if (last_delta_psqi or 0) > 0
                        else "(sin variación en el último corte)."
                    )
                ),
                "tipo": "ok" if last_psqi_val <= 5 else ("crit" if last_psqi_val >= 11 else "warn"),
            })
        if c1_c7_comparison:
            diffs = [
                (c, (c["actual"] or 0) - (c["inicial"] or 0))
                for c in c1_c7_comparison
                if c["inicial"] is not None and c["actual"] is not None
            ]
            improved = [f"{c['codigo']} ({c['inicial']}->{c['actual']})" for c, d in diffs if d < 0]
            worsened = [f"{c['codigo']} ({c['inicial']}->{c['actual']})" for c, d in diffs if d > 0]
            elevated = [f"{c['codigo']}={c['actual']}/3" for c in c1_c7_comparison if (c["actual"] or 0) >= 2]
            individual_insights.append({
                "titulo": "Cambio por Componentes PSQI (C1–C7)",
                "detalle": (
                    (f"Mejoraron: {', '.join(improved)}. " if improved else "")
                    + (f"Empeoraron: {', '.join(worsened)}. " if worsened else "")
                    + (f"Críticos actuales (>=2): {', '.join(elevated)}." if elevated else "Sin componentes críticos (>=2) en el último corte.")
                ).strip(),
                "tipo": "warn" if worsened or elevated else "ok",
            })
        if last_alps_val is not None:
            individual_insights.append({
                "titulo": f"Función Glinfática DTI-ALPS: {'Preservada' if last_alps_val >= 1.30 else 'Por debajo de meta'}",
                "detalle": (
                    f"Último índice {last_alps_val:.4f} vs. umbral preservado 1.3000 y P25 de cohorte ({alps_p25:.4f}). "
                    + (
                        f"Cambio entre resonancias: ΔALPS = {last_delta_alps:+.4f}."
                        if last_delta_alps is not None
                        else "Participante con medición única MRI-DTI (sin ΔALPS por diseño NULL-safe de KPI-02)."
                    )
                ),
                "tipo": "ok" if last_alps_val >= 1.30 else "crit",
            })

        # Historial de recomendaciones e interpretaciones Gemini persistidas
        cur.execute(
            """
            SELECT i.interpretacion_id, i.modelo_llm, i.nivel_resumen, i.estado_validacion,
                   i.resumen_texto, i.payload_resumen_json, i.fecha_generacion
            FROM glympho_oltp.interpretacion_gemini i
            WHERE i.participante_id = %s
            ORDER BY i.fecha_generacion DESC
            LIMIT 10
            """,
            (pid,),
        )
        ai_history = []
        for r in cur.fetchall():
            pj = r["payload_resumen_json"] or {}
            ai_history.append({
                "interpretacion_id": r["interpretacion_id"],
                "modelo_llm": r["modelo_llm"],
                "nivel_resumen": r["nivel_resumen"],
                "estado_validacion": r["estado_validacion"],
                "resumen_texto": r["resumen_texto"],
                "structured": pj.get("structured"),
                "fecha_generacion": r["fecha_generacion"].isoformat(),
            })

    return {
        "participante": {
            "participante_id": pid,
            "codigo": part["codigo_anonimo"],
            "sexo": part["sexo"],
            "edad": int(part["edad"]),
            "rango_edad": part["rango_edad"],
            "ciclo": int(part["ciclo_academico"]),
            "carrera": part["carrera"],
            "facultad": part["facultad"],
            "categoria_psqi": last_psqi_cat,
        },
        "kpis": {
            "PSQI": last_psqi_val,
            "DELTA_PSQI": last_delta_psqi,
            "ALPS": last_alps_val,
            "DELTA_ALPS": last_delta_alps,
            "ALPS_P25": round(alps_p25, 4),
        },
        "componentes_actuales": last_comps,
        "c1_c7_comparison": c1_c7_comparison,
        "psqi_history": psqi_history,
        "alps_history": alps_history,
        "individual_insights": individual_insights,
        "alerts": alerts,
        "ai_history": ai_history,
    }


@router.get("/participants/{codigo}")
def participant_detail(codigo: str, user=Depends(get_current_user)):
    if user["rol"] == "participante" and user.get("participante_codigo") != codigo:
        raise HTTPException(status_code=403, detail="Solo puede consultar su propio perfil.")
    with get_db_conn() as conn:
        return compute_participant_detail(conn, codigo)

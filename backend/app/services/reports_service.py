"""Constructor de los 3 reportes clinicos oficiales v2 desde el Data Mart (glympho_dw)."""

from __future__ import annotations

from typing import Any, Dict, List, Tuple

import psycopg


def _where_part(filters: Dict[str, Any]) -> Tuple[str, List[Any]]:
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


def generate_report_data(conn: psycopg.Connection, report_type: str, filters: Dict[str, Any]) -> Dict[str, Any]:
    w_part, p_part = _where_part(filters)

    with conn.cursor() as cur:
        if report_type == "facultades":
            cur.execute(
                f"""
                WITH ult_psqi AS (
                    SELECT DISTINCT ON (h.participante_key)
                        h.participante_key, h.puntaje_global_psqi, h.indicador_mal_dormidor
                    FROM glympho_dw.hecho_evaluacion_psqi h
                    JOIN glympho_dw.dim_tiempo dt ON dt.tiempo_key = h.tiempo_key
                    ORDER BY h.participante_key, dt.fecha DESC
                ),
                ult_alps AS (
                    SELECT DISTINCT ON (a.participante_key)
                        a.participante_key, a.indice_dti_alps, a.indicador_alps_preservado
                    FROM glympho_dw.hecho_limpieza_cerebral_alps a
                    JOIN glympho_dw.dim_tiempo dt ON dt.tiempo_key = a.tiempo_key
                    ORDER BY a.participante_key, dt.fecha DESC
                )
                SELECT
                    dp.facultad,
                    dp.carrera,
                    COUNT(*) AS participantes,
                    SUM(CASE WHEN up.indicador_mal_dormidor = 0 THEN 1 ELSE 0 END) AS buenos,
                    SUM(CASE WHEN up.indicador_mal_dormidor = 1 THEN 1 ELSE 0 END) AS malos,
                    AVG(up.puntaje_global_psqi) AS psqi_prom,
                    AVG(ua.indice_dti_alps) AS alps_prom,
                    SUM(COALESCE(ua.indicador_alps_preservado, 0)) AS alps_pres
                FROM glympho_dw.dim_participante dp
                LEFT JOIN ult_psqi up ON up.participante_key = dp.participante_key
                LEFT JOIN ult_alps ua ON ua.participante_key = dp.participante_key
                {w_part}
                GROUP BY dp.facultad, dp.carrera
                ORDER BY dp.facultad, participantes DESC, dp.carrera
                """,
                p_part,
            )
            raw = cur.fetchall()
            rows: List[Dict[str, Any]] = []
            by_fac: Dict[str, List[Dict[str, Any]]] = {}
            for r in raw:
                by_fac.setdefault(r["facultad"], []).append(r)

            tot_b = tot_m = tot_n = tot_pres = 0
            acc_psqi = acc_alps = 0.0
            for fac, items in by_fac.items():
                rows.append({"type": "group", "label": fac, "values": [], "bad": []})
                fb = fm = fn = fpres = 0
                fpsqi = falps = 0.0
                for it in items:
                    n = int(it["participantes"])
                    b = int(it["buenos"] or 0)
                    m = int(it["malos"] or 0)
                    p_avg = round(float(it["psqi_prom"] or 0), 2)
                    a_avg = round(float(it["alps_prom"] or 0), 3)
                    pres = int(it["alps_pres"] or 0)
                    pct_mala = round(m / n * 100.0, 1) if n else 0.0
                    pct_pres = round(pres / n * 100.0, 1) if n else 0.0
                    rows.append({
                        "type": "item",
                        "label": it["carrera"],
                        "values": [n, b, m, pct_mala, p_avg, a_avg, pct_pres],
                        "bad": [False, False, False, pct_mala > 50.0, p_avg > 5.0, a_avg < 1.30, pct_pres < 50.0],
                    })
                    fb += b; fm += m; fn += n; fpres += pres
                    fpsqi += float(it["psqi_prom"] or 0) * n
                    falps += float(it["alps_prom"] or 0) * n

                fpct_m = round(fm / fn * 100.0, 1) if fn else 0.0
                fp_avg = round(fpsqi / fn, 2) if fn else 0.0
                fa_avg = round(falps / fn, 3) if fn else 0.0
                fpct_p = round(fpres / fn * 100.0, 1) if fn else 0.0
                rows.append({
                    "type": "subtotal",
                    "label": f"Total {fac}",
                    "values": [fn, fb, fm, fpct_m, fp_avg, fa_avg, fpct_p],
                    "bad": [False, False, False, fpct_m > 50.0, fp_avg > 5.0, fa_avg < 1.30, fpct_p < 50.0],
                })
                tot_b += fb; tot_m += fm; tot_n += fn; tot_pres += fpres
                acc_psqi += fpsqi; acc_alps += falps

            tpct_m = round(tot_m / tot_n * 100.0, 1) if tot_n else 0.0
            tp_avg = round(acc_psqi / tot_n, 2) if tot_n else 0.0
            ta_avg = round(acc_alps / tot_n, 3) if tot_n else 0.0
            tpct_p = round(tot_pres / tot_n * 100.0, 1) if tot_n else 0.0
            rows.append({
                "type": "total",
                "label": "Totales de cohorte",
                "values": [tot_n, tot_b, tot_m, tpct_m, tp_avg, ta_avg, tpct_p],
                "bad": [False, False, False, tpct_m > 50.0, tp_avg > 5.0, ta_avg < 1.30, tpct_p < 50.0],
            })

            return {
                "id": "facultades",
                "title": "REPORTE 1 · COMPARATIVA POR FACULTAD Y ESCUELA (KPI-01 y KPI-04)",
                "subtitle": "Último PSQI vigente vs. último Índice DTI-ALPS por Facultad y Escuela Profesional UNT",
                "unit": "Participantes",
                "group_header": "Indicadores PSQI + DTI-ALPS",
                "group_start": 0,
                "group_span": 4,
                "columns": ["Total", "Buenos (<=5)", "Malos (>5)", "% Mala Cal.", "PSQI Prom.", "ALPS Prom.", "% ALPS >=1.30"],
                "decimals": [0, 0, 0, 1, 2, 3, 1],
                "rows": rows,
                "n_sample": tot_n,
                "note": "Hechos: hecho_evaluacion_psqi y hecho_limpieza_cerebral_alps (última medición vigente por participante). Corte PSQI > 5 (Buysse et al., 1989); ALPS preservado >= 1.30 (marcador subrogado no invasivo).",
            }

        if report_type == "evolucion":
            cur.execute(
                f"""
                WITH psqi_traj AS (
                    SELECT
                        h.participante_key,
                        FIRST_VALUE(h.puntaje_global_psqi) OVER (PARTITION BY h.participante_key ORDER BY dt.fecha ASC) AS psqi_ini,
                        FIRST_VALUE(h.puntaje_global_psqi) OVER (PARTITION BY h.participante_key ORDER BY dt.fecha DESC) AS psqi_fin
                    FROM glympho_dw.hecho_evaluacion_psqi h
                    JOIN glympho_dw.dim_tiempo dt ON dt.tiempo_key = h.tiempo_key
                ),
                psqi_uniq AS (
                    SELECT DISTINCT participante_key, psqi_ini, psqi_fin FROM psqi_traj
                ),
                alps_traj AS (
                    SELECT
                        a.participante_key,
                        COUNT(*) OVER (PARTITION BY a.participante_key) AS n_alps,
                        FIRST_VALUE(a.indice_dti_alps) OVER (PARTITION BY a.participante_key ORDER BY dt.fecha ASC) AS alps_ini,
                        FIRST_VALUE(a.indice_dti_alps) OVER (PARTITION BY a.participante_key ORDER BY dt.fecha DESC) AS alps_fin
                    FROM glympho_dw.hecho_limpieza_cerebral_alps a
                    JOIN glympho_dw.dim_tiempo dt ON dt.tiempo_key = a.tiempo_key
                ),
                alps_uniq AS (
                    SELECT DISTINCT participante_key, n_alps, alps_ini, alps_fin FROM alps_traj
                )
                SELECT
                    dp.facultad,
                    COUNT(*) AS participantes,
                    AVG(pu.psqi_ini) AS psqi_ini,
                    AVG(pu.psqi_fin) AS psqi_fin,
                    AVG(pu.psqi_fin - pu.psqi_ini) AS delta_psqi,
                    ROUND(SUM(CASE WHEN (pu.psqi_fin - pu.psqi_ini) < 0 THEN 1 ELSE 0 END)*100.0 / NULLIF(COUNT(*),0), 1) AS pct_fav_psqi,
                    AVG(au.alps_ini) AS alps_ini,
                    AVG(au.alps_fin) AS alps_fin,
                    ROUND(
                        SUM(CASE WHEN au.n_alps >= 2 AND (au.alps_fin - au.alps_ini) > 0 THEN 1 ELSE 0 END)*100.0
                        / NULLIF(SUM(CASE WHEN au.n_alps >= 2 THEN 1 ELSE 0 END), 0),
                        1
                    ) AS pct_fav_alps
                FROM glympho_dw.dim_participante dp
                JOIN psqi_uniq pu ON pu.participante_key = dp.participante_key
                LEFT JOIN alps_uniq au ON au.participante_key = dp.participante_key
                {w_part}
                GROUP BY dp.facultad
                ORDER BY pct_fav_psqi DESC
                """,
                p_part,
            )
            raw = cur.fetchall()
            rows = []
            tot_n = 0
            acc = [0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0]
            for r in raw:
                n = int(r["participantes"])
                p_ini = round(float(r["psqi_ini"] or 0), 2)
                p_fin = round(float(r["psqi_fin"] or 0), 2)
                dp_val = round(float(r["delta_psqi"] or 0), 2)
                pf_p = round(float(r["pct_fav_psqi"] or 0), 1)
                a_ini = round(float(r["alps_ini"] or 0), 3)
                a_fin = round(float(r["alps_fin"] or 0), 3)
                pf_a = round(float(r["pct_fav_alps"] or 0), 1)
                rows.append({
                    "type": "item",
                    "label": r["facultad"],
                    "values": [n, p_ini, p_fin, dp_val, pf_p, a_ini, a_fin, pf_a],
                    "bad": [False, False, p_fin > 5.0, dp_val > 0, pf_p < 45.0, False, a_fin < 1.30, pf_a < 45.0],
                })
                tot_n += n
                for idx_v, val_v in enumerate((p_ini, p_fin, dp_val, pf_p, a_ini, a_fin, pf_a)):
                    acc[idx_v] += val_v * n

            if tot_n > 0:
                avgs = [round(v / tot_n, d) for v, d in zip(acc, (2, 2, 2, 1, 3, 3, 1))]
                rows.append({
                    "type": "total",
                    "label": "Promedio ponderado cohorte",
                    "values": [tot_n, *avgs],
                    "bad": [False, False, avgs[1] > 5.0, avgs[2] > 0, avgs[3] < 45.0, False, avgs[5] < 1.30, avgs[6] < 45.0],
                })

            return {
                "id": "evolucion",
                "title": "REPORTE 2 · EVOLUCIÓN INDIVIDUAL LONGITUDINAL (KPI-02)",
                "subtitle": "Comparativa Primera vs. Última medición por Facultad (PSQI y DTI-ALPS NULL-safe)",
                "unit": "Trayectoria longitudinal",
                "group_header": "Evolución PSQI / DTI-ALPS",
                "group_start": 1,
                "group_span": 4,
                "columns": ["N", "PSQI Ini.", "PSQI Fin.", "Δ PSQI", "% Fav. PSQI", "ALPS Ini.", "ALPS Fin.", "% Fav. ALPS"],
                "decimals": [0, 2, 2, 2, 1, 3, 3, 1],
                "rows": rows,
                "n_sample": tot_n,
                "note": "KPI-02: En PSQI es favorable Delta < 0; en ALPS es favorable Delta > 0 (calculado solo sobre participantes con >= 2 mediciones ALPS para evitar sesgo por NULL).",
            }

        # Reporte 3: Asociacion PSQI-ALPS (KPI-03) y Auditoria de Reglas / IA (KPI-05)
        cur.execute(
            f"""
            SELECT
                reg.codigo_regla,
                reg.nombre_regla,
                reg.severidad,
                ia.estado_validacion,
                SUM(f.cantidad_recomendaciones) AS recs,
                SUM(f.cantidad_alertas_criticas) AS criticas,
                SUM(f.cantidad_interpretaciones_validadas) AS ia_ok
            FROM glympho_dw.hecho_recomendacion_ia f
            JOIN glympho_dw.dim_participante dp ON dp.participante_key = f.participante_key
            JOIN glympho_dw.dim_regla_decision reg ON reg.regla_decision_key = f.regla_decision_key
            JOIN glympho_dw.dim_interpretacion_ia ia ON ia.interpretacion_ia_key = f.interpretacion_ia_key
            {w_part}
            GROUP BY reg.codigo_regla, reg.nombre_regla, reg.severidad, ia.estado_validacion
            ORDER BY recs DESC
            """,
            p_part,
        )
        raw_rec = cur.fetchall()
        rows = []
        tot_r = tot_c = tot_ia = 0
        for r in raw_rec:
            n_r = int(r["recs"])
            n_c = int(r["criticas"])
            n_i = int(r["ia_ok"])
            pct_c = round(n_c * 100.0 / n_r, 1) if n_r else 0.0
            rows.append({
                "type": "item",
                "label": f"{r['codigo_regla']} · {r['nombre_regla']} ({r['severidad']} / IA: {r['estado_validacion']})",
                "values": [n_r, n_c, pct_c, n_i],
                "bad": [False, n_c > 0 and r["severidad"] == "Critica", pct_c > 30.0, False],
            })
            tot_r += n_r; tot_c += n_c; tot_ia += n_i

        tpct_c = round(tot_c * 100.0 / tot_r, 1) if tot_r else 0.0
        rows.append({
            "type": "total",
            "label": "Totales de auditoría (KPI-05)",
            "values": [tot_r, tot_c, tpct_c, tot_ia],
            "bad": [False, False, tpct_c > 30.0, False],
        })

        return {
            "id": "asociacion_reglas",
            "title": "REPORTE 3 · AUDITORÍA DE REGLAS DETERMINISTAS E IA (KPI-05)",
            "subtitle": "Disparos del motor determinista if-then y validaciones de Gemini sobre la cohorte",
            "unit": "Recomendaciones y auditoría",
            "group_header": "Trazabilidad Reglas / Gemini",
            "group_start": 0,
            "group_span": 4,
            "columns": ["Recomendaciones", "Alertas Críticas", "% Críticas", "IA Aprobadas"],
            "decimals": [0, 0, 1, 0],
            "rows": rows,
            "n_sample": tot_r,
            "note": "Hecho: hecho_recomendacion_ia · Dimensiones: dim_regla_decision, dim_interpretacion_ia. Reglas deterministas auditables (sin modelo predictivo).",
        }

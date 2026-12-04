"""
Proceso ETL idempotente de GlymphoCare v2 (RETL-01 .. RETL-06).
Extrae desde glympho_oltp (13 tablas transaccionales), calcula PSQI (C1-C7),
verifica DTI-ALPS, computa deltas longitudinales NULL-safe y carga el Data Mart
en 4 esquemas en estrella (7 dimensiones, 17 medidas en grano puro).
"""

from __future__ import annotations

import json
import os
import sys
from collections import defaultdict
from datetime import date, datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

import psycopg
from psycopg.rows import dict_row

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from etl.psqi_calculator import compute_dti_alps, compute_psqi

DIAS_SEMANA = {
    1: "Lunes",
    2: "Martes",
    3: "Miercoles",
    4: "Jueves",
    5: "Viernes",
    6: "Sabado",
    7: "Domingo",
}

MESES = {
    1: "Enero", 2: "Febrero", 3: "Marzo", 4: "Abril",
    5: "Mayo", 6: "Junio", 7: "Julio", 8: "Agosto",
    9: "Septiembre", 10: "Octubre", 11: "Noviembre", 12: "Diciembre",
}


def get_dsn() -> str:
    dsn = os.getenv("DATABASE_URL")
    if not dsn:
        env_path = ROOT_DIR / ".env"
        if env_path.exists():
            for line in env_path.read_text(encoding="utf-8-sig").splitlines():
                if line.strip().startswith("DATABASE_URL="):
                    dsn = line.split("=", 1)[1].strip()
                    break
    if not dsn:
        dsn = "postgresql://glympho:glympho_secret_2026@localhost:5433/glymphocare"
    return dsn.replace("postgresql+psycopg://", "postgresql://")


def _rango_edad(edad: int) -> str:
    if edad <= 19:
        return "17-19"
    if edad <= 22:
        return "20-22"
    if edad <= 25:
        return "23-25"
    return "26+"


def _semestre(fecha: date) -> str:
    return f"{fecha.year}-I" if fecha.month <= 7 else f"{fecha.year}-II"


def _ensure_static_dims(cur: psycopg.Cursor) -> Dict[str, Any]:
    # Categoria PSQI
    cur.execute(
        """
        INSERT INTO glympho_dw.dim_categoria_psqi (categoria_psqi, clasificacion_dicotomica, rango_puntaje, escala_tipo, orden) VALUES
            ('Buena calidad (0-5)', 'Buen dormidor', '0-5', 'Ordinal (0-21)', 1),
            ('Mala calidad leve/moderada (6-10)', 'Mal dormidor', '6-10', 'Ordinal (0-21)', 2),
            ('Bastante mala (11-15)', 'Mal dormidor', '11-15', 'Ordinal (0-21)', 3),
            ('Mala calidad severa (16-21)', 'Mal dormidor', '16-21', 'Ordinal (0-21)', 4)
        ON CONFLICT (categoria_psqi) DO NOTHING
        """
    )
    cur.execute("SELECT categoria_psqi, categoria_psqi_key FROM glympho_dw.dim_categoria_psqi")
    cat_map = {r["categoria_psqi"]: r["categoria_psqi_key"] for r in cur.fetchall()}

    # Componentes PSQI
    cur.execute("SELECT componente_id, codigo, nombre_componente, dominio_sueno, escala_max FROM glympho_oltp.componente_psqi")
    comps = cur.fetchall()
    if comps:
        cur.executemany(
            """
            INSERT INTO glympho_dw.dim_componente_psqi
                (componente_id_oltp, codigo, nombre_componente, dominio_sueno, escala_max)
            VALUES (%s, %s, %s, %s, %s)
            ON CONFLICT (componente_id_oltp) DO UPDATE SET
                nombre_componente = EXCLUDED.nombre_componente,
                dominio_sueno = EXCLUDED.dominio_sueno
            """,
            [(c["componente_id"], c["codigo"], c["nombre_componente"], c["dominio_sueno"], c["escala_max"]) for c in comps],
        )
    cur.execute("SELECT componente_id_oltp, codigo, componente_psqi_key FROM glympho_dw.dim_componente_psqi")
    comp_by_id = {}
    comp_by_code = {}
    for r in cur.fetchall():
        comp_by_id[r["componente_id_oltp"]] = r["componente_psqi_key"]
        comp_by_code[r["codigo"]] = r["componente_psqi_key"]

    # Neuroimagen ROI
    cur.execute("SELECT protocolo_id, roi_descripcion, param_adquisicion, pipeline, tipo_marcador FROM glympho_oltp.protocolo_dti")
    protos = cur.fetchall()
    if protos:
        cur.executemany(
            """
            INSERT INTO glympho_dw.dim_neuroimagen_roi
                (protocolo_id_oltp, roi_descripcion, param_adquisicion, pipeline, tipo_marcador)
            VALUES (%s, %s, %s, %s, %s)
            ON CONFLICT (protocolo_id_oltp) DO UPDATE SET
                roi_descripcion = EXCLUDED.roi_descripcion,
                param_adquisicion = EXCLUDED.param_adquisicion,
                pipeline = EXCLUDED.pipeline
            """,
            [(p["protocolo_id"], p["roi_descripcion"], p["param_adquisicion"], p["pipeline"], p["tipo_marcador"]) for p in protos],
        )
    cur.execute("SELECT protocolo_id_oltp, neuroimagen_roi_key FROM glympho_dw.dim_neuroimagen_roi")
    roi_map = {r["protocolo_id_oltp"]: r["neuroimagen_roi_key"] for r in cur.fetchall()}

    # Regla Decision
    cur.execute("SELECT regla_id, codigo_regla, nombre_regla, umbral_condicion, severidad, tipo_recomendacion FROM glympho_oltp.regla_decision")
    rules = cur.fetchall()
    if rules:
        cur.executemany(
            """
            INSERT INTO glympho_dw.dim_regla_decision
                (regla_id_oltp, codigo_regla, nombre_regla, umbral_condicion, severidad, tipo_recomendacion)
            VALUES (%s, %s, %s, %s, %s, %s)
            ON CONFLICT (regla_id_oltp) DO UPDATE SET
                nombre_regla = EXCLUDED.nombre_regla,
                umbral_condicion = EXCLUDED.umbral_condicion,
                severidad = EXCLUDED.severidad,
                tipo_recomendacion = EXCLUDED.tipo_recomendacion
            """,
            [(r["regla_id"], r["codigo_regla"], r["nombre_regla"], r["umbral_condicion"], r["severidad"], r["tipo_recomendacion"]) for r in rules],
        )
    cur.execute("SELECT regla_id_oltp, regla_decision_key FROM glympho_dw.dim_regla_decision")
    regla_map = {r["regla_id_oltp"]: r["regla_decision_key"] for r in cur.fetchall()}

    return {
        "cat": cat_map,
        "comp_id": comp_by_id,
        "comp_code": comp_by_code,
        "roi": roi_map,
        "regla": regla_map,
    }


def _sync_dim_tiempo(cur: psycopg.Cursor, fechas: set[date]) -> Dict[date, int]:
    cur.execute("SELECT fecha, tiempo_key FROM glympho_dw.dim_tiempo")
    t_map = {r["fecha"]: r["tiempo_key"] for r in cur.fetchall()}
    missing = sorted(f for f in fechas if f and f not in t_map)
    if missing:
        rows = []
        for f in missing:
            dow = f.isoweekday()
            rows.append((f, dow, DIAS_SEMANA[dow], dow >= 6, f.isocalendar().week, f.month, MESES[f.month], _semestre(f), f.year))
        cur.executemany(
            """
            INSERT INTO glympho_dw.dim_tiempo
                (fecha, dia_semana_num, dia_semana, es_fin_semana, semana_anio, mes, mes_nombre, semestre, anio)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (fecha) DO NOTHING
            """,
            rows,
        )
        cur.execute("SELECT fecha, tiempo_key FROM glympho_dw.dim_tiempo")
        t_map = {r["fecha"]: r["tiempo_key"] for r in cur.fetchall()}
    return t_map


def _get_or_create_ia_dim(cur: psycopg.Cursor, ia_cache: Dict[tuple, int], estado: str, modelo: str, nivel: str) -> int:
    key = (estado, modelo, nivel)
    if key in ia_cache:
        return ia_cache[key]
    cur.execute(
        """
        INSERT INTO glympho_dw.dim_interpretacion_ia (estado_validacion, modelo_llm, nivel_resumen)
        VALUES (%s, %s, %s)
        ON CONFLICT (estado_validacion, modelo_llm, nivel_resumen) DO NOTHING
        """,
        (estado, modelo, nivel),
    )
    cur.execute(
        """
        SELECT interpretacion_ia_key FROM glympho_dw.dim_interpretacion_ia
        WHERE estado_validacion = %s AND modelo_llm = %s AND nivel_resumen = %s
        """,
        (estado, modelo, nivel),
    )
    k = cur.fetchone()["interpretacion_ia_key"]
    ia_cache[key] = k
    return k


def run_etl(
    origen: str = "manual",
    dsn: Optional[str] = None,
    participante_id: Optional[int] = None,
) -> Dict[str, Any]:
    """Ejecuta el pipeline ETL completo (o incremental por participante_id) hacia glympho_dw."""
    conn_dsn = (dsn or get_dsn()).replace("postgresql+psycopg://", "postgresql://")
    errores: List[str] = []
    filas_leidas = 0
    filas_cargadas = 0
    filas_rechazadas = 0

    with psycopg.connect(conn_dsn, row_factory=dict_row) as conn:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO glympho_dw.etl_ejecucion_log (origen, estado) VALUES (%s, 'en_proceso') RETURNING id",
                (origen,),
            )
            log_id = cur.fetchone()["id"]
            conn.commit()

        try:
            with conn.cursor() as cur:
                dims = _ensure_static_dims(cur)

                # 1. Participantes
                part_sql = """
                    SELECT p.participante_id, p.codigo_anonimo, p.sexo, p.anio_nac, p.ciclo_academico,
                           c.nombre_carrera AS carrera, f.nombre_facultad AS facultad, f.codigo_facultad
                    FROM glympho_oltp.participante p
                    JOIN glympho_oltp.carrera c ON c.carrera_id = p.carrera_id
                    JOIN glympho_oltp.facultad f ON f.facultad_id = c.facultad_id
                """
                params: tuple = ()
                if participante_id is not None:
                    part_sql += " WHERE p.participante_id = %s"
                    params = (participante_id,)
                part_sql += " ORDER BY p.participante_id"
                cur.execute(part_sql, params)
                participantes = cur.fetchall()

                ref_year = date.today().year
                if participantes:
                    cur.executemany(
                        """
                        INSERT INTO glympho_dw.dim_participante
                            (participante_id_oltp, codigo_anonimo, sexo, anio_nac, edad, rango_edad,
                             ciclo_academico, carrera, facultad, codigo_facultad)
                        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                        ON CONFLICT (participante_id_oltp) DO UPDATE SET
                            sexo = EXCLUDED.sexo,
                            anio_nac = EXCLUDED.anio_nac,
                            edad = EXCLUDED.edad,
                            rango_edad = EXCLUDED.rango_edad,
                            ciclo_academico = EXCLUDED.ciclo_academico,
                            carrera = EXCLUDED.carrera,
                            facultad = EXCLUDED.facultad,
                            codigo_facultad = EXCLUDED.codigo_facultad
                        """,
                        [
                            (
                                p["participante_id"],
                                p["codigo_anonimo"],
                                p["sexo"],
                                p["anio_nac"],
                                ref_year - p["anio_nac"],
                                _rango_edad(ref_year - p["anio_nac"]),
                                p["ciclo_academico"],
                                p["carrera"],
                                p["facultad"],
                                p["codigo_facultad"],
                            )
                            for p in participantes
                        ],
                    )
                cur.execute("SELECT participante_id_oltp, participante_key FROM glympho_dw.dim_participante")
                part_map = {r["participante_id_oltp"]: r["participante_key"] for r in cur.fetchall()}

                # 2. Extraer evaluaciones PSQI, mediciones ALPS y recomendaciones
                where_part = " WHERE participante_id = %s" if participante_id is not None else ""

                cur.execute(
                    f"""
                    SELECT evaluacion_id, participante_id, fecha_evaluacion, hora_acostarse,
                           minutos_latencia, hora_levantarse, horas_sueno_real,
                           puntaje_global, es_mal_dormidor, categoria_psqi
                    FROM glympho_oltp.evaluacion_psqi
                    {where_part}
                    ORDER BY participante_id, fecha_evaluacion ASC
                    """,
                    params,
                )
                evals = cur.fetchall()

                cur.execute(
                    """
                    SELECT pc.evaluacion_id, c.codigo, pc.puntaje
                    FROM glympho_oltp.puntaje_componente_psqi pc
                    JOIN glympho_oltp.componente_psqi c ON c.componente_id = pc.componente_id
                    """
                )
                comp_scores_by_eval: Dict[int, Dict[str, int]] = defaultdict(dict)
                for r in cur.fetchall():
                    comp_scores_by_eval[r["evaluacion_id"]][r["codigo"]] = int(r["puntaje"])

                cur.execute("SELECT evaluacion_id, numero_item, valor_respuesta FROM glympho_oltp.respuesta_psqi")
                resp_by_eval: Dict[int, Dict[str, int]] = defaultdict(dict)
                for r in cur.fetchall():
                    resp_by_eval[r["evaluacion_id"]][r["numero_item"]] = int(r["valor_respuesta"])

                cur.execute(
                    f"""
                    SELECT alps_id, participante_id, protocolo_id, fecha_resonancia,
                           dxx_proy, dxx_asoc, dyy_proy, dzz_asoc, indice_alps, es_alps_preservado
                    FROM glympho_oltp.medicion_dti_alps
                    {where_part}
                    ORDER BY participante_id, fecha_resonancia ASC
                    """,
                    params,
                )
                alps_rows = cur.fetchall()

                cur.execute(
                    f"""
                    SELECT recomendacion_id, participante_id, regla_id, es_alerta_critica, fecha_generacion
                    FROM glympho_oltp.recomendacion_generada
                    {where_part}
                    ORDER BY recomendacion_id
                    """,
                    params,
                )
                rec_rows = cur.fetchall()

                # Ultima interpretacion de Gemini por recomendacion o participante
                cur.execute(
                    """
                    SELECT recomendacion_id, participante_id, modelo_llm, nivel_resumen, estado_validacion
                    FROM glympho_oltp.interpretacion_gemini
                    ORDER BY fecha_generacion DESC
                    """
                )
                ia_by_rec: Dict[int, Dict[str, Any]] = {}
                ia_by_part: Dict[int, Dict[str, Any]] = {}
                for r in cur.fetchall():
                    if r["recomendacion_id"] and r["recomendacion_id"] not in ia_by_rec:
                        ia_by_rec[r["recomendacion_id"]] = r
                    if r["participante_id"] and r["participante_id"] not in ia_by_part:
                        ia_by_part[r["participante_id"]] = r

                # Sincronizar fechas en dim_tiempo
                fechas_necesarias = set()
                for e in evals:
                    fechas_necesarias.add(e["fecha_evaluacion"])
                for a in alps_rows:
                    fechas_necesarias.add(a["fecha_resonancia"])
                for rec in rec_rows:
                    fechas_necesarias.add(rec["fecha_generacion"].date())
                tiempo_map = _sync_dim_tiempo(cur, fechas_necesarias)

                # 3. Cargar Hecho 1 (Evaluacion PSQI) y Hecho 2 (Detalle Componentes C1-C7)
                psqi_fact_batch = []
                comp_fact_batch = []
                prev_psqi_by_part: Dict[int, int] = {}

                for ev in evals:
                    filas_leidas += 1
                    eid = ev["evaluacion_id"]
                    pid = ev["participante_id"]
                    p_key = part_map.get(pid)
                    t_key = tiempo_map.get(ev["fecha_evaluacion"])
                    cat_key = dims["cat"].get(ev["categoria_psqi"])
                    if not p_key or not t_key or not cat_key:
                        filas_rechazadas += 1
                        errores.append(f"PSQI eval_id={eid}: clave dimensional faltante.")
                        continue

                    scores = comp_scores_by_eval.get(eid, {})
                    if len(scores) < 7 and eid in resp_by_eval:
                        calc = compute_psqi(
                            ev["hora_acostarse"],
                            ev["minutos_latencia"],
                            ev["hora_levantarse"],
                            float(ev["horas_sueno_real"]),
                            resp_by_eval[eid],
                        )
                        scores = {
                            "C1": int(calc["c1_calidad"]),
                            "C2": int(calc["c2_latencia"]),
                            "C3": int(calc["c3_duracion"]),
                            "C4": int(calc["c4_eficiencia"]),
                            "C5": int(calc["c5_alteraciones"]),
                            "C6": int(calc["c6_medicacion"]),
                            "C7": int(calc["c7_disfuncion"]),
                        }

                    pg = int(ev["puntaje_global"])
                    prev_pg = prev_psqi_by_part.get(pid)
                    delta_psqi = (pg - prev_pg) if prev_pg is not None else None
                    fav_psqi = (1 if delta_psqi < 0 else 0) if delta_psqi is not None else None
                    prev_psqi_by_part[pid] = pg

                    psqi_fact_batch.append(
                        (
                            eid,
                            t_key,
                            p_key,
                            cat_key,
                            pg,
                            1 if ev["es_mal_dormidor"] else 0,
                            1,
                            delta_psqi,
                            fav_psqi,
                        )
                    )

                    for code in ("C1", "C2", "C3", "C4", "C5", "C6", "C7"):
                        if code in scores and code in dims["comp_code"]:
                            val_c = int(scores[code])
                            comp_fact_batch.append(
                                (
                                    eid,
                                    t_key,
                                    p_key,
                                    dims["comp_code"][code],
                                    val_c,
                                    1 if val_c >= 2 else 0,
                                )
                            )

                if psqi_fact_batch:
                    cur.executemany(
                        """
                        INSERT INTO glympho_dw.hecho_evaluacion_psqi (
                            evaluacion_id_oltp, tiempo_key, participante_key, categoria_psqi_key,
                            puntaje_global_psqi, indicador_mal_dormidor, cantidad_evaluaciones_psqi,
                            delta_psqi_individual, indicador_evolucion_favorable_psqi, actualizado_en
                        ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, NOW())
                        ON CONFLICT (evaluacion_id_oltp) DO UPDATE SET
                            tiempo_key = EXCLUDED.tiempo_key,
                            categoria_psqi_key = EXCLUDED.categoria_psqi_key,
                            puntaje_global_psqi = EXCLUDED.puntaje_global_psqi,
                            indicador_mal_dormidor = EXCLUDED.indicador_mal_dormidor,
                            delta_psqi_individual = EXCLUDED.delta_psqi_individual,
                            indicador_evolucion_favorable_psqi = EXCLUDED.indicador_evolucion_favorable_psqi,
                            actualizado_en = NOW()
                        """,
                        psqi_fact_batch,
                    )
                    filas_cargadas += len(psqi_fact_batch)

                if comp_fact_batch:
                    cur.executemany(
                        """
                        INSERT INTO glympho_dw.hecho_detalle_componente_psqi (
                            evaluacion_id_oltp, tiempo_key, participante_key, componente_psqi_key,
                            puntaje_componente_psqi, indicador_componente_alterado, actualizado_en
                        ) VALUES (%s, %s, %s, %s, %s, %s, NOW())
                        ON CONFLICT (evaluacion_id_oltp, componente_psqi_key) DO UPDATE SET
                            puntaje_componente_psqi = EXCLUDED.puntaje_componente_psqi,
                            indicador_componente_alterado = EXCLUDED.indicador_componente_alterado,
                            actualizado_en = NOW()
                        """,
                        comp_fact_batch,
                    )
                    filas_cargadas += len(comp_fact_batch)

                # 4. Cargar Hecho 3 (Limpieza Cerebral DTI-ALPS)
                alps_fact_batch = []
                prev_alps_by_part: Dict[int, float] = {}
                for row in alps_rows:
                    filas_leidas += 1
                    aid = row["alps_id"]
                    pid = row["participante_id"]
                    p_key = part_map.get(pid)
                    t_key = tiempo_map.get(row["fecha_resonancia"])
                    roi_key = dims["roi"].get(row["protocolo_id"])
                    if not p_key or not t_key or not roi_key:
                        filas_rechazadas += 1
                        errores.append(f"ALPS alps_id={aid}: clave dimensional faltante.")
                        continue

                    try:
                        calc = compute_dti_alps(
                            float(row["dxx_proy"]),
                            float(row["dxx_asoc"]),
                            float(row["dyy_proy"]),
                            float(row["dzz_asoc"]),
                            indice_reportado=float(row["indice_alps"]),
                        )
                    except ValueError as exc:
                        filas_rechazadas += 1
                        errores.append(f"ALPS alps_id={aid}: {exc}")
                        continue

                    idx_alps = float(calc["indice_alps"])
                    prev_a = prev_alps_by_part.get(pid)
                    delta_a = round(idx_alps - prev_a, 4) if prev_a is not None else None
                    fav_a = (1 if delta_a > 0 else 0) if delta_a is not None else None
                    prev_alps_by_part[pid] = idx_alps

                    alps_fact_batch.append(
                        (
                            aid,
                            t_key,
                            p_key,
                            roi_key,
                            calc["difusividad_perivascular_x"],
                            calc["difusividad_referencia_yz"],
                            idx_alps,
                            1 if calc["es_alps_preservado"] else 0,
                            1,
                            delta_a,
                            fav_a,
                        )
                    )

                if alps_fact_batch:
                    cur.executemany(
                        """
                        INSERT INTO glympho_dw.hecho_limpieza_cerebral_alps (
                            alps_id_oltp, tiempo_key, participante_key, neuroimagen_roi_key,
                            difusividad_perivascular_x, difusividad_referencia_yz, indice_dti_alps,
                            indicador_alps_preservado, cantidad_mediciones_alps,
                            delta_alps_individual, indicador_evolucion_favorable_alps, actualizado_en
                        ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, NOW())
                        ON CONFLICT (alps_id_oltp) DO UPDATE SET
                            tiempo_key = EXCLUDED.tiempo_key,
                            neuroimagen_roi_key = EXCLUDED.neuroimagen_roi_key,
                            difusividad_perivascular_x = EXCLUDED.difusividad_perivascular_x,
                            difusividad_referencia_yz = EXCLUDED.difusividad_referencia_yz,
                            indice_dti_alps = EXCLUDED.indice_dti_alps,
                            indicador_alps_preservado = EXCLUDED.indicador_alps_preservado,
                            delta_alps_individual = EXCLUDED.delta_alps_individual,
                            indicador_evolucion_favorable_alps = EXCLUDED.indicador_evolucion_favorable_alps,
                            actualizado_en = NOW()
                        """,
                        alps_fact_batch,
                    )
                    filas_cargadas += len(alps_fact_batch)

                # 5. Cargar Hecho 4 (Recomendaciones y Auditoria IA)
                cur.execute("SELECT estado_validacion, modelo_llm, nivel_resumen, interpretacion_ia_key FROM glympho_dw.dim_interpretacion_ia")
                ia_cache = {(r["estado_validacion"], r["modelo_llm"], r["nivel_resumen"]): r["interpretacion_ia_key"] for r in cur.fetchall()}

                rec_fact_batch = []
                for rec in rec_rows:
                    filas_leidas += 1
                    rid = rec["recomendacion_id"]
                    pid = rec["participante_id"]
                    p_key = part_map.get(pid)
                    t_key = tiempo_map.get(rec["fecha_generacion"].date())
                    reg_key = dims["regla"].get(rec["regla_id"])
                    if not p_key or not t_key or not reg_key:
                        filas_rechazadas += 1
                        continue

                    ia_row = ia_by_rec.get(rid) or ia_by_part.get(pid)
                    if ia_row:
                        ia_key = _get_or_create_ia_dim(
                            cur,
                            ia_cache,
                            ia_row["estado_validacion"],
                            ia_row["modelo_llm"],
                            ia_row["nivel_resumen"],
                        )
                        ia_valid = 1 if ia_row["estado_validacion"] == "APROBADA" else 0
                    else:
                        ia_key = _get_or_create_ia_dim(cur, ia_cache, "SIN_RESUMEN", "pendiente", "Individual")
                        ia_valid = 0

                    rec_fact_batch.append(
                        (
                            rid,
                            t_key,
                            p_key,
                            reg_key,
                            ia_key,
                            1,
                            1 if rec["es_alerta_critica"] else 0,
                            ia_valid,
                        )
                    )

                if rec_fact_batch:
                    cur.executemany(
                        """
                        INSERT INTO glympho_dw.hecho_recomendacion_ia (
                            recomendacion_id_oltp, tiempo_key, participante_key, regla_decision_key,
                            interpretacion_ia_key, cantidad_recomendaciones,
                            cantidad_alertas_criticas, cantidad_interpretaciones_validadas, actualizado_en
                        ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, NOW())
                        ON CONFLICT (recomendacion_id_oltp) DO UPDATE SET
                            regla_decision_key = EXCLUDED.regla_decision_key,
                            interpretacion_ia_key = EXCLUDED.interpretacion_ia_key,
                            cantidad_alertas_criticas = EXCLUDED.cantidad_alertas_criticas,
                            cantidad_interpretaciones_validadas = EXCLUDED.cantidad_interpretaciones_validadas,
                            actualizado_en = NOW()
                        """,
                        rec_fact_batch,
                    )
                    filas_cargadas += len(rec_fact_batch)

            estado_final = "completado_con_alertas" if filas_rechazadas > 0 else "completado"
            with conn.cursor() as cur:
                cur.execute(
                    """
                    UPDATE glympho_dw.etl_ejecucion_log
                    SET fin = NOW(), estado = %s, filas_leidas = %s, filas_cargadas = %s,
                        filas_rechazadas = %s, detalle_errores = %s::jsonb
                    WHERE id = %s
                    """,
                    (estado_final, filas_leidas, filas_cargadas, filas_rechazadas, json.dumps(errores[:50]), log_id),
                )
            conn.commit()
            return {
                "log_id": log_id,
                "estado": estado_final,
                "filas_leidas": filas_leidas,
                "filas_cargadas": filas_cargadas,
                "filas_rechazadas": filas_rechazadas,
                "errores": errores[:10],
            }
        except Exception as exc:
            conn.rollback()
            with conn.cursor() as cur:
                cur.execute(
                    """
                    UPDATE glympho_dw.etl_ejecucion_log
                    SET fin = NOW(), estado = 'error', detalle_errores = %s::jsonb
                    WHERE id = %s
                    """,
                    (json.dumps([str(exc)]), log_id),
                )
            conn.commit()
            raise


if __name__ == "__main__":
    print(json.dumps(run_etl(origen="cli"), indent=2, default=str))

"""
Generador determinista de cohorte academica UNT (v2: PSQI + Indice DTI-ALPS).
90 participantes anonimizados (UNT-001..UNT-090) en 4 facultades / 8 escuelas,
270 evaluaciones longitudinales PSQI (19 items, C1-C7), 160 mediciones DTI-ALPS
(70 con seguimiento y 20 con medicion unica para probar KPI-02 NULL-safe),
disparo de reglas deterministas, auditoria IA base, ETL completo al Data Mart
y 3 archivos CSV de demostracion DTI-ALPS en sample_csvs/.
"""

from __future__ import annotations

import csv
import json
import random
import sys
from datetime import date, time, timedelta
from pathlib import Path
from typing import Any, Dict, List

import bcrypt
import psycopg
from psycopg.rows import dict_row

ROOT_DIR = Path(__file__).resolve().parent.parent
BACKEND_DIR = ROOT_DIR / "backend"
for p in (ROOT_DIR, BACKEND_DIR):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from app.services.rules_engine import evaluate_rules, persist_recommendations
from etl.psqi_calculator import compute_dti_alps, compute_psqi
from etl.run_etl import get_dsn, run_etl

CARRERAS_SPEC = [
    ("Ingeniería", "Ing. de Sistemas", 20, 0.56),
    ("Ingeniería", "Ing. Industrial", 12, 0.52),
    ("Ingeniería", "Ing. Civil", 8, 0.48),
    ("Educación y Ciencias de la Comunicación", "Educación Secundaria", 14, 0.62),
    ("Educación y Ciencias de la Comunicación", "Ciencias de la Comunicación", 10, 0.58),
    ("Ciencias de la Salud", "Psicología", 10, 0.36),
    ("Ciencias de la Salud", "Enfermería", 8, 0.38),
    ("Ciencias Económicas", "Administración", 8, 0.48),
]  # Total = 90 estudiantes UNT

DEMO_USERS = [
    ("admin@glymphocare.edu.pe", "Glympho2026!", "Dr. Admin BI (UNT)", "admin"),
    ("analista@glymphocare.edu.pe", "Glympho2026!", "Analista BI G5", "analista"),
    ("investigador@glymphocare.edu.pe", "Glympho2026!", "Investigador Campo", "investigador"),
    ("estudiante@glymphocare.edu.pe", "Glympho2026!", "Participante UNT-001", "participante"),
]


def _hash_pw(pw: str) -> str:
    return bcrypt.hashpw(pw.encode("utf-8"), bcrypt.gensalt(rounds=10)).decode("utf-8")


def _clamp(val: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, val))


def _make_psqi_inputs(rng: random.Random, poor_bias: float, trend_shift: float) -> Dict[str, Any]:
    """Genera respuestas realistas de 19 items PSQI segun sesgo de riesgo y tendencia temporal."""
    risk = _clamp(poor_bias + trend_shift + rng.gauss(0, 0.14), 0.05, 0.96)
    is_poor = risk > 0.50

    bed_hour = rng.choice([23, 0, 1, 2]) if is_poor else rng.choice([22, 23])
    bed_min = rng.choice([0, 15, 30, 45])
    hora_acostarse = time(bed_hour, bed_min)

    latencia = int(_clamp(rng.gauss(34 if is_poor else 13, 10), 5, 85))
    horas_real = round(_clamp(rng.gauss(5.6 if is_poor else 7.4, 0.7), 4.0, 9.0), 1)
    tib_h = horas_real + latencia / 60.0 + (rng.uniform(0.5, 1.3) if is_poor else rng.uniform(0.1, 0.45))

    wake_total_min = int((bed_hour * 60 + bed_min + round(tib_h * 60)) % (24 * 60))
    hora_levantarse = time(wake_total_min // 60, wake_total_min % 60)

    def _item(p_hi: float) -> int:
        r = rng.random()
        if r < p_hi * 0.28:
            return 3
        if r < p_hi * 0.72:
            return 2
        if r < p_hi * 1.15:
            return 1
        return 0

    items = {
        "5a": min(3, max(0, int(latencia // 18) if is_poor else (1 if latencia > 20 else 0))),
        "5b": _item(0.65 if is_poor else 0.25),
        "5c": _item(0.50 if is_poor else 0.20),
        "5d": _item(0.30 if is_poor else 0.08),
        "5e": _item(0.25 if is_poor else 0.08),
        "5f": _item(0.45 if is_poor else 0.15),
        "5g": _item(0.35 if is_poor else 0.12),
        "5h": _item(0.55 if is_poor else 0.20),
        "5i": _item(0.35 if is_poor else 0.12),
        "5j": _item(0.45 if is_poor else 0.10),
        "6": 2 if risk > 0.68 else (1 if is_poor else 0),
        "7": 1 if (risk > 0.75 and rng.random() < 0.35) else 0,
        "8": 2 if risk > 0.62 else (1 if is_poor else 0),
        "9": 2 if risk > 0.58 else (1 if rng.random() < 0.4 else 0),
    }

    calc = compute_psqi(hora_acostarse, latencia, hora_levantarse, horas_real, items)
    return {
        "hora_acostarse": hora_acostarse,
        "minutos_latencia": latencia,
        "hora_levantarse": hora_levantarse,
        "horas_sueno_real": horas_real,
        "items": items,
        "calc": calc,
    }


def _generate_sample_csvs() -> None:
    sample_dir = ROOT_DIR / "sample_csvs"
    sample_dir.mkdir(parents=True, exist_ok=True)
    # Limpiar CSVs obsoletos de wearables v1 si aun existieran
    for old_name in (
        "plantilla_wearable_glymphocare.csv",
        "wearable_unt001_limpio_7noches.csv",
        "wearable_validacion_mixta_demo.csv",
    ):
        old_path = sample_dir / old_name
        if old_path.exists():
            old_path.unlink()

    headers = [
        "codigo_anonimo",
        "fecha_resonancia",
        "pipeline",
        "roi_descripcion",
        "param_adquisicion",
        "dxx_proy",
        "dxx_asoc",
        "dyy_proy",
        "dzz_asoc",
        "indice_alps",
    ]

    with open(sample_dir / "plantilla_dti_alps_glymphocare.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(headers)
        w.writerow([
            "UNT-001", "2026-11-22", "FSL / TBSS + ROI manual",
            "ROI Esferica 5mm (Fibras Proyeccion y Asociacion)",
            "MRI 3T DTI · b=1000 s/mm2 · 64 direcciones",
            "0.7120", "0.6980", "0.4520", "0.4480", "1.5667",
        ])

    lote_rows = [
        ["UNT-001", "2026-11-24", "FSL / TBSS + ROI manual", "ROI Esferica 5mm (Fibras Proyeccion y Asociacion)", "MRI 3T DTI · b=1000 s/mm2 · 64 direcciones", "0.7280", "0.7120", "0.4490", "0.4510", "1.6000"],
        ["UNT-002", "2026-11-24", "alps automatizado (GitHub)", "ROI Atlas JHU-ICBM (Proyeccion/Asociacion Bilateral)", "MRI 3T DTI · b=1000 s/mm2 · Correccion Eddy/Topup", "0.6050", "0.5850", "0.4780", "0.4820", "1.2396"],
        ["UNT-003", "2026-11-24", "alps automatizado (GitHub)", "ROI Atlas JHU-ICBM (Proyeccion/Asociacion Bilateral)", "MRI 3T DTI · b=1000 s/mm2 · Correccion Eddy/Topup", "0.7450", "0.7350", "0.4460", "0.4540", "1.6444"],
    ]
    with open(sample_dir / "dti_alps_lote_demo_fsl.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(headers)
        w.writerows(lote_rows)

    mixta_rows = [
        ["UNT-004", "2026-11-25", "FSL / TBSS + ROI manual", "ROI Esferica 5mm", "MRI 3T DTI", "0.6900", "0.6700", "0.4500", "0.4500", "1.5111"],
        # Error intencional 1: indice_alps reportado no coincide con la formula
        ["UNT-005", "2026-11-25", "FSL / TBSS + ROI manual", "ROI Esferica 5mm", "MRI 3T DTI", "0.6800", "0.6600", "0.4500", "0.4500", "1.9900"],
        # Error intencional 2: fecha futura no permitida
        ["UNT-006", "2029-12-01", "alps automatizado (GitHub)", "ROI JHU-ICBM", "MRI 3T DTI", "0.6500", "0.6300", "0.4600", "0.4600", "1.3913"],
    ]
    with open(sample_dir / "dti_alps_validacion_mixta_demo.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(headers)
        w.writerows(mixta_rows)


def seed_database(dsn: str | None = None) -> None:
    rng = random.Random(202612)
    conn_dsn = (dsn or get_dsn()).replace("postgresql+psycopg://", "postgresql://")

    with psycopg.connect(conn_dsn, row_factory=dict_row) as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT COUNT(*) AS c FROM glympho_oltp.participante")
            existing = int(cur.fetchone()["c"])
            if existing >= 90:
                print(f"Cohorte v2 ya sembrada ({existing} participantes). Ejecutando ETL...")
                conn.commit()
                run_etl(origen="seed_check", dsn=conn_dsn)
                return

            # Asegurar catalogos base (carrera, componente_psqi, protocolo_dti, regla_decision)
            cur.execute("SELECT carrera_id, nombre_carrera FROM glympho_oltp.carrera")
            carrera_map = {r["nombre_carrera"]: r["carrera_id"] for r in cur.fetchall()}

            cur.execute("SELECT componente_id, codigo FROM glympho_oltp.componente_psqi")
            comp_map = {r["codigo"]: r["componente_id"] for r in cur.fetchall()}

            cur.execute("SELECT protocolo_id, pipeline FROM glympho_oltp.protocolo_dti")
            proto_rows = cur.fetchall()
            proto_ids = [r["protocolo_id"] for r in proto_rows]

            cur.execute("SELECT * FROM glympho_oltp.regla_decision WHERE activo = TRUE ORDER BY regla_id")
            rules = cur.fetchall()

            # 1. Usuarios demo
            pw_hash = _hash_pw("Glympho2026!")
            user_ids = {}
            for email, _, nombre, rol in DEMO_USERS:
                cur.execute(
                    """
                    INSERT INTO glympho_oltp.usuario (email, password_hash, nombre_display, rol, activo)
                    VALUES (%s, %s, %s, %s, TRUE)
                    ON CONFLICT (email) DO UPDATE SET nombre_display = EXCLUDED.nombre_display
                    RETURNING id
                    """,
                    (email, pw_hash, nombre, rol),
                )
                user_ids[email] = cur.fetchone()["id"]

            # 2. 90 Participantes UNT en 4 facultades / 8 escuelas
            eval_dates = [date(2026, 9, 15), date(2026, 10, 15), date(2026, 11, 15)]
            alps_dates = [date(2026, 9, 20), date(2026, 11, 20)]

            idx_global = 0
            resp_batch = []
            comp_batch = []
            alps_batch = []

            part_trajectories: List[Dict[str, Any]] = []

            for _, carrera_name, count, base_risk in CARRERAS_SPEC:
                cid = carrera_map[carrera_name]
                for _ in range(count):
                    idx_global += 1
                    codigo = f"UNT-{idx_global:03d}"
                    edad = rng.randint(18, 26)
                    anio_nac = 2026 - edad
                    sexo = rng.choices(["F", "M", "Otro"], weights=[0.48, 0.50, 0.02])[0]
                    ciclo = rng.randint(3, 10)
                    uid = user_ids["estudiante@glymphocare.edu.pe"] if idx_global == 1 else None

                    cur.execute(
                        """
                        INSERT INTO glympho_oltp.participante
                            (usuario_id, carrera_id, codigo_anonimo, sexo, anio_nac, ciclo_academico, fecha_registro)
                        VALUES (%s, %s, %s, %s, %s, %s, %s)
                        RETURNING participante_id
                        """,
                        (uid, cid, codigo, sexo, anio_nac, ciclo, date(2026, 9, 10)),
                    )
                    pid = int(cur.fetchone()["participante_id"])

                    cur.execute(
                        "INSERT INTO glympho_oltp.consentimiento (participante_id, version_texto, aceptado) VALUES (%s, 'v2.0-UNT-2026', TRUE)",
                        (pid,),
                    )

                    # Tendencia longitudinal personal (~72% mejora o estable, ~28% empeora)
                    worsens = (idx_global % 7 == 0) or (idx_global % 11 == 0)
                    shifts = [-0.04, 0.04, 0.14] if worsens else [0.06, -0.02, -0.10]

                    eval_hist = []
                    for ev_dt, sh in zip(eval_dates, shifts):
                        psqi_data = _make_psqi_inputs(rng, base_risk, sh)
                        calc = psqi_data["calc"]
                        cur.execute(
                            """
                            INSERT INTO glympho_oltp.evaluacion_psqi (
                                participante_id, fecha_evaluacion, hora_acostarse, minutos_latencia,
                                hora_levantarse, horas_sueno_real, eficiencia_habitual_pct,
                                puntaje_global, es_mal_dormidor, categoria_psqi
                            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                            RETURNING evaluacion_id
                            """,
                            (
                                pid,
                                ev_dt,
                                psqi_data["hora_acostarse"],
                                psqi_data["minutos_latencia"],
                                psqi_data["hora_levantarse"],
                                psqi_data["horas_sueno_real"],
                                calc["eficiencia_habitual_pct"],
                                calc["psqi_global"],
                                calc["es_mal_dormidor"],
                                calc["categoria_psqi"],
                            ),
                        )
                        eid = int(cur.fetchone()["evaluacion_id"])
                        eval_hist.append({"evaluacion_id": eid, "fecha": ev_dt, "calc": calc})

                        for code, val in psqi_data["items"].items():
                            resp_batch.append((eid, code, int(val)))

                        comp_scores = {
                            "C1": int(calc["c1_calidad"]),
                            "C2": int(calc["c2_latencia"]),
                            "C3": int(calc["c3_duracion"]),
                            "C4": int(calc["c4_eficiencia"]),
                            "C5": int(calc["c5_alteraciones"]),
                            "C6": int(calc["c6_medicacion"]),
                            "C7": int(calc["c7_disfuncion"]),
                        }
                        for comp_code, comp_val in comp_scores.items():
                            comp_batch.append((eid, comp_map[comp_code], comp_val))

                    # Mediciones DTI-ALPS: 70 estudiantes con 2 resonancias, 20 con 1 sola
                    has_two_alps = idx_global <= 70
                    target_alps_specs = (
                        [(alps_dates[0], eval_hist[0]["calc"]["psqi_global"]), (alps_dates[1], eval_hist[2]["calc"]["psqi_global"])]
                        if has_two_alps
                        else [(alps_dates[1], eval_hist[2]["calc"]["psqi_global"])]
                    )

                    alps_hist_meta = []
                    proto_id = proto_ids[idx_global % len(proto_ids)]
                    for a_idx, (a_dt, ref_psqi) in enumerate(target_alps_specs):
                        # Correlacion negativa realista PSQI -> ALPS (peor sueno = menor ALPS)
                        target_alps = _clamp(1.66 - 0.032 * ref_psqi + rng.gauss(0, 0.09), 1.02, 1.88)
                        dyy_proy = round(rng.uniform(0.425, 0.485), 4)
                        dzz_asoc = round(rng.uniform(0.425, 0.485), 4)
                        ref_yz = (dyy_proy + dzz_asoc) / 2.0
                        target_x = target_alps * ref_yz
                        split = rng.uniform(-0.018, 0.018)
                        dxx_proy = round(target_x + split, 4)
                        dxx_asoc = round(target_x - split, 4)
                        alps_calc = compute_dti_alps(dxx_proy, dxx_asoc, dyy_proy, dzz_asoc)

                        cur.execute(
                            """
                            INSERT INTO glympho_oltp.medicion_dti_alps (
                                participante_id, protocolo_id, fecha_resonancia,
                                dxx_proy, dxx_asoc, dyy_proy, dzz_asoc,
                                indice_alps, es_alps_preservado, origen
                            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, 'seed')
                            RETURNING alps_id
                            """,
                            (
                                pid,
                                proto_id,
                                a_dt,
                                dxx_proy,
                                dxx_asoc,
                                dyy_proy,
                                dzz_asoc,
                                alps_calc["indice_alps"],
                                alps_calc["es_alps_preservado"],
                            ),
                        )
                        aid = int(cur.fetchone()["alps_id"])
                        alps_hist_meta.append({"alps_id": aid, "indice_alps": float(alps_calc["indice_alps"])})

                    part_trajectories.append({
                        "pid": pid,
                        "codigo": codigo,
                        "carrera": carrera_name,
                        "eval_hist": eval_hist,
                        "alps_hist": alps_hist_meta,
                    })

            if resp_batch:
                cur.executemany(
                    "INSERT INTO glympho_oltp.respuesta_psqi (evaluacion_id, numero_item, valor_respuesta) VALUES (%s, %s, %s)",
                    resp_batch,
                )
            if comp_batch:
                cur.executemany(
                    "INSERT INTO glympho_oltp.puntaje_componente_psqi (evaluacion_id, componente_id, puntaje) VALUES (%s, %s, %s)",
                    comp_batch,
                )

            # Calcular percentil 25 de ALPS de la cohorte para regla R-ALPS-P25
            all_latest_alps = sorted(t["alps_hist"][-1]["indice_alps"] for t in part_trajectories)
            p25_alps = all_latest_alps[max(0, int(len(all_latest_alps) * 0.25) - 1)]

            # 3. Disparar motor de reglas deterministas y generar auditoria Gemini inicial
            for t in part_trajectories:
                ev_last = t["eval_hist"][-1]
                ev_prev = t["eval_hist"][-2]
                c_last = ev_last["calc"]
                delta_psqi = int(c_last["psqi_global"]) - int(ev_prev["calc"]["psqi_global"])

                al_last = t["alps_hist"][-1]
                delta_alps = (
                    round(al_last["indice_alps"] - t["alps_hist"][0]["indice_alps"], 4)
                    if len(t["alps_hist"]) >= 2
                    else None
                )

                metrics = {
                    "PSQI": int(c_last["psqi_global"]),
                    "C1": int(c_last["c1_calidad"]),
                    "C2": int(c_last["c2_latencia"]),
                    "C3": int(c_last["c3_duracion"]),
                    "C4": int(c_last["c4_eficiencia"]),
                    "C5": int(c_last["c5_alteraciones"]),
                    "C6": int(c_last["c6_medicacion"]),
                    "C7": int(c_last["c7_disfuncion"]),
                    "ALPS": al_last["indice_alps"],
                    "DELTA_PSQI": delta_psqi,
                    "DELTA_ALPS": delta_alps,
                    "ALPS_P25": p25_alps,
                }
                triggered = evaluate_rules(metrics, rules)
                rec_ids = persist_recommendations(
                    cur,
                    t["pid"],
                    ev_last["evaluacion_id"],
                    al_last["alps_id"],
                    triggered,
                )

                # Auditoria IA inicial en primeros 12 participantes con reglas activas
                if rec_ids and t["pid"] <= 12:
                    summary_txt = (
                        f"Participante {t['codigo']} ({t['carrera']}): PSQI actual {metrics['PSQI']} pts "
                        f"(Delta {delta_psqi:+d}) y marcador subrogado DTI-ALPS {metrics['ALPS']:.3f}. "
                        f"Se activaron {len(triggered)} regla(s) determinista(s) de higiene del sueno."
                    )
                    cur.execute(
                        """
                        INSERT INTO glympho_oltp.interpretacion_gemini (
                            recomendacion_id, participante_id, modelo_llm, nivel_resumen,
                            estado_validacion, resumen_texto, payload_resumen_json
                        ) VALUES (%s, %s, %s, 'Individual', 'APROBADA', %s, %s::jsonb)
                        """,
                        (
                            rec_ids[0],
                            t["pid"],
                            "Sintesis Clinica Determinista v2",
                            summary_txt,
                            json.dumps(metrics),
                        ),
                    )

        conn.commit()

    etl_res = run_etl(origen="seed_cohorte", dsn=conn_dsn)
    _generate_sample_csvs()
    print("Cohorte v2 (PSQI + DTI-ALPS) sembrada con exito:", etl_res)


if __name__ == "__main__":
    seed_database()

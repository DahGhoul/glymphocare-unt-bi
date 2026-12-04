from __future__ import annotations

import csv
import io
import json
import sys
from datetime import date
from pathlib import Path
from typing import Dict, List, Optional

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, Field

ROOT_DIR = Path(__file__).resolve().parent.parent.parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from app.core.config import get_settings
from app.core.database import get_db_conn
from app.core.security import get_current_user
from app.services.rules_engine import evaluate_rules, persist_recommendations
from app.services.s3_service import upload_bytes_to_s3
from etl.psqi_calculator import compute_dti_alps, compute_psqi
from etl.run_etl import run_etl
from etl.validators import REQUIRED_ALPS_CSV_COLUMNS, validate_alps_csv_records

router = APIRouter(prefix="/api/capture", tags=["capture"])


class PsqiCapturePayload(BaseModel):
    participante_codigo: Optional[str] = None
    consentimiento_aceptado: bool = True
    fecha_evaluacion: date
    hora_acostarse: str
    minutos_latencia: int = Field(ge=0, le=360)
    hora_levantarse: str
    horas_sueno_real: float = Field(gt=0, le=24)
    psqi_items: Dict[str, int]


class AlpsCapturePayload(BaseModel):
    participante_codigo: Optional[str] = None
    fecha_resonancia: date
    pipeline: str = "FSL / TBSS + ROI manual"
    roi_descripcion: str = "ROI Esferica 5mm (Fibras Proyeccion y Asociacion)"
    param_adquisicion: str = "MRI 3T DTI · b=1000 s/mm2 · 64 direcciones"
    dxx_proy: float = Field(gt=0.05, le=3.0)
    dxx_asoc: float = Field(gt=0.05, le=3.0)
    dyy_proy: float = Field(gt=0.05, le=3.0)
    dzz_asoc: float = Field(gt=0.05, le=3.0)
    indice_reportado: Optional[float] = Field(default=None, ge=0.5, le=3.0)


def _resolve_participante(cur, user, codigo: Optional[str]) -> Dict:
    if user["rol"] == "participante":
        target_code = user.get("participante_codigo")
    else:
        target_code = codigo or user.get("participante_codigo")

    if target_code:
        cur.execute("SELECT * FROM glympho_oltp.participante WHERE codigo_anonimo = %s", (target_code,))
        row = cur.fetchone()
        if row:
            return row
    raise HTTPException(
        status_code=400 if user["rol"] in ("investigador", "admin", "analista") else 404,
        detail="Debe indicar un codigo anonimo de participante valido (ej. UNT-001).",
    )


def _eval_and_save_rules_for_participant(
    cur,
    participante_id: int,
    evaluacion_id: Optional[int],
    alps_id: Optional[int],
) -> List[Dict]:
    # Ultimas 2 evaluaciones PSQI
    cur.execute(
        """
        SELECT evaluacion_id, puntaje_global
        FROM glympho_oltp.evaluacion_psqi
        WHERE participante_id = %s
        ORDER BY fecha_evaluacion DESC
        LIMIT 2
        """,
        (participante_id,),
    )
    evs = cur.fetchall()
    psqi_val = int(evs[0]["puntaje_global"]) if evs else None
    delta_psqi = (int(evs[0]["puntaje_global"]) - int(evs[1]["puntaje_global"])) if len(evs) >= 2 else None
    ref_ev_id = evaluacion_id or (int(evs[0]["evaluacion_id"]) if evs else None)

    comp_dict: Dict[str, int] = {}
    if ref_ev_id:
        cur.execute(
            """
            SELECT c.codigo, pc.puntaje
            FROM glympho_oltp.puntaje_componente_psqi pc
            JOIN glympho_oltp.componente_psqi c ON c.componente_id = pc.componente_id
            WHERE pc.evaluacion_id = %s
            """,
            (ref_ev_id,),
        )
        comp_dict = {r["codigo"]: int(r["puntaje"]) for r in cur.fetchall()}

    # Ultimas 2 mediciones ALPS
    cur.execute(
        """
        SELECT alps_id, indice_alps
        FROM glympho_oltp.medicion_dti_alps
        WHERE participante_id = %s
        ORDER BY fecha_resonancia DESC
        LIMIT 2
        """,
        (participante_id,),
    )
    als = cur.fetchall()
    alps_val = float(als[0]["indice_alps"]) if als else None
    delta_alps = round(float(als[0]["indice_alps"]) - float(als[1]["indice_alps"]), 4) if len(als) >= 2 else None
    ref_alps_id = alps_id or (int(als[0]["alps_id"]) if als else None)

    cur.execute("SELECT PERCENTILE_CONT(0.25) WITHIN GROUP (ORDER BY indice_alps) AS p25 FROM glympho_oltp.medicion_dti_alps")
    p25_r = cur.fetchone()
    alps_p25 = float(p25_r["p25"]) if p25_r and p25_r["p25"] is not None else 1.30

    cur.execute("SELECT * FROM glympho_oltp.regla_decision WHERE activo = TRUE ORDER BY regla_id")
    rules = cur.fetchall()

    metrics = {
        "PSQI": psqi_val,
        "ALPS": alps_val,
        "DELTA_PSQI": delta_psqi,
        "DELTA_ALPS": delta_alps,
        "ALPS_P25": alps_p25,
        **comp_dict,
    }
    triggered = evaluate_rules(metrics, rules)
    persist_recommendations(cur, participante_id, ref_ev_id, ref_alps_id, triggered)
    return triggered


@router.post("/psqi")
def submit_psqi(body: PsqiCapturePayload, user=Depends(get_current_user)):
    if not body.consentimiento_aceptado:
        raise HTTPException(status_code=400, detail="El consentimiento informado es obligatorio.")
    try:
        calc = compute_psqi(
            body.hora_acostarse,
            body.minutos_latencia,
            body.hora_levantarse,
            body.horas_sueno_real,
            body.psqi_items,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    settings = get_settings()
    with get_db_conn() as conn:
        with conn.cursor() as cur:
            part = _resolve_participante(cur, user, body.participante_codigo)
            pid = int(part["participante_id"])

            cur.execute(
                """
                INSERT INTO glympho_oltp.evaluacion_psqi (
                    participante_id, fecha_evaluacion, hora_acostarse, minutos_latencia,
                    hora_levantarse, horas_sueno_real, eficiencia_habitual_pct,
                    puntaje_global, es_mal_dormidor, categoria_psqi
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (participante_id, fecha_evaluacion) DO UPDATE SET
                    hora_acostarse = EXCLUDED.hora_acostarse,
                    minutos_latencia = EXCLUDED.minutos_latencia,
                    hora_levantarse = EXCLUDED.hora_levantarse,
                    horas_sueno_real = EXCLUDED.horas_sueno_real,
                    eficiencia_habitual_pct = EXCLUDED.eficiencia_habitual_pct,
                    puntaje_global = EXCLUDED.puntaje_global,
                    es_mal_dormidor = EXCLUDED.es_mal_dormidor,
                    categoria_psqi = EXCLUDED.categoria_psqi
                RETURNING evaluacion_id
                """,
                (
                    pid,
                    body.fecha_evaluacion,
                    body.hora_acostarse,
                    body.minutos_latencia,
                    body.hora_levantarse,
                    body.horas_sueno_real,
                    calc["eficiencia_habitual_pct"],
                    calc["psqi_global"],
                    calc["es_mal_dormidor"],
                    calc["categoria_psqi"],
                ),
            )
            ev_id = int(cur.fetchone()["evaluacion_id"])

            for code, val in body.psqi_items.items():
                cur.execute(
                    """
                    INSERT INTO glympho_oltp.respuesta_psqi (evaluacion_id, numero_item, valor_respuesta)
                    VALUES (%s, %s, %s)
                    ON CONFLICT (evaluacion_id, numero_item) DO UPDATE SET valor_respuesta = EXCLUDED.valor_respuesta
                    """,
                    (ev_id, code, int(val)),
                )

            cur.execute("SELECT componente_id, codigo FROM glympho_oltp.componente_psqi")
            comp_map = {r["codigo"]: r["componente_id"] for r in cur.fetchall()}
            comp_vals = {
                "C1": int(calc["c1_calidad"]),
                "C2": int(calc["c2_latencia"]),
                "C3": int(calc["c3_duracion"]),
                "C4": int(calc["c4_eficiencia"]),
                "C5": int(calc["c5_alteraciones"]),
                "C6": int(calc["c6_medicacion"]),
                "C7": int(calc["c7_disfuncion"]),
            }
            for c_code, c_val in comp_vals.items():
                cur.execute(
                    """
                    INSERT INTO glympho_oltp.puntaje_componente_psqi (evaluacion_id, componente_id, puntaje)
                    VALUES (%s, %s, %s)
                    ON CONFLICT (evaluacion_id, componente_id) DO UPDATE SET puntaje = EXCLUDED.puntaje
                    """,
                    (ev_id, comp_map[c_code], c_val),
                )

            triggered = _eval_and_save_rules_for_participant(cur, pid, ev_id, None)
        conn.commit()

    etl_res = run_etl(origen="captura_psqi", dsn=settings.pg_dsn, participante_id=pid)
    return {
        "participante_codigo": part["codigo_anonimo"],
        "evaluacion_id": ev_id,
        "psqi": calc,
        "reglas_disparadas": triggered,
        "etl": etl_res,
    }


@router.post("/alps")
def submit_alps(body: AlpsCapturePayload, user=Depends(get_current_user)):
    try:
        calc = compute_dti_alps(
            body.dxx_proy,
            body.dxx_asoc,
            body.dyy_proy,
            body.dzz_asoc,
            indice_reportado=body.indice_reportado,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    settings = get_settings()
    with get_db_conn() as conn:
        with conn.cursor() as cur:
            part = _resolve_participante(cur, user, body.participante_codigo)
            pid = int(part["participante_id"])

            cur.execute(
                """
                INSERT INTO glympho_oltp.protocolo_dti (pipeline, roi_descripcion, param_adquisicion)
                VALUES (%s, %s, %s)
                ON CONFLICT (pipeline) DO UPDATE SET
                    roi_descripcion = EXCLUDED.roi_descripcion,
                    param_adquisicion = EXCLUDED.param_adquisicion
                RETURNING protocolo_id
                """,
                (body.pipeline.strip(), body.roi_descripcion.strip(), body.param_adquisicion.strip()),
            )
            proto_id = int(cur.fetchone()["protocolo_id"])

            cur.execute(
                """
                INSERT INTO glympho_oltp.medicion_dti_alps (
                    participante_id, protocolo_id, fecha_resonancia,
                    dxx_proy, dxx_asoc, dyy_proy, dzz_asoc,
                    indice_alps, es_alps_preservado, origen
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, 'manual')
                ON CONFLICT (participante_id, fecha_resonancia) DO UPDATE SET
                    protocolo_id = EXCLUDED.protocolo_id,
                    dxx_proy = EXCLUDED.dxx_proy,
                    dxx_asoc = EXCLUDED.dxx_asoc,
                    dyy_proy = EXCLUDED.dyy_proy,
                    dzz_asoc = EXCLUDED.dzz_asoc,
                    indice_alps = EXCLUDED.indice_alps,
                    es_alps_preservado = EXCLUDED.es_alps_preservado,
                    origen = 'manual'
                RETURNING alps_id
                """,
                (
                    pid,
                    proto_id,
                    body.fecha_resonancia,
                    body.dxx_proy,
                    body.dxx_asoc,
                    body.dyy_proy,
                    body.dzz_asoc,
                    calc["indice_alps"],
                    calc["es_alps_preservado"],
                ),
            )
            alps_id = int(cur.fetchone()["alps_id"])
            triggered = _eval_and_save_rules_for_participant(cur, pid, None, alps_id)
        conn.commit()

    etl_res = run_etl(origen="captura_alps", dsn=settings.pg_dsn, participante_id=pid)
    return {
        "participante_codigo": part["codigo_anonimo"],
        "alps_id": alps_id,
        "alps": calc,
        "reglas_disparadas": triggered,
        "etl": etl_res,
    }


@router.get("/alps-template")
def download_alps_template():
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(
        [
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
    )
    w.writerow(
        [
            "UNT-001",
            "2026-11-26",
            "FSL / TBSS + ROI manual",
            "ROI Esferica 5mm (Fibras Proyeccion y Asociacion)",
            "MRI 3T DTI · b=1000 s/mm2 · 64 direcciones",
            "0.7120",
            "0.6980",
            "0.4520",
            "0.4480",
            "1.5667",
        ]
    )
    content = ("\ufeff" + buf.getvalue()).encode("utf-8")
    return Response(
        content=content,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="plantilla_dti_alps_glymphocare.csv"'},
    )


@router.post("/alps-csv")
async def upload_alps_csv(file: UploadFile = File(...), user=Depends(get_current_user)):
    raw_bytes = await file.read()
    try:
        text = raw_bytes.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = raw_bytes.decode("latin-1")

    reader = csv.DictReader(io.StringIO(text))
    if not reader.fieldnames:
        raise HTTPException(status_code=400, detail="CSV vacio o sin encabezados.")

    cols = {c.strip() for c in reader.fieldnames}
    missing = [c for c in REQUIRED_ALPS_CSV_COLUMNS if c not in cols]
    if missing:
        raise HTTPException(status_code=400, detail=f"Faltan columnas requeridas DTI-ALPS: {', '.join(missing)}")

    raw_rows = [dict(r) for r in reader]
    valid_rows, errors = validate_alps_csv_records(raw_rows)
    s3_key = upload_bytes_to_s3(f"csv_alps/{file.filename}", raw_bytes, "text/csv")

    inserted = 0
    touched_pids: set[int] = set()
    settings = get_settings()

    with get_db_conn() as conn:
        with conn.cursor() as cur:
            estado = "procesado" if valid_rows and not errors else ("parcial" if valid_rows else "rechazado")
            cur.execute(
                """
                INSERT INTO glympho_oltp.carga_archivo (
                    usuario_id, nombre_archivo, s3_key, registros_totales,
                    registros_validos, registros_rechazados, estado, detalle_errores
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s::jsonb)
                RETURNING id
                """,
                (user["id"], file.filename or "lote_alps.csv", s3_key, len(raw_rows), len(valid_rows), len(errors), estado, json.dumps(errors[:50])),
            )
            carga_id = int(cur.fetchone()["id"])

            cur.execute("SELECT participante_id, codigo_anonimo FROM glympho_oltp.participante")
            part_by_code = {r["codigo_anonimo"]: int(r["participante_id"]) for r in cur.fetchall()}

            for row in valid_rows:
                codigo = user.get("participante_codigo") if user["rol"] == "participante" else row["codigo_anonimo"]
                pid = part_by_code.get(codigo or "")
                if not pid:
                    errors.append(f"Participante '{row['codigo_anonimo']}' no existe en la cohorte.")
                    continue

                cur.execute(
                    """
                    INSERT INTO glympho_oltp.protocolo_dti (pipeline, roi_descripcion, param_adquisicion)
                    VALUES (%s, %s, %s)
                    ON CONFLICT (pipeline) DO UPDATE SET roi_descripcion = EXCLUDED.roi_descripcion
                    RETURNING protocolo_id
                    """,
                    (row["pipeline"], row["roi_descripcion"], row["param_adquisicion"]),
                )
                proto_id = int(cur.fetchone()["protocolo_id"])

                cur.execute(
                    """
                    INSERT INTO glympho_oltp.medicion_dti_alps (
                        participante_id, protocolo_id, fecha_resonancia,
                        dxx_proy, dxx_asoc, dyy_proy, dzz_asoc,
                        indice_alps, es_alps_preservado, origen, carga_id
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, 'csv', %s)
                    ON CONFLICT (participante_id, fecha_resonancia) DO UPDATE SET
                        protocolo_id = EXCLUDED.protocolo_id,
                        dxx_proy = EXCLUDED.dxx_proy,
                        dxx_asoc = EXCLUDED.dxx_asoc,
                        dyy_proy = EXCLUDED.dyy_proy,
                        dzz_asoc = EXCLUDED.dzz_asoc,
                        indice_alps = EXCLUDED.indice_alps,
                        es_alps_preservado = EXCLUDED.es_alps_preservado,
                        origen = 'csv',
                        carga_id = EXCLUDED.carga_id
                    RETURNING alps_id
                    """,
                    (
                        pid,
                        proto_id,
                        row["fecha_resonancia"],
                        row["dxx_proy"],
                        row["dxx_asoc"],
                        row["dyy_proy"],
                        row["dzz_asoc"],
                        row["indice_alps"],
                        row["es_alps_preservado"],
                        carga_id,
                    ),
                )
                alps_id = int(cur.fetchone()["alps_id"])
                _eval_and_save_rules_for_participant(cur, pid, None, alps_id)
                touched_pids.add(pid)
                inserted += 1

            cur.execute(
                """
                UPDATE glympho_oltp.carga_archivo
                SET registros_validos = %s, registros_rechazados = %s, detalle_errores = %s::jsonb
                WHERE id = %s
                """,
                (inserted, len(raw_rows) - inserted, json.dumps(errors[:50]), carga_id),
            )
        conn.commit()

    etl_res = run_etl(origen=f"csv_alps:{file.filename}", dsn=settings.pg_dsn) if inserted > 0 else None
    return {
        "carga_id": carga_id,
        "registros_totales": len(raw_rows),
        "registros_validos": inserted,
        "registros_rechazados": len(raw_rows) - inserted,
        "errores": errors[:25],
        "etl": etl_res,
    }

"""
Motor determinista de reglas if-then conectado a los KPIs de PSQI y DTI-ALPS.
No entrena ni utiliza modelos predictivos: aplica umbrales clinicos auditables
y persiste cada disparo en glympho_oltp.recomendacion_generada.
"""

from __future__ import annotations

import operator
from typing import Any, Dict, List, Optional

OPS = {
    ">": operator.gt,
    ">=": operator.ge,
    "<": operator.lt,
    "<=": operator.le,
}

_SEV_ORDER = {"Critica": 0, "Moderada": 1, "Informativa": 2}


def evaluate_rules(metrics: Dict[str, Any], rules: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """
    Evalua metricas de un participante o cohorte contra regla_decision.
    Claves esperadas en metrics (opcionales):
      PSQI, C1..C7, ALPS, DELTA_PSQI, DELTA_ALPS, ALPS_P25
    """
    triggered: List[Dict[str, Any]] = []
    psqi = metrics.get("PSQI")
    c2 = metrics.get("C2")
    c4 = metrics.get("C4")
    alps = metrics.get("ALPS")
    delta_psqi = metrics.get("DELTA_PSQI")
    delta_alps = metrics.get("DELTA_ALPS")
    alps_p25 = metrics.get("ALPS_P25")

    for r in rules:
        if not r.get("activo", True):
            continue

        code = str(r.get("codigo_regla", ""))
        kpi_obj = str(r.get("kpi_objetivo", ""))
        op_str = str(r.get("operador", ""))
        umbral = float(r.get("umbral_valor", 0))
        fired = False
        valor_actual: Optional[float] = None
        valor_disparo = ""

        # Reglas compuestas oficiales derivadas del Plan BI
        if code == "R-LAT" or (kpi_obj == "COMPUESTA" and "C2" in str(r.get("umbral_condicion", ""))):
            if psqi is not None and c2 is not None and float(psqi) > 5 and float(c2) >= umbral:
                fired = True
                valor_actual = float(c2)
                valor_disparo = f"PSQI={psqi} (>5) y C2={c2} (>={umbral:.0f})"
        elif code == "R-EFI" or (kpi_obj == "COMPUESTA" and "C4" in str(r.get("umbral_condicion", ""))):
            if psqi is not None and c4 is not None and float(psqi) > 5 and float(c4) >= umbral:
                fired = True
                valor_actual = float(c4)
                valor_disparo = f"PSQI={psqi} (>5) y C4={c4} (>={umbral:.0f})"
        elif code == "R-EVOL-NEG" or (kpi_obj == "COMPUESTA" and "Delta" in str(r.get("umbral_condicion", ""))):
            neg_p = delta_psqi is not None and float(delta_psqi) > 0
            neg_a = delta_alps is not None and float(delta_alps) < 0
            if neg_p or neg_a:
                fired = True
                parts = []
                if neg_p:
                    parts.append(f"Delta PSQI={float(delta_psqi):+.0f}")
                    valor_actual = float(delta_psqi)
                if neg_a:
                    parts.append(f"Delta ALPS={float(delta_alps):+.4f}")
                    if valor_actual is None:
                        valor_actual = float(delta_alps)
                valor_disparo = " | ".join(parts)
        elif code == "R-ALPS-P25" and kpi_obj == "ALPS":
            if alps is not None:
                # Si umbral_valor esta en el valor base 1.30, usar P25 real de la cohorte cuando P25 sea mas estricto o exacto;
                # si el admin edito el umbral explicitamente, respetar el umbral editado.
                if alps_p25 is not None and abs(umbral - 1.30) < 1e-4:
                    eff_threshold = float(alps_p25)
                    lbl = f"P25={eff_threshold:.4f}"
                else:
                    eff_threshold = umbral
                    lbl = f"umbral={eff_threshold:.2f}"
                if float(alps) < eff_threshold:
                    fired = True
                    valor_actual = round(float(alps), 4)
                    valor_disparo = f"ALPS={float(alps):.4f} (< {lbl})"
        else:
            # Regla simple configurable desde /admin
            raw_val = metrics.get(kpi_obj)
            op_fn = OPS.get(op_str)
            if raw_val is not None and op_fn is not None:
                fval = float(raw_val)
                if op_fn(fval, umbral):
                    fired = True
                    valor_actual = round(fval, 4)
                    valor_disparo = f"{kpi_obj}={valor_actual} ({op_str} {umbral})"

        if fired:
            triggered.append(
                {
                    "regla_id": r["regla_id"],
                    "codigo_regla": code,
                    "nombre_regla": r["nombre_regla"],
                    "kpi_objetivo": kpi_obj,
                    "valor_actual": valor_actual,
                    "valor_disparo": valor_disparo,
                    "operador": op_str,
                    "umbral": umbral,
                    "severidad": r["severidad"],
                    "es_alerta_critica": r["severidad"] == "Critica",
                    "tipo_recomendacion": r["tipo_recomendacion"],
                    "texto_recomendacion": r["texto_recomendacion"],
                    "referencia_cientifica": r.get("referencia_cientifica", ""),
                }
            )

    triggered.sort(key=lambda x: _SEV_ORDER.get(x["severidad"], 9))
    return triggered


def persist_recommendations(
    cur,
    participante_id: int,
    evaluacion_id: Optional[int],
    alps_id: Optional[int],
    triggered: List[Dict[str, Any]],
) -> List[int]:
    """Inserta recomendaciones disparadas de forma idempotente y retorna sus IDs."""
    rec_ids: List[int] = []
    for item in triggered:
        ev_ref = evaluacion_id if item["kpi_objetivo"] != "ALPS" else None
        al_ref = alps_id if (item["kpi_objetivo"] == "ALPS" or item["codigo_regla"] == "R-EVOL-NEG") else None
        if ev_ref is None and al_ref is None:
            ev_ref = evaluacion_id
            al_ref = alps_id
        cur.execute(
            """
            INSERT INTO glympho_oltp.recomendacion_generada (
                participante_id, evaluacion_id, alps_id, regla_id, es_alerta_critica, valor_disparo
            ) VALUES (%s, %s, %s, %s, %s, %s)
            ON CONFLICT (participante_id, regla_id, COALESCE(evaluacion_id, 0), COALESCE(alps_id, 0))
            DO UPDATE SET
                es_alerta_critica = EXCLUDED.es_alerta_critica,
                valor_disparo = EXCLUDED.valor_disparo,
                fecha_generacion = NOW()
            RETURNING recomendacion_id
            """,
            (
                participante_id,
                ev_ref,
                al_ref,
                item["regla_id"],
                item["es_alerta_critica"],
                item["valor_disparo"],
            ),
        )
        rec_ids.append(int(cur.fetchone()["recomendacion_id"]))
    return rec_ids


def reevaluate_all_participants(conn) -> Dict[str, Any]:
    """Re-evalua todas las reglas activas sobre la ultima medicion vigente de cada participante (en lote)."""
    with conn.cursor() as cur:
        cur.execute("SELECT * FROM glympho_oltp.regla_decision WHERE activo = TRUE ORDER BY regla_id")
        rules = cur.fetchall()

        cur.execute("SELECT PERCENTILE_CONT(0.25) WITHIN GROUP (ORDER BY indice_alps) AS p25 FROM glympho_oltp.medicion_dti_alps")
        p25_r = cur.fetchone()
        alps_p25 = float(p25_r["p25"]) if p25_r and p25_r["p25"] is not None else 1.30

        cur.execute("SELECT participante_id FROM glympho_oltp.participante ORDER BY participante_id")
        pids = [int(r["participante_id"]) for r in cur.fetchall()]

        cur.execute(
            """
            SELECT participante_id, evaluacion_id, puntaje_global
            FROM glympho_oltp.evaluacion_psqi
            ORDER BY participante_id, fecha_evaluacion DESC, evaluacion_id DESC
            """
        )
        evs_by_pid: Dict[int, List[Dict[str, Any]]] = {}
        for row in cur.fetchall():
            evs_by_pid.setdefault(int(row["participante_id"]), []).append(row)

        latest_ev_ids = [evs_by_pid[pid][0]["evaluacion_id"] for pid in pids if evs_by_pid.get(pid)]
        comps_by_ev: Dict[int, Dict[str, int]] = {}
        if latest_ev_ids:
            cur.execute(
                """
                SELECT pc.evaluacion_id, c.codigo, pc.puntaje
                FROM glympho_oltp.puntaje_componente_psqi pc
                JOIN glympho_oltp.componente_psqi c ON c.componente_id = pc.componente_id
                WHERE pc.evaluacion_id = ANY(%s)
                """,
                (latest_ev_ids,),
            )
            for row in cur.fetchall():
                comps_by_ev.setdefault(int(row["evaluacion_id"]), {})[row["codigo"]] = int(row["puntaje"])

        cur.execute(
            """
            SELECT participante_id, alps_id, indice_alps
            FROM glympho_oltp.medicion_dti_alps
            ORDER BY participante_id, fecha_resonancia DESC, alps_id DESC
            """
        )
        alps_by_pid: Dict[int, List[Dict[str, Any]]] = {}
        for row in cur.fetchall():
            alps_by_pid.setdefault(int(row["participante_id"]), []).append(row)

        # Limpiar recomendaciones antiguas para recalcular exactamente segun reglas vigentes
        cur.execute("DELETE FROM glympho_oltp.recomendacion_generada")
        cur.execute("DELETE FROM glympho_dw.hecho_recomendacion_ia")

        rows_to_insert = []
        for pid in pids:
            evs = evs_by_pid.get(pid, [])
            psqi_val = int(evs[0]["puntaje_global"]) if evs else None
            delta_psqi = (int(evs[0]["puntaje_global"]) - int(evs[1]["puntaje_global"])) if len(evs) >= 2 else None
            ev_id = int(evs[0]["evaluacion_id"]) if evs else None
            comp_dict = comps_by_ev.get(ev_id, {}) if ev_id else {}

            als = alps_by_pid.get(pid, [])
            alps_val = float(als[0]["indice_alps"]) if als else None
            delta_alps = round(float(als[0]["indice_alps"]) - float(als[1]["indice_alps"]), 4) if len(als) >= 2 else None
            alps_id = int(als[0]["alps_id"]) if als else None

            metrics = {
                "PSQI": psqi_val,
                "ALPS": alps_val,
                "DELTA_PSQI": delta_psqi,
                "DELTA_ALPS": delta_alps,
                "ALPS_P25": alps_p25,
                **comp_dict,
            }
            triggered = evaluate_rules(metrics, rules)
            for item in triggered:
                ev_ref = ev_id if item["kpi_objetivo"] != "ALPS" else None
                al_ref = alps_id if (item["kpi_objetivo"] == "ALPS" or item["codigo_regla"] == "R-EVOL-NEG") else None
                if ev_ref is None and al_ref is None:
                    ev_ref = ev_id
                    al_ref = alps_id
                rows_to_insert.append(
                    (
                        pid,
                        ev_ref,
                        al_ref,
                        item["regla_id"],
                        item["es_alerta_critica"],
                        item["valor_disparo"],
                    )
                )

        if rows_to_insert:
            cur.executemany(
                """
                INSERT INTO glympho_oltp.recomendacion_generada (
                    participante_id, evaluacion_id, alps_id, regla_id, es_alerta_critica, valor_disparo
                ) VALUES (%s, %s, %s, %s, %s, %s)
                ON CONFLICT (participante_id, regla_id, COALESCE(evaluacion_id, 0), COALESCE(alps_id, 0))
                DO UPDATE SET
                    es_alerta_critica = EXCLUDED.es_alerta_critica,
                    valor_disparo = EXCLUDED.valor_disparo,
                    fecha_generacion = NOW()
                """,
                rows_to_insert,
            )
    conn.commit()
    return {"participantes": len(pids), "reglas_activas": len(rules), "disparos": len(rows_to_insert), "alps_p25": round(alps_p25, 4)}

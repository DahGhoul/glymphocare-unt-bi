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
                ref_threshold = min(umbral, float(alps_p25)) if alps_p25 is not None else umbral
                # Dispara si cae por debajo del umbral clinico (1.30) o del P25 de cohorte
                eff_threshold = max(umbral, float(alps_p25)) if (alps_p25 is not None and float(alps_p25) < umbral) else umbral
                if float(alps) < eff_threshold:
                    fired = True
                    valor_actual = round(float(alps), 4)
                    valor_disparo = f"ALPS={float(alps):.4f} (< {eff_threshold:.2f})"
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

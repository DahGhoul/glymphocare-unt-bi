"""
Servicio de Interpretacion con IA Generativa Acotada y Auditada (RF-10, RNF-07).
Utiliza Google Gemini API unicamente para redactar lectura comprensible de KPIs
PSQI + DTI-ALPS y reglas deterministas ya calculadas (sin entrenar modelos ni
emitir diagnosticos medicos). Valida cada salida, guarda el formato estructurado
completo y lo registra en glympho_oltp.interpretacion_gemini.
"""

from __future__ import annotations

import json
import re
from typing import Any, Dict, List, Optional, Tuple

import httpx

from app.core.config import get_settings

_FORBIDDEN_PHRASES = re.compile(
    r"\b(diagnostico definitivo|diagnóstico definitivo|prescrib|receto|medicar|alzheimer confirmado|prediccion futura|predicción futura|probabilidad de desarrollar)\b",
    re.IGNORECASE,
)


def _build_local_fallback_interpretation(scope: str, payload: Dict[str, Any]) -> Dict[str, Any]:
    alerts: List[Dict[str, Any]] = payload.get("alerts", [])
    kpis = payload.get("kpis", {})

    if scope == "participant":
        cod = payload.get("codigo", "Participante")
        psqi = kpis.get("PSQI")
        alps = kpis.get("ALPS")
        d_psqi = kpis.get("DELTA_PSQI")
        d_alps = kpis.get("DELTA_ALPS")
        comps = payload.get("componentes", {})
        alt_comps = [f"{k} ({v}/3)" for k, v in comps.items() if v is not None and int(v) >= 2]
        leves = [f"{k} ({v}/3)" for k, v in comps.items() if v is not None and int(v) == 1]

        subj = (
            f"{cod} registra un PSQI global actual de {psqi}/21 pts "
            f"({'mal dormidor (> 5)' if (psqi or 0) > 5 else 'buen dormidor (<= 5)'})"
            + (
                f", con una variación longitudinal de {d_psqi:+d} pts "
                f"({'mejoría del descanso' if d_psqi < 0 else 'deterioro longitudinal' if d_psqi > 0 else 'sin cambio'})."
                if d_psqi is not None
                else "."
            )
        )
        if alt_comps:
            crit = "Componentes críticos (>= 2/3): " + ", ".join(alt_comps) + "."
        elif leves:
            crit = "Sin componentes críticos (>= 2/3); se observan puntajes leves (1/3) en " + ", ".join(leves) + "."
        else:
            crit = "Todos los componentes C1–C7 se mantienen en nivel óptimo (0/3)."

        alps_txt = (
            f"El marcador subrogado DTI-ALPS actual es {alps:.4f} "
            f"({'función glinfática preservada >= 1.30' if alps >= 1.30 else 'por debajo del rango preservado < 1.30'})"
            + (f" con ΔALPS = {d_alps:+.4f}. " if d_alps is not None else ". ")
            + "Limitación: aproxima difusividad del agua perivascular y no mide aclaramiento molecular directo."
            if alps is not None
            else "Sin medición DTI-ALPS registrada todavía."
        )
    else:
        n_part = payload.get("n_participantes", 0)
        tasa_mala = kpis.get("tasa_mala_calidad_pct")
        tasa_alps = kpis.get("tasa_alps_preservado_pct")
        brecha = kpis.get("brecha_kpi03")
        rho = kpis.get("spearman_rho")
        fac = payload.get("facultad_foco")

        subj = (
            f"En la cohorte analizada (n = {n_part} estudiantes UNT), la tasa de mala calidad del sueño (PSQI > 5) es {tasa_mala}% "
            f"y la función glinfática preservada (DTI-ALPS >= 1.30) alcanza {tasa_alps}%."
            + (f" Segmento activo: {fac}." if fac else "")
        )
        crit = payload.get("resumen_componentes") or (
            "El desglose por componentes (C1–C7) identifica latencia (C2), duración (C3), eficiencia (C4) y disfunción diurna (C7) como principales focos."
        )
        alps_txt = (
            f"La brecha glinfática entre buenos y malos dormidores (KPI-03) es {brecha}"
            + (f" (Spearman rho = {rho}). " if rho is not None else ". ")
            + "El DTI-ALPS se interpreta estrictamente como marcador subrogado no invasivo de difusividad perivascular."
            if brecha is not None
            else "La distribución DTI-ALPS concuerda con el marco de marcador subrogado no invasivo."
        )

    plan = [a["texto_recomendacion"] for a in alerts[:3] if a.get("texto_recomendacion")]
    while len(plan) < 3:
        defaults = [
            "Mantener horario fijo de acostarse y levantarse (+/- 30 min) incluso en fines de semana para estabilizar C2 (latencia) y C4 (eficiencia).",
            "Evitar exposición a pantallas luminosas 60 minutos antes de dormir y limitar cafeína vespertina después de las 14:00 h.",
            "Sostener reevaluación periódica del PSQI cada 4 semanas para verificar la estabilidad de C1–C7 y la función glinfática (DTI-ALPS).",
        ]
        cand = defaults[len(plan)]
        if cand not in plan:
            plan.append(cand)
        else:
            break

    return {
        "modelo_llm": "Síntesis Clínica Determinista",
        "estado_validacion": "APROBADA",
        "resumen_ejecutivo": subj,
        "componentes_psqi_criticos": crit,
        "lectura_dti_alps": alps_txt,
        "plan_accion": plan,
        "aviso_no_clinico": "Interpretación orientativa acotada a KPIs calculados (PSQI y marcador subrogado DTI-ALPS). No constituye diagnóstico médico ni predicción.",
    }


def validate_ai_output(parsed: Dict[str, Any], payload: Dict[str, Any]) -> Tuple[str, Optional[str]]:
    required = ("resumen_ejecutivo", "componentes_psqi_criticos", "lectura_dti_alps", "plan_accion")
    for k in required:
        if k not in parsed or not parsed[k]:
            return "RECHAZADA", f"Falta campo requerido '{k}'"

    full_text = " ".join(
        [
            str(parsed.get("resumen_ejecutivo", "")),
            str(parsed.get("componentes_psqi_criticos", "")),
            str(parsed.get("lectura_dti_alps", "")),
            " ".join(str(x) for x in parsed.get("plan_accion", [])),
        ]
    )

    if _FORBIDDEN_PHRASES.search(full_text):
        return "RECHAZADA", "Contiene lenguaje diagnostico o predictivo no permitido"

    kpis = payload.get("kpis", {})
    psqi = kpis.get("PSQI")
    if psqi is not None:
        low = full_text.lower()
        if float(psqi) > 5 and "buen dormidor" in low and "mal dormidor" not in low:
            return "RECHAZADA", "Contradice clasificacion PSQI > 5 (mal dormidor)"

    return "APROBADA", None


def _persist_interpretation(
    participante_id: Optional[int],
    recomendacion_id: Optional[int],
    facultad_id: Optional[int],
    modelo_llm: str,
    nivel_resumen: str,
    estado_validacion: str,
    result: Dict[str, Any],
    payload: Dict[str, Any],
) -> Optional[int]:
    from app.core.database import get_db_conn

    plan_str = "; ".join(str(x) for x in result.get("plan_accion", [])[:3])
    resumen_plano = (
        f"{result.get('resumen_ejecutivo', '')}\n"
        f"• Componentes PSQI: {result.get('componentes_psqi_criticos', '')}\n"
        f"• Lectura DTI-ALPS: {result.get('lectura_dti_alps', '')}\n"
        f"• Recomendaciones: {plan_str}"
    ).strip()

    stored_payload = {
        **payload,
        "structured": result,
    }

    try:
        with get_db_conn() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO glympho_oltp.interpretacion_gemini (
                        recomendacion_id, participante_id, facultad_id, modelo_llm,
                        nivel_resumen, estado_validacion, resumen_texto, payload_resumen_json
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s::jsonb)
                    RETURNING interpretacion_id
                    """,
                    (
                        recomendacion_id,
                        participante_id,
                        facultad_id,
                        modelo_llm[:80],
                        nivel_resumen,
                        estado_validacion,
                        resumen_plano,
                        json.dumps(stored_payload, default=str),
                    ),
                )
                iid = int(cur.fetchone()["interpretacion_id"])
            conn.commit()
        return iid
    except Exception:
        return None


async def generate_ai_interpretation(
    scope: str,
    payload: Dict[str, Any],
    runtime_api_key: str = "",
    participante_id: Optional[int] = None,
    recomendacion_id: Optional[int] = None,
    facultad_id: Optional[int] = None,
) -> Dict[str, Any]:
    settings = get_settings()
    api_key = (runtime_api_key or settings.gemini_api_key or "").strip()
    nivel_resumen = "Individual" if scope == "participant" else ("Por Facultad" if payload.get("facultad_foco") else "Cohorte")

    fallback = _build_local_fallback_interpretation(scope, payload)
    if not api_key:
        iid = _persist_interpretation(
            participante_id, recomendacion_id, facultad_id,
            fallback["modelo_llm"], nivel_resumen, "APROBADA", fallback, payload,
        )
        return {**fallback, "interpretacion_id": iid, "provider_used": fallback["modelo_llm"]}

    prompt = (
        "Eres un especialista en Inteligencia de Negocios aplicada a Higiene del Sueño Universitario (GlymphoCare, UNT). "
        "REGLAS ESTRICTAS:\n"
        "1. NO entrenes ni menciones modelos predictivos ni pronósticos ni emitas diagnósticos médicos ni prescribas fármacos.\n"
        "2. Interpreta EXCLUSIVAMENTE las cifras reales del JSON (PSQI componentes C1-C7, Índice DTI-ALPS como marcador subrogado no invasivo y reglas deterministas activas).\n"
        "3. Redacta en español claro, clínico-pedagógico y directo, citando puntajes reales.\n\n"
        f"Alcance: {nivel_resumen}\n"
        f"Datos JSON: {json.dumps(payload, ensure_ascii=False, default=str)}\n\n"
        "Responde UNICAMENTE con un objeto JSON válido con estas 4 claves exactas:\n"
        "1. 'resumen_ejecutivo': 2-3 oraciones contrastando PSQI actual, tendencia/delta y estado global.\n"
        "2. 'componentes_psqi_criticos': análisis específico de los componentes C1-C7 más elevados o que mejoraron/empeoraron.\n"
        "3. 'lectura_dti_alps': lectura del Índice DTI-ALPS (vs umbral preservado 1.30 y P25) aclarando que es marcador subrogado no invasivo.\n"
        "4. 'plan_accion': lista de EXACTAMENTE 3 recomendaciones concretas y prácticas de higiene del sueño y seguimiento BI adaptadas al caso."
    )

    candidate_models = []
    for m in (settings.gemini_model, "gemini-3.5-flash", "gemini-3-flash-preview", "gemini-2.5-flash-lite", "gemini-flash-latest"):
        if m and m not in candidate_models:
            candidate_models.append(m)

    body = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": 0.25, "responseMimeType": "application/json"},
    }

    last_exc: Exception | None = None
    try:
        async with httpx.AsyncClient(timeout=30.0) as client:
            for model_name in candidate_models:
                url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent?key={api_key}"
                try:
                    resp = await client.post(url, json=body)
                    if resp.status_code in (404, 429, 503):
                        last_exc = httpx.HTTPStatusError(f"HTTP {resp.status_code}", request=resp.request, response=resp)
                        continue
                    resp.raise_for_status()
                    data = resp.json()
                    text = data["candidates"][0]["content"]["parts"][0]["text"]
                    parsed = json.loads(text)

                    status_val, reject_reason = validate_ai_output(parsed, payload)
                    if status_val == "RECHAZADA":
                        _persist_interpretation(
                            participante_id, recomendacion_id, facultad_id,
                            f"Gemini ({model_name})", nivel_resumen, "RECHAZADA",
                            {**parsed, "motivo_rechazo": reject_reason}, payload,
                        )
                        out_fb = {
                            **fallback,
                            "modelo_llm": f"Respaldo Validado (post-rechazo {model_name})",
                            "provider_used": f"Respaldo Validado ({model_name} rechazado: {reject_reason})",
                        }
                        iid = _persist_interpretation(
                            participante_id, recomendacion_id, facultad_id,
                            out_fb["modelo_llm"], nivel_resumen, "APROBADA", out_fb, payload,
                        )
                        out_fb["interpretacion_id"] = iid
                        return out_fb

                    out = {
                        "modelo_llm": f"Google Gemini ({model_name})",
                        "provider_used": f"Google Gemini ({model_name})",
                        "estado_validacion": "APROBADA",
                        "resumen_ejecutivo": parsed.get("resumen_ejecutivo", ""),
                        "componentes_psqi_criticos": parsed.get("componentes_psqi_criticos", ""),
                        "lectura_dti_alps": parsed.get("lectura_dti_alps", ""),
                        "plan_accion": parsed.get("plan_accion", []) or fallback["plan_accion"],
                        "aviso_no_clinico": "Interpretación orientativa acotada y validada sobre KPIs reales (PSQI + marcador subrogado DTI-ALPS). Sin modelos predictivos ni diagnóstico médico.",
                    }
                    iid = _persist_interpretation(
                        participante_id, recomendacion_id, facultad_id,
                        model_name, nivel_resumen, "APROBADA", out, payload,
                    )
                    out["interpretacion_id"] = iid
                    return out
                except Exception as inner_exc:
                    last_exc = inner_exc
                    continue
        raise last_exc or RuntimeError("No se obtuvo respuesta de Gemini")
    except Exception as exc:
        out_fb = {
            **fallback,
            "provider_used": f"Respaldo Determinista ({type(exc).__name__})",
        }
        iid = _persist_interpretation(
            participante_id, recomendacion_id, facultad_id,
            fallback["modelo_llm"], nivel_resumen, "APROBADA", out_fb, payload,
        )
        out_fb["interpretacion_id"] = iid
        return out_fb

"""
Servicio de Interpretacion con IA Generativa Acotada y Auditada (RF-10, RNF-07).
Utiliza Google Gemini API unicamente para redactar lectura comprensible de KPIs
PSQI + DTI-ALPS y reglas deterministas ya calculadas (sin entrenar modelos ni
emitir diagnosticos medicos). Valida cada salida y la registra en
glympho_oltp.interpretacion_gemini.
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

        subj = (
            f"El participante {cod} presenta un PSQI actual de {psqi} pts "
            f"({'mal dormidor > 5' if (psqi or 0) > 5 else 'buen dormidor <= 5'})"
            + (f" con variacion longitudinal Delta PSQI = {d_psqi:+d}." if d_psqi is not None else ".")
        )
        crit = (
            "Componentes PSQI con mayor alteracion (>= 2): " + ", ".join(alt_comps) + "."
            if alt_comps
            else "Ningun componente individual del PSQI supera el umbral critico (>= 2)."
        )
        alps_txt = (
            f"El marcador subrogado DTI-ALPS registra {alps:.4f} "
            f"({'funcion preservada >= 1.30' if alps >= 1.30 else 'por debajo del rango preservado < 1.30'})"
            + (f" (Delta ALPS = {d_alps:+.4f}). " if d_alps is not None else ". ")
            + "Nota metodologica: el indice DTI-ALPS aproxima la difusividad perivascular y no mide directamente aclaramiento molecular."
            if alps is not None
            else "Sin medicion DTI-ALPS registrada aun para el participante."
        )
    else:
        n_part = payload.get("n_participantes", 0)
        tasa_mala = kpis.get("tasa_mala_calidad_pct")
        tasa_alps = kpis.get("tasa_alps_preservado_pct")
        brecha = kpis.get("brecha_kpi03")
        fac = payload.get("facultad_foco")

        subj = (
            f"Cohorte evaluada (n = {n_part} participantes): la tasa de mala calidad del sueno (PSQI > 5) es {tasa_mala}% "
            f"y la proporcion con funcion glinfatica preservada (DTI-ALPS >= 1.30) alcanza {tasa_alps}%."
            + (f" Subgrupo en analisis: {fac}." if fac else "")
        )
        crit = payload.get("resumen_componentes") or (
            "El desglose por componentes (C1-C7) permite identificar latencia, duracion y disfuncion diurna como ejes de deterioro."
        )
        alps_txt = (
            f"La brecha descriptiva de DTI-ALPS entre buenos y malos dormidores (KPI-03) es {brecha} "
            f"(marcador subrogado no invasivo de difusividad perivascular)."
            if brecha is not None
            else "El indice DTI-ALPS muestra distribucion consistente con la literatura como marcador subrogado no invasivo."
        )

    plan = [a["texto_recomendacion"] for a in alerts[:3]]
    if not plan:
        plan = [
            "Mantener horario regular de acostarse y levantarse (+/- 30 min) y desconexion de pantallas 60 min antes de dormir.",
            "Sostener seguimiento periodico mediante PSQI (cada 4 semanas) para monitorear C1-C7.",
        ]

    return {
        "modelo_llm": "Sintesis Local Basada en Reglas",
        "estado_validacion": "APROBADA",
        "resumen_ejecutivo": subj,
        "componentes_psqi_criticos": crit,
        "lectura_dti_alps": alps_txt,
        "plan_accion": plan,
        "aviso_no_clinico": "Interpretacion orientativa acotada a KPIs calculados (PSQI y marcador subrogado DTI-ALPS). No constituye diagnostico medico ni prediccion.",
    }


def validate_ai_output(parsed: Dict[str, Any], payload: Dict[str, Any]) -> Tuple[str, Optional[str]]:
    """
    Valida automaticamente que la respuesta de Gemini no contradiga las cifras reales
    ni introduzca afirmaciones diagnosticas o predictivas prohibidas.
    Retorna ("APROBADA", None) o ("RECHAZADA", motivo).
    """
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

    # Verificar consistencia de corte PSQI > 5 en modo participante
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

    resumen_plano = (
        f"{result.get('resumen_ejecutivo', '')} | "
        f"Componentes: {result.get('componentes_psqi_criticos', '')} | "
        f"DTI-ALPS: {result.get('lectura_dti_alps', '')}"
    ).strip()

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
                        json.dumps(payload, default=str),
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
        "Eres un asistente cientifico acotado para Inteligencia de Negocios en Higiene del Sueno (GlymphoCare, UNT). "
        "REGLAS ESTRICTAS:\n"
        "1. NO entrenes ni menciones predicciones futuras ni emitas diagnosticos medicos ni prescribas farmacos.\n"
        "2. Interpreta EXCLUSIVAMENTE las cifras reales provistas en el JSON (PSQI componentes C1-C7, Indice DTI-ALPS como marcador subrogado no invasivo de difusividad perivascular y las reglas deterministas disparadas).\n"
        "3. No inventes cifras ni menciones datos personales identificables.\n\n"
        f"Alcance: {nivel_resumen}\n"
        f"Datos JSON: {json.dumps(payload, ensure_ascii=False, default=str)}\n\n"
        "Responde UNICAMENTE con un JSON valido con estas 4 claves:\n"
        "1. 'resumen_ejecutivo' (2-3 oraciones claras sobre PSQI y evolucion)\n"
        "2. 'componentes_psqi_criticos' (que componente C1-C7 falla y explica el deterioro)\n"
        "3. 'lectura_dti_alps' (lectura del indice DTI-ALPS respetando que es marcador subrogado no invasivo)\n"
        "4. 'plan_accion' (lista de 3 recomendaciones practicas derivadas de las reglas activas)"
    )

    candidate_models = []
    for m in (settings.gemini_model, "gemini-3-flash-preview", "gemini-2.5-flash-lite", "gemini-flash-latest"):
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
                        iid = _persist_interpretation(
                            participante_id, recomendacion_id, facultad_id,
                            f"Respaldo Validado (post-rechazo {model_name})", nivel_resumen, "APROBADA",
                            fallback, payload,
                        )
                        return {
                            **fallback,
                            "interpretacion_id": iid,
                            "estado_validacion": "APROBADA",
                            "provider_used": f"Respaldo Validado ({model_name} rechazado: {reject_reason})",
                        }

                    out = {
                        "modelo_llm": f"Google Gemini ({model_name})",
                        "provider_used": f"Google Gemini ({model_name})",
                        "estado_validacion": "APROBADA",
                        "resumen_ejecutivo": parsed.get("resumen_ejecutivo", ""),
                        "componentes_psqi_criticos": parsed.get("componentes_psqi_criticos", ""),
                        "lectura_dti_alps": parsed.get("lectura_dti_alps", ""),
                        "plan_accion": parsed.get("plan_accion", []),
                        "aviso_no_clinico": "Interpretacion orientativa acotada y validada sobre KPIs reales (PSQI + marcador subrogado DTI-ALPS). Sin modelos predictivos ni diagnostico medico.",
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
        iid = _persist_interpretation(
            participante_id, recomendacion_id, facultad_id,
            fallback["modelo_llm"], nivel_resumen, "APROBADA", fallback, payload,
        )
        return {
            **fallback,
            "interpretacion_id": iid,
            "provider_used": f"Respaldo Local ({type(exc).__name__})",
        }

from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT_DIR = Path(__file__).resolve().parent.parent
BACKEND_DIR = ROOT_DIR / "backend"
for p in (ROOT_DIR, BACKEND_DIR):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from app.services.llm_service import validate_ai_output
from app.services.rules_engine import evaluate_rules
from etl.psqi_calculator import compute_dti_alps, compute_psqi
from etl.validators import validate_alps_csv_records


def test_psqi_buysse_scoring_good_and_poor():
    items_good = {
        "5a": 0, "5b": 0, "5c": 0, "5d": 0, "5e": 0,
        "5f": 0, "5g": 0, "5h": 0, "5i": 0, "5j": 0,
        "6": 0, "7": 0, "8": 0, "9": 0,
    }
    res_good = compute_psqi("23:00", 10, "06:45", 7.5, items_good)
    assert res_good["psqi_global"] == 0
    assert res_good["es_mal_dormidor"] is False
    assert res_good["categoria_psqi"] == "Buena calidad (0-5)"

    items_poor = {
        "5a": 2, "5b": 2, "5c": 1, "5d": 1, "5e": 1,
        "5f": 1, "5g": 2, "5h": 1, "5i": 1, "5j": 1,
        "6": 2, "7": 1, "8": 2, "9": 2,
    }
    res_poor = compute_psqi("01:00", 45, "06:30", 4.5, items_poor)
    assert res_poor["c1_calidad"] == 2
    assert res_poor["c2_latencia"] == 2
    assert res_poor["c3_duracion"] == 3
    assert res_poor["c5_alteraciones"] == 2  # sum 5b..5j = 11 -> 2
    assert res_poor["psqi_global"] > 5
    assert res_poor["es_mal_dormidor"] is True


def test_dti_alps_formula_and_consistency():
    res = compute_dti_alps(0.712, 0.698, 0.452, 0.448, indice_reportado=1.5667)
    assert res["difusividad_perivascular_x"] == pytest.approx(0.705, abs=1e-4)
    assert res["difusividad_referencia_yz"] == pytest.approx(0.45, abs=1e-4)
    assert res["indice_alps"] == pytest.approx(1.5667, abs=1e-4)
    assert res["es_alps_preservado"] is True

    with pytest.raises(ValueError):
        compute_dti_alps(0.712, 0.698, 0.452, 0.448, indice_reportado=1.99)


def test_csv_alps_validator():
    rows = [
        {
            "codigo_anonimo": "UNT-001",
            "fecha_resonancia": "2026-11-22",
            "pipeline": "FSL / TBSS + ROI manual",
            "dxx_proy": "0.7120",
            "dxx_asoc": "0.6980",
            "dyy_proy": "0.4520",
            "dzz_asoc": "0.4480",
            "indice_alps": "1.5667",
        },
        {
            "codigo_anonimo": "UNT-002",
            "fecha_resonancia": "2029-12-01",  # futura -> rechazada
            "pipeline": "FSL",
            "dxx_proy": "0.65",
            "dxx_asoc": "0.65",
            "dyy_proy": "0.45",
            "dzz_asoc": "0.45",
        },
    ]
    valid, errors = validate_alps_csv_records(rows)
    assert len(valid) == 1
    assert len(errors) == 1


def test_rules_engine_and_llm_validator():
    fake_rules = [
        {
            "regla_id": 1, "codigo_regla": "R-LAT", "nombre_regla": "Latencia",
            "umbral_condicion": "PSQI > 5 y C2 >= 2", "kpi_objetivo": "COMPUESTA",
            "operador": "COMPUESTA", "umbral_valor": 2.0, "severidad": "Moderada",
            "tipo_recomendacion": "Higiene", "texto_recomendacion": "Horario fijo.",
            "activo": True,
        },
        {
            "regla_id": 5, "codigo_regla": "R-ALPS-P25", "nombre_regla": "ALPS bajo",
            "umbral_condicion": "ALPS < 1.30", "kpi_objetivo": "ALPS",
            "operador": "<", "umbral_valor": 1.30, "severidad": "Critica",
            "tipo_recomendacion": "Seguimiento", "texto_recomendacion": "Reevaluar en 6m.",
            "activo": True,
        },
    ]
    triggered = evaluate_rules({"PSQI": 9, "C2": 2, "ALPS": 1.18, "ALPS_P25": 1.24}, fake_rules)
    codes = {t["codigo_regla"] for t in triggered}
    assert codes == {"R-LAT", "R-ALPS-P25"}

    ok_status, _ = validate_ai_output(
        {
            "resumen_ejecutivo": "El participante presenta mala calidad (PSQI 9).",
            "componentes_psqi_criticos": "C2 latencia en 2/3.",
            "lectura_dti_alps": "DTI-ALPS en 1.18 como marcador subrogado.",
            "plan_accion": ["Mantener horario fijo"],
        },
        {"kpis": {"PSQI": 9}},
    )
    assert ok_status == "APROBADA"

    bad_status, _ = validate_ai_output(
        {
            "resumen_ejecutivo": "Es buen dormidor y se emite diagnostico definitivo de insomnio.",
            "componentes_psqi_criticos": "Ninguno",
            "lectura_dti_alps": "Normal",
            "plan_accion": ["Nada"],
        },
        {"kpis": {"PSQI": 12}},
    )
    assert bad_status == "RECHAZADA"

"""Validadores de calidad de datos para mediciones DTI-ALPS cargadas por CSV (RETL-02)."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any, Dict, List, Tuple

from etl.psqi_calculator import compute_dti_alps


REQUIRED_ALPS_CSV_COLUMNS = [
    "codigo_anonimo",
    "fecha_resonancia",
    "pipeline",
    "dxx_proy",
    "dxx_asoc",
    "dyy_proy",
    "dzz_asoc",
]


def validate_dti_alps_row(row: Dict[str, Any], row_index: int) -> Tuple[bool, Dict[str, Any] | None, str | None]:
    """
    Valida coherencia matematica y rangos fisiologicos de una medicion DTI-ALPS:
    - Fecha ISO valida (YYYY-MM-DD), no futura
    - Difusividades positivas (0.05..3.0 x10^-3 mm^2/s)
    - Coherencia de indice_alps = media(Dxx_proy, Dxx_asoc) / media(Dyy_proy, Dzz_asoc)
    """
    try:
        codigo = str(row.get("codigo_anonimo") or row.get("codigo_participante") or "").strip()
        if not codigo:
            return False, None, f"Fila {row_index}: falta 'codigo_anonimo'."

        raw_fecha = str(row.get("fecha_resonancia") or row.get("fecha") or "").strip()
        if not raw_fecha:
            return False, None, f"Fila {row_index}: falta 'fecha_resonancia'."
        parsed_fecha = datetime.strptime(raw_fecha[:10], "%Y-%m-%d").date()
        if parsed_fecha > date.today():
            return False, None, f"Fila {row_index}: fecha futura no permitida ({raw_fecha})."

        pipeline = str(row.get("pipeline") or "FSL / TBSS + ROI manual").strip()
        dxx_proy = float(row["dxx_proy"])
        dxx_asoc = float(row["dxx_asoc"])
        dyy_proy = float(row["dyy_proy"])
        dzz_asoc = float(row["dzz_asoc"])

        raw_rep = row.get("indice_alps")
        indice_rep = float(raw_rep) if raw_rep not in (None, "", "null") else None
    except (KeyError, TypeError, ValueError) as exc:
        return False, None, f"Fila {row_index}: error de formato o columna faltante ({exc})."

    for name, val in (
        ("dxx_proy", dxx_proy),
        ("dxx_asoc", dxx_asoc),
        ("dyy_proy", dyy_proy),
        ("dzz_asoc", dzz_asoc),
    ):
        if val <= 0.05 or val > 3.0:
            return False, None, f"Fila {row_index}: {name} ({val}) fuera de rango fisiologico (0.05..3.0)."

    try:
        calc = compute_dti_alps(dxx_proy, dxx_asoc, dyy_proy, dzz_asoc, indice_reportado=indice_rep)
    except ValueError as exc:
        return False, None, f"Fila {row_index}: {exc}"

    clean = {
        "codigo_anonimo": codigo,
        "fecha_resonancia": parsed_fecha,
        "pipeline": pipeline,
        "roi_descripcion": str(row.get("roi_descripcion") or "ROI Esferica 5mm (Proyeccion/Asociacion)").strip(),
        "param_adquisicion": str(row.get("param_adquisicion") or "MRI 3T DTI · b=1000 s/mm2").strip(),
        "dxx_proy": round(dxx_proy, 4),
        "dxx_asoc": round(dxx_asoc, 4),
        "dyy_proy": round(dyy_proy, 4),
        "dzz_asoc": round(dzz_asoc, 4),
        "indice_alps": calc["indice_alps"],
        "es_alps_preservado": calc["es_alps_preservado"],
    }
    return True, clean, None


def validate_alps_csv_records(rows: List[Dict[str, Any]]) -> Tuple[List[Dict[str, Any]], List[str]]:
    """Valida lote de filas CSV de mediciones DTI-ALPS deduplicando por (codigo_anonimo, fecha_resonancia)."""
    valid: List[Dict[str, Any]] = []
    errors: List[str] = []
    seen_keys = set()

    for idx, row in enumerate(rows, start=2):
        ok, clean, err = validate_dti_alps_row(row, idx)
        if not ok or clean is None:
            if err:
                errors.append(err)
            continue
        dedup_key = (clean["codigo_anonimo"], clean["fecha_resonancia"])
        if dedup_key in seen_keys:
            errors.append(f"Fila {idx}: registro duplicado ({clean['codigo_anonimo']} / {clean['fecha_resonancia']}) ignorado.")
            continue
        seen_keys.add(dedup_key)
        valid.append(clean)

    return valid, errors

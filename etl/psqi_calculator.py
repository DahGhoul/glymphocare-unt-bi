"""Algoritmos clinicos validados para PSQI (Buysse et al., 1989) e Indice DTI-ALPS (Taoka et al., 2017)."""

from __future__ import annotations

from datetime import time
from typing import Dict, Optional


def parse_time(val: str | time) -> time:
    if isinstance(val, time):
        return val
    parts = str(val).strip().split(":")
    return time(int(parts[0]), int(parts[1]))


def compute_hours_in_bed(bedtime: str | time, waketime: str | time) -> float:
    """Calcula horas en cama manejando cruce de medianoche (ej. 23:30 -> 06:30 = 7.0 h)."""
    bt = parse_time(bedtime)
    wt = parse_time(waketime)
    bt_min = bt.hour * 60 + bt.minute
    wt_min = wt.hour * 60 + wt.minute
    diff_min = wt_min - bt_min
    if diff_min <= 0:
        diff_min += 24 * 60
    return round(diff_min / 60.0, 4)


def _recode_sum_0_to_6(total: int) -> int:
    if total == 0:
        return 0
    if total <= 2:
        return 1
    if total <= 4:
        return 2
    return 3


def classify_psqi_category(psqi_global: int) -> str:
    """Clasificacion gradual en 4 categorias alineada al corte dicotomico > 5 de Buysse et al. (1989)."""
    if psqi_global <= 5:
        return "Buena calidad (0-5)"
    if psqi_global <= 10:
        return "Mala calidad leve/moderada (6-10)"
    if psqi_global <= 15:
        return "Bastante mala (11-15)"
    return "Mala calidad severa (16-21)"


def compute_psqi(
    hora_acostarse: str | time,
    minutos_latencia: int,
    hora_levantarse: str | time,
    horas_sueno_real: float,
    items: Dict[str, int],
) -> Dict[str, object]:
    """
    Calcula los 7 componentes (C1-C7) y el puntaje global PSQI (0-21) segun Buysse et al. (1989).
    items debe contener: '5a'..'5j', '6', '7', '8', '9' con valores enteros 0..3.
    """
    required = ["5a", "5b", "5c", "5d", "5e", "5f", "5g", "5h", "5i", "5j", "6", "7", "8", "9"]
    for key in required:
        if key not in items:
            raise ValueError(f"Falta el item PSQI '{key}'")
        val = int(items[key])
        if val < 0 or val > 3:
            raise ValueError(f"Item PSQI '{key}' fuera de rango (0-3): {val}")

    # C1: Calidad subjetiva del sueno (item 6 directo)
    c1 = int(items["6"])

    # C2: Latencia del sueno (minutos_latencia recodificado + item 5a)
    if minutos_latencia <= 15:
        lat_score = 0
    elif minutos_latencia <= 30:
        lat_score = 1
    elif minutos_latencia <= 60:
        lat_score = 2
    else:
        lat_score = 3
    c2 = _recode_sum_0_to_6(lat_score + int(items["5a"]))

    # C3: Duracion del sueno (>7h=0, 6-7h=1, 5-6h=2, <5h=3)
    if horas_sueno_real > 7.0:
        c3 = 0
    elif horas_sueno_real >= 6.0:
        c3 = 1
    elif horas_sueno_real >= 5.0:
        c3 = 2
    else:
        c3 = 3

    # C4: Eficiencia habitual del sueno
    tib_hours = compute_hours_in_bed(hora_acostarse, hora_levantarse)
    eff_pct = (horas_sueno_real / tib_hours) * 100.0 if tib_hours > 0 else 0.0
    if eff_pct >= 85.0:
        c4 = 0
    elif eff_pct >= 75.0:
        c4 = 1
    elif eff_pct >= 65.0:
        c4 = 2
    else:
        c4 = 3

    # C5: Alteraciones del sueno (suma oficial 5b..5j segun Buysse et al., 1989)
    c5_sum = sum(int(items[f"5{ch}"]) for ch in "bcdefghij")
    if c5_sum == 0:
        c5 = 0
    elif c5_sum <= 9:
        c5 = 1
    elif c5_sum <= 18:
        c5 = 2
    else:
        c5 = 3

    # C6: Uso de medicacion para dormir (item 7 directo)
    c6 = int(items["7"])

    # C7: Disfuncion diurna (items 8 + 9)
    c7 = _recode_sum_0_to_6(int(items["8"]) + int(items["9"]))

    psqi_global = c1 + c2 + c3 + c4 + c5 + c6 + c7
    es_mal = psqi_global > 5
    clasificacion = "Mal dormidor" if es_mal else "Buen dormidor"
    categoria = classify_psqi_category(psqi_global)

    return {
        "c1_calidad": c1,
        "c2_latencia": c2,
        "c3_duracion": c3,
        "c4_eficiencia": c4,
        "c5_alteraciones": c5,
        "c6_medicacion": c6,
        "c7_disfuncion": c7,
        "psqi_global": psqi_global,
        "es_mal_dormidor": es_mal,
        "clasificacion_psqi": clasificacion,
        "categoria_psqi": categoria,
        "eficiencia_habitual_pct": round(min(100.0, max(0.0, eff_pct)), 2),
        "horas_en_cama": tib_hours,
    }


def classify_alps(indice_alps: float) -> str:
    if indice_alps >= 1.30:
        return "Preservada (>= 1.30)"
    if indice_alps >= 1.10:
        return "Reducida / Limitrofe (1.10-1.29)"
    return "Minima / Deterioro (< 1.10)"


def compute_dti_alps(
    dxx_proy: float,
    dxx_asoc: float,
    dyy_proy: float,
    dzz_asoc: float,
    indice_reportado: Optional[float] = None,
) -> Dict[str, object]:
    """
    Calcula y verifica el Indice DTI-ALPS (Taoka et al., 2017):
      Indice ALPS = media(D_xx_proy, D_xx_asoc) / media(D_yy_proy, D_zz_asoc)
    Marcador subrogado no invasivo de difusividad del agua perivascular (escala de razon continua).
    """
    vals = [float(dxx_proy), float(dxx_asoc), float(dyy_proy), float(dzz_asoc)]
    if any(v <= 0 for v in vals):
        raise ValueError("Todas las difusividades DTI (Dxx, Dyy, Dzz) deben ser positivas (> 0).")

    dif_x = (vals[0] + vals[1]) / 2.0
    dif_yz = (vals[2] + vals[3]) / 2.0
    indice = round(dif_x / dif_yz, 4)

    if indice < 0.5 or indice > 3.0:
        raise ValueError(f"Indice DTI-ALPS calculado ({indice}) fuera de rango fisiologico esperado (0.5-3.0).")

    if indice_reportado is not None:
        rep = float(indice_reportado)
        if abs(rep - indice) > 0.02:
            raise ValueError(
                f"Inconsistencia matematica DTI-ALPS: indice reportado ({rep:.4f}) difiere del cociente calculado ({indice:.4f})."
            )

    preservado = indice >= 1.30
    return {
        "difusividad_perivascular_x": round(dif_x, 4),
        "difusividad_referencia_yz": round(dif_yz, 4),
        "indice_alps": indice,
        "es_alps_preservado": preservado,
        "clasificacion_alps": classify_alps(indice),
    }

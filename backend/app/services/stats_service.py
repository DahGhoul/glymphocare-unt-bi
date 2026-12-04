"""
Servicio estadistico descriptivo y de asociacion (PSQI vs. DTI-ALPS).
No realiza entrenamiento ni prediccion de machine learning.
"""

from __future__ import annotations

import math
from typing import Any, Dict, List

import numpy as np
from scipy import stats


def _clean_float(val: float, digits: int = 4) -> float | None:
    if val is None or math.isnan(val) or math.isinf(val):
        return None
    return round(float(val), digits)


def compute_psqi_alps_association(psqi_vals: List[float], alps_vals: List[float]) -> Dict[str, Any]:
    """
    Calcula asociacion descriptiva PSQI vs. DTI-ALPS (Spearman rho, Pearson r,
    regresion lineal de referencia, brecha KPI-03 y d de Cohen).
    """
    n = min(len(psqi_vals), len(alps_vals))
    if n < 4 or np.std(psqi_vals[:n]) == 0 or np.std(alps_vals[:n]) == 0:
        return {
            "n": n,
            "spearman_rho": None,
            "spearman_p": None,
            "pearson_r": None,
            "pearson_p": None,
            "slope": None,
            "intercept": None,
            "cohens_d": None,
            "alps_p25": round(float(np.percentile(alps_vals, 25)), 4) if alps_vals else 1.30,
        }

    x = np.array(psqi_vals[:n], dtype=float)
    y = np.array(alps_vals[:n], dtype=float)

    rho, rho_p = stats.spearmanr(x, y)
    pr, pp = stats.pearsonr(x, y)
    lin = stats.linregress(x, y)

    good = y[x <= 5]
    poor = y[x > 5]
    cohens_d = None
    if len(good) >= 2 and len(poor) >= 2:
        v1 = float(np.var(good, ddof=1))
        v2 = float(np.var(poor, ddof=1))
        pooled = math.sqrt(((len(good) - 1) * v1 + (len(poor) - 1) * v2) / max(1, len(good) + len(poor) - 2))
        if pooled > 0:
            cohens_d = round((float(np.mean(good)) - float(np.mean(poor))) / pooled, 3)

    p25 = round(float(np.percentile(y, 25)), 4)

    return {
        "n": int(n),
        "spearman_rho": _clean_float(float(rho), 4),
        "spearman_p": _clean_float(float(rho_p), 5),
        "pearson_r": _clean_float(float(pr), 4),
        "pearson_p": _clean_float(float(pp), 5),
        "slope": _clean_float(float(lin.slope), 4),
        "intercept": _clean_float(float(lin.intercept), 4),
        "cohens_d": cohens_d,
        "alps_p25": p25,
    }


def boxplot_stats(values: List[float]) -> List[float]:
    """Retorna [min, q1, median, q3, max] para ECharts boxplot."""
    if not values:
        return [0.0, 0.0, 0.0, 0.0, 0.0]
    arr = np.array(values, dtype=float)
    q1, med, q3 = np.percentile(arr, [25, 50, 75])
    return [
        round(float(np.min(arr)), 3),
        round(float(q1), 3),
        round(float(med), 3),
        round(float(q3), 3),
        round(float(np.max(arr)), 3),
    ]

from __future__ import annotations

import sys
from pathlib import Path

from fastapi.testclient import TestClient

ROOT_DIR = Path(__file__).resolve().parent.parent
BACKEND_DIR = ROOT_DIR / "backend"
for p in (ROOT_DIR, BACKEND_DIR):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from app.main import app

client = TestClient(app)


def _login(email: str, password: str = "Glympho2026!") -> str:
    resp = client.post("/api/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200, resp.text
    return resp.json()["access_token"]


def test_health_and_v2_dashboards():
    h = client.get("/api/health")
    assert h.status_code == 200
    hd = h.json()
    assert hd["participantes"] >= 90
    assert hd["evaluaciones_psqi"] >= 270
    assert hd["mediciones_alps"] >= 160

    tok = _login("analista@glymphocare.edu.pe")
    headers = {"Authorization": f"Bearer {tok}"}

    ex = client.get("/api/dashboard/executive", headers=headers)
    assert ex.status_code == 200
    kpis = ex.json()["kpis"]
    for key in ("kpi_01", "kpi_02", "kpi_03", "kpi_04", "kpi_05"):
        assert key in kpis
    assert len(ex.json().get("insights", [])) >= 3

    psqi = client.get("/api/dashboard/psqi", headers=headers)
    assert psqi.status_code == 200
    assert len(psqi.json()["components_breakdown"]) == 7

    alps = client.get("/api/dashboard/alps", headers=headers)
    assert alps.status_code == 200
    assert len(alps.json()["scatter_points"]) >= 80
    assert alps.json()["stats"]["spearman_rho"] is not None

    ver = client.post(
        "/api/dashboard/verify-alps",
        json={"dxx_proy": 0.72, "dxx_asoc": 0.70, "dyy_proy": 0.45, "dzz_asoc": 0.45},
        headers=headers,
    )
    assert ver.status_code == 200
    assert ver.json()["es_alps_preservado"] is True


def test_participant_rbac_and_reports_sql():
    part_tok = _login("estudiante@glymphocare.edu.pe")
    p_headers = {"Authorization": f"Bearer {part_tok}"}

    own = client.get("/api/dashboard/participants/UNT-001", headers=p_headers)
    assert own.status_code == 200
    own_data = own.json()
    assert len(own_data.get("individual_insights", [])) >= 2
    assert own_data["alps_history"][0]["dxx_proy"] is not None
    forbidden = client.get("/api/dashboard/participants/UNT-002", headers=p_headers)
    assert forbidden.status_code == 403

    adm_tok = _login("admin@glymphocare.edu.pe")
    a_headers = {"Authorization": f"Bearer {adm_tok}"}

    rules_res = client.get("/api/admin/rules", headers=a_headers)
    assert rules_res.status_code == 200
    assert len(rules_res.json()) >= 6
    assert "disparos_activos" in rules_res.json()[0]

    for rtype in ("facultades", "evolucion", "asociacion_reglas"):
        rep = client.get(f"/api/reports/preview/{rtype}", headers=a_headers)
        assert rep.status_code == 200

    # Preset SQL + custom SELECT + blocked DROP
    sql_ok = client.post("/api/reports/sql-evidence/run", json={"query_id": "kpi01_facultades"}, headers=a_headers)
    assert sql_ok.status_code == 200
    assert sql_ok.json()["row_count"] >= 4

    sql_custom = client.post(
        "/api/reports/sql-evidence/run",
        json={"custom_sql": "SELECT COUNT(*) AS n FROM glympho_dw.dim_participante"},
        headers=a_headers,
    )
    assert sql_custom.status_code == 200
    assert sql_custom.json()["rows"][0]["n"] >= 90

    sql_block = client.post(
        "/api/reports/sql-evidence/run",
        json={"custom_sql": "DROP TABLE glympho_dw.dim_participante"},
        headers=a_headers,
    )
    assert sql_block.status_code == 400

"""
Generador oficial de entregables UNIDAD3 para el Grupo G5 (GlymphoCare v2: PSQI + DTI-ALPS)
siguiendo al milimetro las plantillas oficiales del docente:
- UNIDAD3/Documento/INFORME_FINAL_UNIDAD3_G5_GlymphoCare.docx (SOLO Word)
- UNIDAD3/Datos/* (SQL, ETL, seed, csv_dti_alps_ejemplo, backup_glymphocare_postgres.sql)
- UNIDAD3/Software/* (02_MEMORIA_DESCRIPTIVA, 03_MANUAL_DE_USUARIO, 04_CODIGO_FUENTE + zip)
  NOTA: Respeta y NO sobrescribe 01_INTEGRANTES_GlymphoCare.docx ya existente.
"""

from __future__ import annotations

import datetime as dt
import decimal
import json
import os
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
import psycopg
from psycopg.rows import dict_row
from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import parse_xml
from docx.oxml.ns import nsdecls
from docx.shared import Cm, Inches, Pt, RGBColor

GLYMPHO_ROOT = Path(__file__).resolve().parent.parent
PROJECT_ROOT = GLYMPHO_ROOT.parent
UNIDAD3 = PROJECT_ROOT / "UNIDAD3"
ASSETS_DIR = GLYMPHO_ROOT / "scripts" / "_doc_assets"
SHOTS_DIR = GLYMPHO_ROOT / "docs" / "screenshots"

if str(GLYMPHO_ROOT) not in sys.path:
    sys.path.insert(0, str(GLYMPHO_ROOT))

from etl.run_etl import get_dsn

TEAL_HEX = "0F766E"
ALT_HEX = "F8FAFC"
TEAL_RGB = RGBColor(0x0F, 0x76, 0x6E)
INK_RGB = RGBColor(0x14, 0x20, 0x2B)
MUTED_RGB = RGBColor(0x5A, 0x68, 0x77)

SOFTWARE_TITLE = (
    "GlymphoCare: Plataforma analítica de Inteligencia de Negocios para la comparación "
    "de la calidad del sueño (PSQI) y la limpieza cerebral (Índice DTI-ALPS) en estudiantes universitarios"
)

AUTHORS_FULL = [
    "Cuba Moya, Diego Joel",
    "Herrera Rodríguez, Anghela Tatiana",
    "Polonio Ramos, Franco Imanol",
    "Rivas Calderón, Zaleth Valentina",
    "Robles Romero, Ronaldo Carlos",
    "Villanueva Rosales, Estefany Lucía",
]


def _shade_cell(cell, hex_color: str) -> None:
    shading = parse_xml(f'<w:shd {nsdecls("w")} w:fill="{hex_color}"/>')
    cell._tc.get_or_add_tcPr().append(shading)


def _add_page_number_to_run(run) -> None:
    fldChar1 = parse_xml(r'<w:fldChar %s w:fldCharType="begin"/>' % nsdecls("w"))
    instrText = parse_xml(r'<w:instrText %s xml:space="preserve"> PAGE </w:instrText>' % nsdecls("w"))
    fldChar2 = parse_xml(r'<w:fldChar %s w:fldCharType="separate"/>' % nsdecls("w"))
    fldChar3 = parse_xml(r'<w:fldChar %s w:fldCharType="end"/>' % nsdecls("w"))
    run._r.append(fldChar1)
    run._r.append(instrText)
    run._r.append(fldChar2)
    run._r.append(fldChar3)


def _configure_unt_header_footer(doc: Document, first_page_blank: bool = True) -> None:
    sec = doc.sections[0]
    sec.top_margin = Cm(1.9)
    sec.bottom_margin = Cm(1.8)
    sec.left_margin = Cm(2.2)
    sec.right_margin = Cm(2.2)
    sec.different_first_page_header_footer = first_page_blank

    normal = doc.styles["Normal"]
    normal.font.name = "Calibri"
    normal.font.size = Pt(10.5)
    normal.font.color.rgb = INK_RGB

    crest = ASSETS_DIR / "escudo_unt.png"
    hdr = sec.header
    hp = hdr.paragraphs[0]
    hp.alignment = WD_ALIGN_PARAGRAPH.LEFT
    if crest.exists():
        hp.add_run().add_picture(str(crest), width=Cm(1.45))

    ftr = sec.footer
    fp = ftr.paragraphs[0]
    fp.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    r = fp.add_run()
    r.font.size = Pt(9.5)
    r.font.color.rgb = MUTED_RGB
    _add_page_number_to_run(r)


def _h1(doc: Document, text: str) -> None:
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(10)
    p.paragraph_format.space_after = Pt(4)
    r = p.add_run(text)
    r.bold = True
    r.font.size = Pt(13)
    r.font.color.rgb = TEAL_RGB


def _h2(doc: Document, text: str) -> None:
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(7)
    p.paragraph_format.space_after = Pt(3)
    r = p.add_run(text)
    r.bold = True
    r.font.size = Pt(11.5)
    r.font.color.rgb = INK_RGB


def _p(doc: Document, text: str, bold_prefix: str = "", space_after: int = 5) -> None:
    p = doc.add_paragraph()
    p.paragraph_format.space_after = Pt(space_after)
    if bold_prefix:
        rb = p.add_run(bold_prefix)
        rb.bold = True
    p.add_run(text)


def _add_table(doc: Document, headers: list[str], rows: list[list[str]]) -> None:
    tbl = doc.add_table(rows=1 + len(rows), cols=len(headers))
    tbl.style = "Table Grid"
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    for c_idx, h in enumerate(headers):
        cell = tbl.rows[0].cells[c_idx]
        _shade_cell(cell, TEAL_HEX)
        p = cell.paragraphs[0]
        r = p.add_run(h)
        r.bold = True
        r.font.size = Pt(9.2)
        r.font.color.rgb = RGBColor(255, 255, 255)
    for r_idx, row in enumerate(rows, start=1):
        for c_idx, val in enumerate(row):
            cell = tbl.rows[r_idx].cells[c_idx]
            if r_idx % 2 == 0:
                _shade_cell(cell, ALT_HEX)
            p = cell.paragraphs[0]
            r = p.add_run(str(val))
            r.font.size = Pt(8.8)
    doc.add_paragraph().paragraph_format.space_after = Pt(3)


def _render_code_card(code_text: str, out_path: Path, header_label: str = "Python / FastAPI") -> None:
    lines = code_text.strip().splitlines()[:28]
    n_lines = max(6, len(lines))
    fig_h = max(2.2, 0.21 * n_lines + 0.45)
    fig, ax = plt.subplots(figsize=(8.6, fig_h), dpi=200)
    fig.patch.set_facecolor("#1E1E2E")
    ax.set_facecolor("#1E1E2E")
    ax.set_xlim(0, 10)
    ax.set_ylim(0, n_lines + 1.4)
    ax.axis("off")

    ax.text(0.15, n_lines + 0.85, header_label, color="#94A3B8", fontsize=8.0, family="monospace", fontweight="bold")
    ax.plot([0.1, 9.9], [n_lines + 0.55, n_lines + 0.55], color="#313244", lw=0.8)

    for idx, line in enumerate(lines):
        y = n_lines - idx - 0.1
        clean_line = line[:106]
        color = "#CDD6F4"
        stripped = clean_line.lstrip()
        if stripped.startswith("#") or stripped.startswith("//") or stripped.startswith("--"):
            color = "#6C7086"
        elif any(stripped.startswith(k) for k in ("def ", "async def ", "class ", "export ", "const ", "function ", "@router", "SELECT", "WITH", "INSERT")):
            color = "#89B4FA"
        elif "return " in clean_line or "raise " in clean_line:
            color = "#CBA6F7"
        ax.text(0.15, y, f"{idx+1:02d}  {clean_line}", color=color, fontsize=7.5, family="monospace", va="center")

    plt.tight_layout(pad=0.25)
    plt.savefig(out_path, dpi=200, facecolor="#1E1E2E")
    plt.close()


def _fetch_live_stats() -> dict:
    dsn = get_dsn()
    with psycopg.connect(dsn, row_factory=dict_row) as conn:
        with conn.cursor() as cur:
            cur.execute("""
                SELECT
                    COUNT(DISTINCT dp.participante_key) AS n_part,
                    COUNT(DISTINCT h.evaluacion_id_oltp) AS n_psqi,
                    ROUND(AVG(h.puntaje_global_psqi)::numeric, 2) AS psqi_prom,
                    ROUND(SUM(h.indicador_mal_dormidor)*100.0/NULLIF(SUM(h.cantidad_evaluaciones_psqi),0), 1) AS kpi01_mala,
                    ROUND(SUM(h.indicador_evolucion_favorable_psqi)*100.0/NULLIF(COUNT(h.indicador_evolucion_favorable_psqi),0), 1) AS kpi02_psqi
                FROM glympho_dw.dim_participante dp
                JOIN glympho_dw.hecho_evaluacion_psqi h ON h.participante_key = dp.participante_key
            """)
            s_psqi = cur.fetchone()

            cur.execute("""
                SELECT
                    COUNT(*) AS n_alps,
                    ROUND(AVG(indice_dti_alps)::numeric, 4) AS alps_prom,
                    ROUND(SUM(indicador_alps_preservado)*100.0/NULLIF(SUM(cantidad_mediciones_alps),0), 1) AS kpi04_pres,
                    ROUND(SUM(indicador_evolucion_favorable_alps)*100.0/NULLIF(COUNT(indicador_evolucion_favorable_alps),0), 1) AS kpi02_alps
                FROM glympho_dw.hecho_limpieza_cerebral_alps
            """)
            s_alps = cur.fetchone()

            cur.execute("""
                WITH ult_p AS (
                    SELECT DISTINCT ON (h.participante_key) h.participante_key, h.puntaje_global_psqi, h.indicador_mal_dormidor
                    FROM glympho_dw.hecho_evaluacion_psqi h
                    JOIN glympho_dw.dim_tiempo dt ON dt.tiempo_key = h.tiempo_key
                    ORDER BY h.participante_key, dt.fecha DESC
                ),
                ult_a AS (
                    SELECT DISTINCT ON (a.participante_key) a.participante_key, a.indice_dti_alps
                    FROM glympho_dw.hecho_limpieza_cerebral_alps a
                    JOIN glympho_dw.dim_tiempo dt ON dt.tiempo_key = a.tiempo_key
                    ORDER BY a.participante_key, dt.fecha DESC
                )
                SELECT
                    ROUND(AVG(ua.indice_dti_alps) FILTER (WHERE up.indicador_mal_dormidor = 0)::numeric, 4) AS alps_buenos,
                    ROUND(AVG(ua.indice_dti_alps) FILTER (WHERE up.indicador_mal_dormidor = 1)::numeric, 4) AS alps_malos,
                    ROUND((AVG(ua.indice_dti_alps) FILTER (WHERE up.indicador_mal_dormidor = 0)
                         - AVG(ua.indice_dti_alps) FILTER (WHERE up.indicador_mal_dormidor = 1))::numeric, 4) AS brecha_kpi03,
                    ROUND(CORR(up.puntaje_global_psqi, ua.indice_dti_alps)::numeric, 4) AS pearson_r
                FROM ult_p up JOIN ult_a ua ON ua.participante_key = up.participante_key
            """)
            s_kpi03 = cur.fetchone()

            cur.execute("""
                SELECT
                    SUM(cantidad_recomendaciones) AS n_recs,
                    SUM(cantidad_alertas_criticas) AS n_crit,
                    ROUND(SUM(cantidad_alertas_criticas)*100.0/NULLIF(SUM(cantidad_recomendaciones),0), 1) AS kpi05_crit,
                    SUM(cantidad_interpretaciones_validadas) AS n_ia_ok
                FROM glympho_dw.hecho_recomendacion_ia
            """)
            s_rec = cur.fetchone()

            cur.execute("""
                SELECT dp.facultad,
                    SUM(h.cantidad_evaluaciones_psqi) AS evals,
                    SUM(CASE WHEN h.indicador_mal_dormidor = 0 THEN 1 ELSE 0 END) AS buenos,
                    SUM(CASE WHEN h.indicador_mal_dormidor = 1 THEN 1 ELSE 0 END) AS malos,
                    ROUND(SUM(h.indicador_mal_dormidor)*100.0/NULLIF(SUM(h.cantidad_evaluaciones_psqi),0), 1) AS pct_mala
                FROM glympho_dw.hecho_evaluacion_psqi h
                JOIN glympho_dw.dim_participante dp ON dp.participante_key = h.participante_key
                GROUP BY dp.facultad ORDER BY pct_mala DESC
            """)
            fac_rows = cur.fetchall()

            cur.execute("""
                SELECT dcat.categoria_psqi, dcat.orden,
                       COUNT(*) AS n,
                       ROUND(AVG(a.indice_dti_alps)::numeric, 4) AS alps_prom
                FROM glympho_dw.hecho_evaluacion_psqi h
                JOIN glympho_dw.dim_categoria_psqi dcat ON dcat.categoria_psqi_key = h.categoria_psqi_key
                JOIN glympho_dw.hecho_limpieza_cerebral_alps a ON a.participante_key = h.participante_key
                GROUP BY dcat.categoria_psqi, dcat.orden
                ORDER BY dcat.orden
            """)
            cat_alps = cur.fetchall()

    return {
        "psqi": s_psqi,
        "alps": s_alps,
        "kpi03": s_kpi03,
        "rec": s_rec,
        "fac_rows": fac_rows,
        "cat_alps": cat_alps,
    }


def _generate_diagrams_and_charts(stats: dict) -> None:
    ASSETS_DIR.mkdir(parents=True, exist_ok=True)

    # 1. Arquitectura v2 (AWS + FastAPI + Reglas + Gemini Acotado)
    fig, ax = plt.subplots(figsize=(10.2, 4.7), dpi=220)
    ax.set_xlim(0, 10.2)
    ax.set_ylim(0, 4.7)
    ax.axis("off")

    def node(x, y, w, h, title, sub, bg="#FFFFFF", border="#0F766E", title_c="#0F766E"):
        ax.add_patch(mpatches.FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.06", ec=border, fc=bg, lw=1.4))
        ax.text(x + w / 2, y + h * 0.65, title, color=title_c, fontsize=9.0, fontweight="bold", ha="center", va="center")
        ax.text(x + w / 2, y + h * 0.28, sub, color="#334155", fontsize=7.5, ha="center", va="center")

    node(0.25, 2.65, 2.15, 1.35, "Frontend SPA", "React 19 + TypeScript\nApache ECharts (7 vistas)", bg="#F8FAFC", border="#0F766E")
    node(3.05, 2.65, 2.25, 1.35, "Backend FastAPI", "Motor Reglas Deterministas\nSciPy (Spearman) + PDF/CSV", bg="#F8FAFC", border="#0F766E")
    node(6.05, 3.10, 2.15, 1.00, "ETL Idempotente", "PSQI (C1-C7) + DTI-ALPS\nDeltas Δ NULL-safe", bg="#EEF2FF", border="#3B4990", title_c="#3B4990")
    node(6.05, 1.45, 3.85, 1.20, "Amazon RDS (PostgreSQL 16)", "glympho_oltp (13 tablas de dominio)\nglympho_dw (4 hechos estrella · 17 medidas)", bg="#ECFDF5", border="#0F766E")
    node(3.05, 0.45, 2.25, 1.20, "Google Gemini Auditado", "gemini-3.5-flash\nValidador anti-predicción (sin ML)", bg="#EEF2FF", border="#3B4990", title_c="#3B4990")
    node(0.25, 0.45, 2.15, 1.20, "AWS S3 / Evidencia SQL", "Auditoría SQL READ-ONLY\nRespaldos CSV/PDF", bg="#FFFBEB", border="#B45309", title_c="#B45309")

    for x1, y1, x2, y2 in [
        (2.40, 3.32, 3.05, 3.32),
        (5.30, 3.55, 6.05, 3.55),
        (5.30, 2.85, 6.05, 2.20),
        (7.10, 3.10, 7.10, 2.65),
        (4.18, 2.65, 4.18, 1.65),
        (2.40, 1.05, 3.05, 2.80),
    ]:
        ax.annotate("", xy=(x2, y2), xytext=(x1, y1), arrowprops=dict(arrowstyle="->", color="#475569", lw=1.3))

    plt.title("Arquitectura Tecnológica v2 en AWS (PSQI + DTI-ALPS) — GlymphoCare G5", fontsize=10.8, fontweight="bold", color="#14202B", pad=6)
    plt.tight_layout()
    plt.savefig(ASSETS_DIR / "arch_glymphocare.png", dpi=220)
    plt.close()

    # 2. Diagrama del Modelo Dimensional (4 Estrellas + 7 Dimensiones)
    fig, ax = plt.subplots(figsize=(10.5, 5.8), dpi=220)
    ax.set_xlim(0, 10.5)
    ax.set_ylim(0, 6.2)
    ax.axis("off")

    def draw_box(x, y, w, h, title, lines, header_col="#0F766E"):
        ax.add_patch(mpatches.FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.04", ec="#94A3B8", fc="#FFFFFF", lw=1.1))
        ax.add_patch(mpatches.FancyBboxPatch((x, y + h - 0.36), w, 0.36, boxstyle="round,pad=0.04", ec=header_col, fc=header_col, lw=1))
        ax.text(x + w / 2, y + h - 0.18, title, color="white", fontsize=8.0, fontweight="bold", ha="center", va="center")
        ax.text(x + 0.10, y + h - 0.45, "\n".join(lines), color="#14202B", fontsize=6.9, va="top", family="monospace")

    # Dimensiones izquierda y derecha
    draw_box(0.2, 4.4, 2.3, 1.45, "dim_tiempo", ["tiempo_key PK", "fecha, dia_semana", "mes, semestre, anio"], "#475569")
    draw_box(0.2, 2.4, 2.3, 1.65, "dim_participante", ["participante_key PK", "codigo_anonimo", "sexo, edad, ciclo", "carrera, facultad"], "#475569")
    draw_box(0.2, 0.4, 2.3, 1.50, "dim_categoria_psqi", ["categoria_psqi_key PK", "Buen/Mal dormidor", "4 niveles (0-21)"], "#475569")

    draw_box(8.0, 4.5, 2.3, 1.35, "dim_componente_psqi", ["componente_psqi_key", "C1..C7, dominio"], "#475569")
    draw_box(8.0, 2.8, 2.3, 1.35, "dim_neuroimagen_roi", ["neuroimagen_roi_key", "pipeline, ROI, param"], "#475569")
    draw_box(8.0, 0.4, 2.3, 2.00, "dim_regla / dim_ia", ["regla_decision_key", "codigo, severidad", "estado_validacion", "modelo_llm, nivel"], "#475569")

    # 4 Hechos en el centro
    draw_box(3.05, 4.15, 2.25, 1.70, "hecho_evaluacion_psqi", ["puntaje_global_psqi", "indicador_mal_dormidor", "cantidad_evaluaciones", "delta_psqi_individual", "evol_favorable_psqi"], "#0F766E")
    draw_box(5.50, 4.15, 2.25, 1.70, "hecho_detalle_comp", ["puntaje_comp (0-3)", "indicador_comp_alt", "(grano C1..C7)"], "#0F766E")
    draw_box(3.05, 0.45, 2.25, 2.35, "hecho_limpieza_alps", ["dif_perivascular_x", "dif_referencia_yz", "indice_dti_alps", "ind_alps_preservado", "cantidad_mediciones", "delta_alps_individual", "evol_favorable_alps"], "#3B4990")
    draw_box(5.50, 0.45, 2.25, 1.90, "hecho_recomendacion_ia", ["cant_recomendaciones", "cant_alertas_criticas", "cant_ia_validadas"], "#B45309")

    for (x1, y1, x2, y2) in [
        (2.50, 5.10, 3.05, 5.10), (2.50, 3.40, 3.05, 4.50), (2.50, 1.15, 3.05, 4.25),
        (2.50, 3.10, 3.05, 1.80), (2.50, 4.70, 5.50, 4.70), (2.50, 3.25, 5.50, 1.50),
        (8.00, 5.10, 7.75, 5.10), (8.00, 3.40, 5.30, 1.80), (8.00, 1.25, 7.75, 1.25),
    ]:
        ax.plot([x1, x2], [y1, y2], color="#64748B", lw=0.9, ls="--")

    plt.title("Modelo Dimensional en 4 Esquemas Estrella (7 Dimensiones · 17 Medidas) — glympho_dw", fontsize=10.5, fontweight="bold", color="#14202B", pad=8)
    plt.tight_layout()
    plt.savefig(ASSETS_DIR / "star_datamart.png", dpi=220)
    plt.close()

    # 3. Grafico por Facultad con etiquetas directas
    facs = [r["facultad"].replace(" y Ciencias de la Comunicación", "") for r in stats["fac_rows"]]
    buenos = [int(r["buenos"]) for r in stats["fac_rows"]]
    malos = [int(r["malos"]) for r in stats["fac_rows"]]
    fig, ax = plt.subplots(figsize=(7.6, 3.8), dpi=220)
    x = range(len(facs))
    b1 = ax.bar(x, buenos, width=0.35, label="Buen dormidor (PSQI <= 5)", color="#0F766E")
    b2 = ax.bar([i + 0.36 for i in x], malos, width=0.35, label="Mal dormidor (PSQI > 5)", color="#B45309")
    ax.bar_label(b1, padding=2, fontsize=8.0, fontweight="bold", color="#0F766E")
    ax.bar_label(b2, padding=2, fontsize=8.0, fontweight="bold", color="#B45309")
    ax.set_xticks([i + 0.18 for i in x])
    ax.set_xticklabels(facs, fontsize=9)
    ax.set_ylim(0, max(buenos + malos + [10]) * 1.18)
    ax.set_ylabel("Evaluaciones PSQI")
    ax.set_title("KPI-01 · Clasificación de Calidad del Sueño por Facultad UNT", fontsize=10.2, fontweight="bold")
    ax.legend(frameon=False, fontsize=8.5)
    plt.tight_layout()
    plt.savefig(ASSETS_DIR / "chart_cohorte_psqi.png", dpi=220)
    plt.close()

    # 4. Grafico ALPS por Categoria PSQI con etiquetas directas
    cats = [r["categoria_psqi"] for r in stats["cat_alps"]]
    alps_vals = [float(r["alps_prom"]) for r in stats["cat_alps"]]
    fig, ax = plt.subplots(figsize=(7.6, 3.8), dpi=220)
    bars_a = ax.bar(cats, alps_vals, width=0.45, color=["#0F766E" if v >= 1.30 else "#B45309" for v in alps_vals])
    ax.bar_label(bars_a, fmt="%.3f", padding=3, fontsize=8.5, fontweight="bold", color="#14202B")
    ax.axhline(1.30, color="#3B4990", ls="--", lw=1.2, label="Umbral preservado (>= 1.30)")
    ax.set_ylim(1.0, 1.80)
    ax.set_ylabel("Índice DTI-ALPS Promedio")
    ax.set_title("KPI-03 / KPI-04 · Índice DTI-ALPS según Categoría PSQI", fontsize=10.2, fontweight="bold")
    ax.tick_params(axis="x", labelsize=8.2)
    ax.legend(frameon=False, fontsize=8.5)
    plt.tight_layout()
    plt.savefig(ASSETS_DIR / "chart_psqi_alps.png", dpi=220)
    plt.close()


SCREEN_SPECS = [
    {
        "group": "A) PANTALLA DE LOGIN Y REGISTRO",
        "title": "Pantalla de inicio de sesión y registro anonimizado",
        "page": 3,
        "fig": "Figura 01",
        "shot": "01_login.png",
        "user_desc": (
            "Presenta la identidad institucional de GlymphoCare (Universidad Nacional de Trujillo) y permite ingresar "
            "mediante credenciales o acceso rápido de demostración por rol (Admin BI, Analista, Investigador o "
            "Participante), así como registrar nuevos estudiantes en la cohorte (incluyendo Facultad de Educación, "
            "Ingeniería, Ciencias de la Salud y Ciencias Económicas) con aceptación obligatoria de consentimiento informado."
        ),
        "code_file": GLYMPHO_ROOT / "backend" / "app" / "routers" / "auth.py",
        "code_anchor": "def login(",
        "code_lines": 28,
        "code_desc": (
            "Se muestra el endpoint POST /api/auth/login que verifica el hash bcrypt contra glympho_oltp.usuario, "
            "asocia el código anonimizado participante_codigo (UNT-XXX) y emite el token JWT."
        ),
    },
    {
        "group": "B) USUARIOS CON ROL \"PARTICIPANTE\"",
        "title": "Pantalla de Evolución Individual Longitudinal (KPI-02) e IA",
        "page": 4,
        "fig": "Figura 02",
        "shot": "05_participante_ia.png",
        "user_desc": (
            "Muestra el seguimiento individual del estudiante anonimizado: filtros rápidos (Todos, alertas críticas, "
            "empeoraron ΔPSQI > 0), PSQI actual, ΔPSQI, Índice DTI-ALPS actual y ΔALPS. Incluye gráfico dual etiquetado, "
            "comparativa de los 7 componentes C1–C7 con etiquetas directas, Hallazgos Individuales Automáticos BI, "
            "reglas deterministas (o tarjeta preventiva R-OPT para perfiles óptimos), interpretación estructurada "
            "con Google Gemini (gemini-3.5-flash) en 4 bloques y tablas completas de mediciones PSQI C1–C7 y MRI-DTI."
        ),
        "code_file": GLYMPHO_ROOT / "backend" / "app" / "services" / "llm_service.py",
        "code_anchor": "def validate_ai_output(",
        "code_lines": 28,
        "code_desc": (
            "Se muestra la función validate_ai_output que garantiza que las interpretaciones de Google Gemini no "
            "emitan diagnósticos ni predicciones prohibidas ni contradigan las cifras calculadas antes de aprobarlas."
        ),
    },
    {
        "group": None,
        "title": "Pantalla de Captura PSQI Digital (19 ítems)",
        "page": 5,
        "fig": "Figura 03",
        "shot": "06_captura_psqi.png",
        "user_desc": (
            "Digitaliza los 19 ítems autoevaluados del Índice de Calidad del Sueño de Pittsburgh (Buysse et al., 1989) "
            "con vista previa en tiempo real de los 7 componentes C1–C7, eficiencia del sueño y categoría gradual. "
            "Al enviar, el backend persiste en OLTP, evalúa las reglas deterministas y actualiza el Data Mart vía ETL."
        ),
        "code_file": GLYMPHO_ROOT / "etl" / "psqi_calculator.py",
        "code_anchor": "def compute_psqi(",
        "code_lines": 30,
        "code_desc": (
            "Se muestra la implementación oficial de Buysse et al. (1989) que recodifica C1–C7, suma el puntaje global "
            "(0–21) y genera la bandera uniforme es_mal_dormidor = (psqi_global > 5)."
        ),
    },
    {
        "group": None,
        "title": "Pantalla de Registro DTI-ALPS (MRI-DTI)",
        "page": 6,
        "fig": "Figura 04",
        "shot": "07_captura_alps.png",
        "user_desc": (
            "Permite registrar mediciones de neuroimagen MRI-DTI seleccionando el pipeline (FSL / TBSS o alps "
            "automatizado), la región de interés (ROI) y las difusividades Dxx_proy, Dxx_asoc, Dyy_proy y Dzz_asoc, "
            "mostrando en vivo el cálculo verificado del Índice DTI-ALPS y su umbral de función preservada (>= 1.30)."
        ),
        "code_file": GLYMPHO_ROOT / "etl" / "psqi_calculator.py",
        "code_anchor": "def compute_dti_alps(",
        "code_lines": 28,
        "code_desc": (
            "Se muestra compute_dti_alps, que calcula media(Dxx_proy, Dxx_asoc) / media(Dyy_proy, Dzz_asoc), "
            "valida consistencia matemática y clasifica la función glinfática preservada (>= 1.30)."
        ),
    },
    {
        "group": None,
        "title": "Pantalla de Carga Masiva CSV DTI-ALPS",
        "page": 7,
        "fig": "Figura 05",
        "shot": "08_captura_csv.png",
        "user_desc": (
            "Habilita la descarga de la plantilla CSV oficial de DTI-ALPS y la carga por lote desde pipelines de "
            "procesamiento de neuroimagen. El validador ETL verifica rangos fisiológicos de difusividades y rechaza "
            "inconsistencias matemáticas o fechas futuras antes de actualizar hecho_limpieza_cerebral_alps."
        ),
        "code_file": GLYMPHO_ROOT / "etl" / "validators.py",
        "code_anchor": "def validate_dti_alps_row(",
        "code_lines": 30,
        "code_desc": (
            "Se muestra validate_dti_alps_row (RETL-02), responsable de validar formato ISO, rangos de difusividades "
            "DTI y consistencia algebraica del cociente DTI-ALPS en cada fila del CSV."
        ),
    },
    {
        "group": "C) USUARIOS CON ROL \"ANALISTA / INVESTIGADOR\"",
        "title": "Pantalla de Dashboard Ejecutivo (5 KPIs e IA)",
        "page": 8,
        "fig": "Figura 06",
        "shot": "02_dashboard_ejecutivo.png",
        "user_desc": (
            "Presenta los 5 KPIs oficiales de Inteligencia de Negocios con sus semáforos (KPI-01 Mala Calidad PSQI, "
            "KPI-02 Evolución Favorable, KPI-03 Brecha Glinfática, KPI-04 ALPS Preservado y KPI-05 Alertas Críticas), "
            "segmentación por fecha/día/facultad/escuela/pipeline, comparativa por facultad y tendencia longitudinal "
            "con etiquetas directas, Hallazgos Automáticos BI (Insights) e Interpretación Acotada con Gemini."
        ),
        "code_file": GLYMPHO_ROOT / "backend" / "app" / "routers" / "dashboard.py",
        "code_anchor": "def compute_executive_payload(",
        "code_lines": 30,
        "code_desc": (
            "Se muestra compute_executive_payload, que consulta directamente las 4 tablas de hechos en glympho_dw "
            "aplicando segmentación dimensional sin productos cartesianos ni entrenamiento predictivo."
        ),
    },
    {
        "group": None,
        "title": "Pantalla de Calidad del Sueño y Desglose PSQI (C1–C7)",
        "page": 9,
        "fig": "Figura 07",
        "shot": "03_calidad_psqi.png",
        "user_desc": (
            "Desagrega la escala ordinal del PSQI en sus 4 categorías graduales, el gráfico Radar de los 7 "
            "componentes C1–C7 (junto con su porcentaje de alteración >= 2), el Boxplot comparativo entre facultades "
            "y el Top 10 de estudiantes con mayor deterioro señalando exactamente qué componentes fallan."
        ),
        "code_file": GLYMPHO_ROOT / "backend" / "app" / "routers" / "dashboard.py",
        "code_anchor": "def subjective_psqi_dashboard(",
        "code_lines": 30,
        "code_desc": (
            "Se muestra el endpoint /api/dashboard/psqi que lee hecho_detalle_componente_psqi en su grano puro C1–C7 "
            "evitando duplicar totales globales y calculando las distribuciones por facultad."
        ),
    },
    {
        "group": None,
        "title": "Pantalla de Limpieza Cerebral (DTI-ALPS) y Verificador",
        "page": 10,
        "fig": "Figura 08",
        "shot": "04_limpieza_cerebral.png",
        "user_desc": (
            "Declara explícitamente la limitación conceptual del DTI-ALPS como marcador subrogado no invasivo y "
            "muestra el cruce drill-across 1 a 1 PSQI vs. DTI-ALPS con correlación de Spearman rho, brecha KPI-03, "
            "d de Cohen, percentil P25, desempeño por pipeline DTI y el Verificador Matemático de la fórmula DTI-ALPS."
        ),
        "code_file": GLYMPHO_ROOT / "backend" / "app" / "services" / "stats_service.py",
        "code_anchor": "def compute_psqi_alps_association(",
        "code_lines": 30,
        "code_desc": (
            "Se muestra la función estadística descriptiva en SciPy que calcula Spearman rho, Pearson r, d de Cohen "
            "y percentil P25 de referencia sobre los pares emparejados 1 a 1 PSQI–ALPS."
        ),
    },
    {
        "group": None,
        "title": "Pantalla de Reportes Oficiales y Exportación PDF/CSV",
        "page": 11,
        "fig": "Figura 09",
        "shot": "09_reportes_oficiales.png",
        "user_desc": (
            "Agrupa los 3 reportes tabulares oficiales del nuevo modelo BI: 1) Comparativa por Facultad y Escuela "
            "(KPI-01 y KPI-04), 2) Evolución Individual Longitudinal NULL-safe (KPI-02) y 3) Auditoría de Reglas "
            "e IA (KPI-05), todos exportables a PDF institucional (ReportLab) y CSV con historial persistente."
        ),
        "code_file": GLYMPHO_ROOT / "backend" / "app" / "services" / "pdf_service.py",
        "code_anchor": "def export_report_pdf(",
        "code_lines": 28,
        "code_desc": (
            "Se muestra el generador ReportLab que produce reportes institucionales horizontales con subtotales, "
            "alertas fuera de umbral en rojo y notas metodológicas oficiales."
        ),
    },
    {
        "group": None,
        "title": "Pantalla de Evidencia SQL en Vivo contra Amazon RDS",
        "page": 12,
        "fig": "Figura 10",
        "shot": "10_evidencia_sql.png",
        "user_desc": (
            "Pestaña 4 del módulo de Reportes que permite seleccionar cualquiera de las 6 consultas SQL oficiales "
            "(KPI-01..KPI-05 y C1–C7) o escribir consultas SELECT personalizadas en modo solo lectura para demostrar "
            "en vivo la veracidad del Data Mart estrella en Amazon RDS con medición de latencia en milisegundos."
        ),
        "code_file": GLYMPHO_ROOT / "backend" / "app" / "routers" / "reports.py",
        "code_anchor": "def run_sql_evidence(",
        "code_lines": 28,
        "code_desc": (
            "Se muestra POST /api/reports/sql-evidence/run con validación estricta de lectura (_validate_readonly_sql "
            "y SET LOCAL TRANSACTION READ ONLY) ejecutando consultas en vivo sobre Amazon RDS."
        ),
    },
    {
        "group": "D) USUARIOS CON ROL \"ADMINISTRADOR\"",
        "title": "Pantalla de Reglas Deterministas, Auditoría IA y ETL",
        "page": 13,
        "fig": "Figura 11",
        "shot": "11_admin_etl.png",
        "user_desc": (
            "Exclusiva para el rol 'admin'. Permite editar inline umbrales/severidad/recomendaciones en regla_decision "
            "(incluyendo R-ALPS-P25 dinámico según percentil P25 de cohorte), ver conteo de disparos activos, "
            "re-evaluar en lote toda la cohorte, auditar interpretacion_gemini, ejecutar ETL y gestionar roles RBAC."
        ),
        "code_file": GLYMPHO_ROOT / "backend" / "app" / "routers" / "admin.py",
        "code_anchor": "def create_rule(",
        "code_lines": 28,
        "code_desc": (
            "Se muestra el endpoint administrativo protegido por RBAC para crear reglas dinámicas en regla_decision "
            "sin necesidad de modificar el código fuente."
        ),
    },
]


def _extract_snippet(fpath: Path, anchor: str, max_lines: int) -> str:
    lines = fpath.read_text(encoding="utf-8").splitlines()
    start = 0
    for i, l in enumerate(lines):
        if anchor in l:
            start = max(0, i - 1)
            break
    return "\n".join(lines[start : start + max_lines])


def _add_index_entry(doc: Document, text: str, page_num: int, is_group: bool = False) -> None:
    p = doc.add_paragraph()
    p.paragraph_format.space_after = Pt(2.5 if is_group else 1.5)
    p.paragraph_format.space_before = Pt(6 if is_group else 0)
    dots = "." * max(4, 74 - len(text))
    r1 = p.add_run(f"{text} {dots} {page_num:02d}")
    r1.bold = is_group
    r1.font.size = Pt(10.5 if is_group else 10)
    r1.font.name = "Calibri"


def build_memoria_descriptiva_doc() -> None:
    sw_dir = UNIDAD3 / "Software"
    sw_dir.mkdir(parents=True, exist_ok=True)
    d = Document()
    _configure_unt_header_footer(d, first_page_blank=False)

    t1 = d.add_paragraph()
    t1.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = t1.add_run("MEMORIA DESCRIPTIVA")
    r.bold = True
    r.font.size = Pt(14)

    t2 = d.add_paragraph()
    t2.alignment = WD_ALIGN_PARAGRAPH.CENTER
    t2.paragraph_format.space_after = Pt(12)
    r2 = t2.add_run(SOFTWARE_TITLE)
    r2.font.size = Pt(12)

    tbl = d.add_table(rows=1, cols=1)
    tbl.style = "Table Grid"
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    cell = tbl.rows[0].cells[0]

    def add_c_p(txt: str, bold_prefix: str = "", bold_all: bool = False, space: int = 5):
        p = cell.add_paragraph()
        p.paragraph_format.space_after = Pt(space)
        if bold_prefix:
            rb = p.add_run(bold_prefix)
            rb.bold = True
        run = p.add_run(txt)
        run.bold = bold_all
        return p

    cell.paragraphs[0].text = ""
    r_head = cell.paragraphs[0].add_run("TÍTULO DEL SOFTWARE: " + SOFTWARE_TITLE)
    r_head.bold = True
    r_head.font.size = Pt(10.5)

    add_c_p("1. Problema que resuelve:", bold_all=True, space=4)
    add_c_p(
        "En estudiantes universitarios es frecuente presentar mala calidad del sueño, horarios irregulares y "
        "deterioro específico en latencia o disfunción diurna. Aunque la evidencia neurocientífica demuestra la "
        "relación entre la calidad subjetiva del sueño (PSQI) y la función glinfática medida mediante el Índice "
        "DTI-ALPS (Xie et al., 2013; Taoka et al., 2017), las herramientas tradicionales carecen de desglose "
        "psicométrico C1–C7, seguimiento longitudinal individual o trazabilidad determinista sin recurrir a modelos "
        "predictivos especulativos."
    )
    add_c_p(
        "GlymphoCare resuelve esta brecha operando como variable interviniente tecnológica (Plataforma BI en AWS): "
        "digitaliza el PSQI (Variable Independiente), integra mediciones verificadas del marcador subrogado "
        "DTI-ALPS (Variable Dependiente), calcula los 5 KPIs oficiales mediante SQL puro y ejecuta un motor "
        "de reglas deterministas complementado con Google Gemini acotado y auditado."
    )

    add_c_p("2. Funcionalidad (Para qué sirve)", bold_all=True, space=4)
    for mod, desc in [
        ("A) Autenticación RBAC y Registro Anonimizado: ", "4 roles (Participante, Investigador, Analista, Admin) con códigos UNT-XXX y consentimiento informado."),
        ("B) Digitalización PSQI y Carga DTI-ALPS (FSL / alps): ", "Captura de los 19 ítems PSQI con cálculo C1–C7 en FastAPI, registro individual DTI-ALPS con verificación matemática del cociente y carga masiva CSV."),
        ("C) Data Mart en 4 Esquemas Estrella (17 Medidas × 7 Dimensiones): ", "Hecho_Evaluacion_PSQI, Hecho_Detalle_Componente_PSQI, Hecho_Limpieza_Cerebral_ALPS y Hecho_Recomendacion_IA con deltas longitudinales NULL-safe."),
        ("D) Tableros BI en Apache ECharts (Cero Power BI): ", "5 KPIs con semáforos, comparativa entre facultades, radar C1–C7, dispersión PSQI vs. DTI-ALPS (Spearman rho) y evolución longitudinal individual."),
        ("E) Motor Determinista y Gemini Auditado: ", "Reglas if–then configurables desde la base de datos e interpretaciones en lenguaje natural validadas y persistidas en interpretacion_gemini."),
        ("F) Reportes PDF/CSV y Evidencia SQL en Amazon RDS: ", "3 reportes oficiales exportables y consola SQL READ-ONLY en vivo."),
    ]:
        add_c_p(desc, bold_prefix=mod, space=3)

    add_c_p("3. Arquitectura del Software", bold_all=True, space=4)
    for sub, desc in [
        ("A) Lenguajes: ", "Python 3.13 (FastAPI, ETL, SciPy, ReportLab), TypeScript / React 19 (SPA + Apache ECharts) y PostgreSQL 16."),
        ("B) Base de Datos en AWS: ", "Amazon RDS for PostgreSQL 16 (us-east-2) alojando glympho_oltp (13 tablas de dominio) y glympho_dw (4 hechos estrella y 7 dimensiones)."),
        ("C) IA Acotada: ", "Google Gemini API (gemini-3.5-flash con respaldo automático) y validador anti-predicción."),
    ]:
        add_c_p(desc, bold_prefix=sub, space=3)

    p_img = cell.add_paragraph()
    p_img.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_img.add_run().add_picture(str(ASSETS_DIR / "arch_glymphocare.png"), width=Inches(5.8))

    d.save(sw_dir / "02_MEMORIA_DESCRIPTIVA_GlymphoCare.docx")


def build_manual_usuario_doc() -> None:
    sw_dir = UNIDAD3 / "Software"
    d = Document()
    _configure_unt_header_footer(d, first_page_blank=True)

    p_sp = d.add_paragraph()
    p_sp.paragraph_format.space_before = Pt(140)
    p_sp.alignment = WD_ALIGN_PARAGRAPH.CENTER
    rt = p_sp.add_run(SOFTWARE_TITLE)
    rt.font.size = Pt(14.5)

    p_mu = d.add_paragraph()
    p_mu.paragraph_format.space_before = Pt(28)
    p_mu.alignment = WD_ALIGN_PARAGRAPH.CENTER
    rm = p_mu.add_run("MANUAL DE USUARIO (v2 · PSQI + DTI-ALPS)")
    rm.bold = True
    rm.font.size = Pt(15)
    d.add_page_break()

    p_idx = d.add_paragraph()
    p_idx.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_idx.paragraph_format.space_after = Pt(10)
    ri = p_idx.add_run("ÍNDICE GENERAL")
    ri.bold = True
    ri.font.size = Pt(13)
    _p(d, "Contenido", space_after=6)

    group_starts = {
        "A) PANTALLA DE LOGIN Y REGISTRO": 3,
        "B) USUARIOS CON ROL \"PARTICIPANTE\"": 4,
        "C) USUARIOS CON ROL \"ANALISTA / INVESTIGADOR\"": 8,
        "D) USUARIOS CON ROL \"ADMINISTRADOR\"": 13,
    }
    for spec in SCREEN_SPECS:
        if spec["group"]:
            _add_index_entry(d, spec["group"], group_starts[spec["group"]], is_group=True)
        _add_index_entry(d, spec["title"], spec["page"], is_group=False)

    for spec in SCREEN_SPECS:
        d.add_page_break()
        if spec["group"]:
            _h1(d, spec["group"])
        _h2(d, spec["title"])
        _p(d, spec["user_desc"], space_after=6)

        pf = d.add_paragraph()
        pf.paragraph_format.space_after = Pt(2)
        rf1 = pf.add_run(spec["fig"])
        rf1.bold = True
        rf1.font.size = Pt(10)

        pfc = d.add_paragraph()
        pfc.paragraph_format.space_after = Pt(6)
        rfc = pfc.add_run(spec["title"])
        rfc.italic = True
        rfc.font.size = Pt(10)

        pi = d.add_paragraph()
        pi.alignment = WD_ALIGN_PARAGRAPH.CENTER
        pi.add_run().add_picture(str(SHOTS_DIR / spec["shot"]), width=Inches(6.2))

    d.save(sw_dir / "03_MANUAL_DE_USUARIO_GlymphoCare.docx")


def build_codigo_fuente_doc() -> None:
    sw_dir = UNIDAD3 / "Software"
    d = Document()
    _configure_unt_header_footer(d, first_page_blank=True)

    p_sp = d.add_paragraph()
    p_sp.paragraph_format.space_before = Pt(140)
    p_sp.alignment = WD_ALIGN_PARAGRAPH.CENTER
    rt = p_sp.add_run("CODIGO FUENTE")
    rt.bold = True
    rt.font.size = Pt(16)

    p_sub = d.add_paragraph()
    p_sub.paragraph_format.space_before = Pt(24)
    p_sub.alignment = WD_ALIGN_PARAGRAPH.CENTER
    rs = p_sub.add_run(SOFTWARE_TITLE)
    rs.font.size = Pt(13.5)
    d.add_page_break()

    p_idx = d.add_paragraph()
    p_idx.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_idx.paragraph_format.space_after = Pt(10)
    ri = p_idx.add_run("CONTENIDO GENERAL")
    ri.bold = True
    ri.font.size = Pt(13)

    group_starts = {
        "A) PANTALLA DE LOGIN Y REGISTRO": 3,
        "B) USUARIOS CON ROL \"PARTICIPANTE\"": 4,
        "C) USUARIOS CON ROL \"ANALISTA / INVESTIGADOR\"": 8,
        "D) USUARIOS CON ROL \"ADMINISTRADOR\"": 13,
    }
    for spec in SCREEN_SPECS:
        if spec["group"]:
            _add_index_entry(d, spec["group"], group_starts[spec["group"]], is_group=True)
        _add_index_entry(d, spec["title"], spec["page"], is_group=False)

    for idx, spec in enumerate(SCREEN_SPECS, start=1):
        d.add_page_break()
        if spec["group"]:
            _h1(d, spec["group"])
        _h2(d, spec["title"])

        snippet = _extract_snippet(spec["code_file"], spec["code_anchor"], spec["code_lines"])
        code_img = ASSETS_DIR / f"code_{idx:02d}.png"
        rel_file = str(spec["code_file"].relative_to(GLYMPHO_ROOT)).replace("\\", "/")
        _render_code_card(snippet, code_img, header_label=f"{rel_file} · {spec['code_anchor'].replace('(', '')}")

        box = d.add_table(rows=2, cols=1)
        box.style = "Table Grid"
        box.alignment = WD_TABLE_ALIGNMENT.CENTER

        c_top = box.rows[0].cells[0]
        p_shot = c_top.paragraphs[0]
        p_shot.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p_shot.paragraph_format.space_after = Pt(4)
        p_shot.add_run().add_picture(str(SHOTS_DIR / spec["shot"]), width=Inches(4.3))

        p_code = c_top.add_paragraph()
        p_code.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p_code.add_run().add_picture(str(code_img), width=Inches(5.9))

        c_bot = box.rows[1].cells[0]
        p_desc = c_bot.paragraphs[0]
        r_lbl = p_desc.add_run("Descripción: ")
        r_lbl.bold = True
        r_lbl.font.size = Pt(9.5)
        r_txt = p_desc.add_run(spec["code_desc"])
        r_txt.font.size = Pt(9.5)

    d.save(sw_dir / "04_CODIGO_FUENTE_GlymphoCare.docx")


def build_main_informe(stats: dict) -> Path:
    doc = Document()
    _configure_unt_header_footer(doc, first_page_blank=True)

    def p_center(text: str, size: int, bold: bool = False, color: RGBColor = INK_RGB, space_after: int = 4):
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.space_after = Pt(space_after)
        r = p.add_run(text)
        r.font.size = Pt(size)
        r.bold = bold
        r.font.color.rgb = color

    p_center("UNIVERSIDAD NACIONAL DE TRUJILLO", 15, True, INK_RGB, 2)
    p_center("FACULTAD DE INGENIERÍA", 13, True, INK_RGB, 2)
    p_center("ESCUELA PROFESIONAL DE INGENIERÍA DE SISTEMAS", 12, True, TEAL_RGB, 22)
    p_center("INTELIGENCIA DE NEGOCIOS", 13, True, INK_RGB, 16)
    p_center(SOFTWARE_TITLE, 15.5, True, TEAL_RGB, 10)
    p_center("INFORME FINAL — UNIDAD III (PSQI + DTI-ALPS EN AWS)", 12, True, MUTED_RGB, 22)
    p_center("DOCENTE:", 11, True, INK_RGB, 2)
    p_center("Dr. Ricardo Darío Mendoza Rivera", 11, False, INK_RGB, 16)
    p_center("INTEGRANTES (GRUPO G5):", 11, True, INK_RGB, 4)
    for a in AUTHORS_FULL:
        p_center(a, 10.5, False, INK_RGB, 2)
    p_center("\nTRUJILLO – PERÚ\n2026", 11, True, INK_RGB, 4)
    doc.add_page_break()

    sp = stats["psqi"]
    sa = stats["alps"]
    sk = stats["kpi03"]
    sr = stats["rec"]

    _h1(doc, "1. Delimitación Metodológica y Corrección de Variables")
    _p(doc, f"{SOFTWARE_TITLE}.", "Título formal: ")
    _add_table(doc, ["Rol Metodológico", "Variable", "Instrumento / Tecnología", "Escala y Clasificación"], [
        ["Variable Independiente (VI)", "Calidad del Sueño", "PSQI (Buysse et al., 1989) · 19 ítems (C1–C7)", "Ordinal 0–21 · Corte > 5 (y 4 categorías graduales)"],
        ["Variable Dependiente (VD)", "Limpieza Cerebral (Glinfática)", "Índice DTI-ALPS (MRI-DTI, Taoka et al., 2017)", "Razón continua · Preservado >= 1.30 (marcador subrogado)"],
        ["Variable Interviniente", "Plataforma BI GlymphoCare", "Amazon RDS + FastAPI + Reglas + Gemini acotado", "Sin modelos predictivos ni diagnóstico médico"],
    ])

    _h1(doc, "2. Hoja de Gestión y los 5 KPIs Oficiales (SQL Demostrables)")
    _add_table(doc, ["KPI", "Nombre", "Fórmula BI (Columna en Hechos)", "Resultado Vivo (RDS)", "Semáforo"], [
        ["KPI-01", "Tasa de mala calidad del sueño", "SUM(Mal_Dormidor) / SUM(Eval_PSQI) * 100", f"{sp['kpi01_mala']}%", "Verde <=30 | Ama 31-50 | Rojo >50"],
        ["KPI-02", "Evolución individual favorable", "PSQI (Δ<0) y ALPS (Δ>0) NULL-safe", f"PSQI {sp['kpi02_psqi']}% | ALPS {sa['kpi02_alps']}%", "Verde >=70 | Ama 45-69 | Rojo <45"],
        ["KPI-03", "Brecha deterioro glinfático", "AVG(ALPS | PSQI<=5) - AVG(ALPS | PSQI>5)", f"{sk['brecha_kpi03']} (r={sk['pearson_r']})", "Verde <0.05 | Ama 0.05-0.14 | Rojo >=0.15"],
        ["KPI-04", "Función glinfática preservada", "SUM(ALPS>=1.30) / SUM(Med_ALPS) * 100", f"{sa['kpi04_pres']}% (x̄={sa['alps_prom']})", "Verde >=75 | Ama 50-74 | Rojo <50"],
        ["KPI-05", "Tasa de alertas críticas", "SUM(Criticas) / SUM(Recomendaciones) * 100", f"{sr['kpi05_crit']}% ({sr['n_crit']}/{sr['n_recs']})", "Verde <=15 | Ama 16-30 | Rojo >30"],
    ])

    _h1(doc, "3. Arquitectura AWS, OLTP (13 Tablas) y Data Mart en 4 Estrellas")
    _p(doc, "Desplegado sobre Amazon RDS for PostgreSQL 16 (us-east-2): 13 tablas transaccionales en glympho_oltp y 4 esquemas en estrella en glympho_dw (7 dimensiones y 17 medidas en grano puro).")
    doc.add_picture(str(ASSETS_DIR / "arch_glymphocare.png"), width=Inches(6.0))
    doc.add_picture(str(ASSETS_DIR / "star_datamart.png"), width=Inches(6.0))

    _h1(doc, "4. Resultados Reales de la Cohorte Universitaria UNT (Amazon RDS)")
    _p(doc, f"Cohorte integrada por {sp['n_part']} estudiantes UNT en 4 facultades (incluyendo Educación e Ingeniería), {sp['n_psqi']} evaluaciones PSQI y {sa['n_alps']} mediciones DTI-ALPS:")
    doc.add_picture(str(ASSETS_DIR / "chart_cohorte_psqi.png"), width=Inches(5.6))
    doc.add_picture(str(ASSETS_DIR / "chart_psqi_alps.png"), width=Inches(5.6))

    _h1(doc, "5. Evidencia Visual del Sistema Validado")
    for cap, img_name in [
        ("Dashboard Ejecutivo (5 KPIs, Facultades y Gemini Auditado):", "02_dashboard_ejecutivo.png"),
        ("Asociación PSQI vs. DTI-ALPS y Verificador Matemático:", "04_limpieza_cerebral.png"),
        ("Evidencia SQL en Vivo contra Amazon RDS (glympho_dw):", "10_evidencia_sql.png"),
    ]:
        _p(doc, cap, bold_prefix="• ")
        doc.add_picture(str(SHOTS_DIR / img_name), width=Inches(5.8))

    _h1(doc, "6. Referencias Principales")
    _p(doc, "Buysse, D. J., et al. (1989). The Pittsburgh Sleep Quality Index. Psychiatry Research, 28(2), 193–213.")
    _p(doc, "Taoka, T., et al. (2017). Evaluation of glymphatic system activity with diffusion MR (DTI-ALPS). Japanese Journal of Radiology, 35(4), 172–178.")
    _p(doc, "Xie, L., Nedergaard, M., et al. (2013). Sleep drives metabolite clearance from the adult brain. Science, 342(6156), 373–377.")

    out_path = UNIDAD3 / "Documento" / "INFORME_FINAL_UNIDAD3_G5_GlymphoCare.docx"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    doc.save(out_path)
    return out_path


def _export_rds_backup_sql(out_path: Path) -> None:
    """Genera backup SQL completo (DDLs + INSERTs desde Amazon RDS) sin requerir pg_dump local."""
    dsn = get_dsn()
    parts = [
        "-- GlymphoCare v2 (PSQI + DTI-ALPS) PostgreSQL 16 Backup (Amazon RDS)\n",
        f"-- Generado automaticamente el {dt.datetime.now().isoformat()}\n\n",
        "DROP SCHEMA IF EXISTS glympho_dw CASCADE;\n",
        "DROP SCHEMA IF EXISTS glympho_oltp CASCADE;\n\n",
        (GLYMPHO_ROOT / "database" / "01_oltp_schema.sql").read_text(encoding="utf-8"),
        "\n",
        (GLYMPHO_ROOT / "database" / "02_datamart_star_schema.sql").read_text(encoding="utf-8"),
        "\n",
    ]

    tables = [
        "glympho_oltp.usuario",
        "glympho_oltp.facultad",
        "glympho_oltp.carrera",
        "glympho_oltp.participante",
        "glympho_oltp.consentimiento",
        "glympho_oltp.componente_psqi",
        "glympho_oltp.evaluacion_psqi",
        "glympho_oltp.respuesta_psqi",
        "glympho_oltp.puntaje_componente_psqi",
        "glympho_oltp.protocolo_dti",
        "glympho_oltp.carga_archivo",
        "glympho_oltp.medicion_dti_alps",
        "glympho_oltp.regla_decision",
        "glympho_oltp.recomendacion_generada",
        "glympho_oltp.interpretacion_gemini",
        "glympho_oltp.reporte_generado",
        "glympho_oltp.configuracion_sistema",
        "glympho_dw.dim_tiempo",
        "glympho_dw.dim_participante",
        "glympho_dw.dim_categoria_psqi",
        "glympho_dw.dim_componente_psqi",
        "glympho_dw.dim_neuroimagen_roi",
        "glympho_dw.dim_regla_decision",
        "glympho_dw.dim_interpretacion_ia",
        "glympho_dw.hecho_evaluacion_psqi",
        "glympho_dw.hecho_detalle_componente_psqi",
        "glympho_dw.hecho_limpieza_cerebral_alps",
        "glympho_dw.hecho_recomendacion_ia",
        "glympho_dw.etl_ejecucion_log",
    ]

    def sql_lit(val) -> str:
        if val is None:
            return "NULL"
        if isinstance(val, bool):
            return "TRUE" if val else "FALSE"
        if isinstance(val, (int, float, decimal.Decimal)):
            return str(val)
        if isinstance(val, (dict, list)):
            s = json.dumps(val, ensure_ascii=False).replace("'", "''")
            return f"'{s}'::jsonb"
        s = str(val).replace("'", "''")
        return f"'{s}'"

    with psycopg.connect(dsn) as conn:
        with conn.cursor() as cur:
            for tbl in tables:
                cur.execute(f"SELECT * FROM {tbl}")
                rows = cur.fetchall()
                if not rows:
                    continue
                cols = [desc.name for desc in cur.description]
                col_list = ", ".join(cols)
                parts.append(f"\n-- Data for {tbl} ({len(rows)} rows)\n")
                for row in rows:
                    if tbl == "glympho_oltp.configuracion_sistema":
                        row_dict = dict(zip(cols, row))
                        clave_low = str(row_dict.get("clave", "")).lower()
                        if "key" in clave_low or "secret" in clave_low:
                            row = tuple(
                                "[CONFIGURAR_GEMINI_API_KEY]" if c == "valor" else row_dict[c]
                                for c in cols
                            )
                    vals = ", ".join(sql_lit(v) for v in row)
                    parts.append(f"INSERT INTO {tbl} ({col_list}) VALUES ({vals}) ON CONFLICT DO NOTHING;\n")

    out_path.write_text("".join(parts), encoding="utf-8")


def build_zip_and_datos() -> None:
    sw_dir = UNIDAD3 / "Software"
    sw_dir.mkdir(parents=True, exist_ok=True)
    zip_path = sw_dir / "codigo_fuente_glymphocare.zip"
    exclude_dirs = {".venv", "node_modules", ".git", "__pycache__", ".pytest_cache", "dist", "_doc_assets"}
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for root, dirs, files in os.walk(GLYMPHO_ROOT):
            dirs[:] = [d for d in dirs if d not in exclude_dirs]
            for file in files:
                if file in (".env", "integrantes_privado.json"):
                    continue
                full = Path(root) / file
                rel = full.relative_to(GLYMPHO_ROOT)
                zf.write(full, arcname=str(Path("glymphocare") / rel))

    datos_dir = UNIDAD3 / "Datos"
    datos_dir.mkdir(parents=True, exist_ok=True)
    # Limpiar carpeta/CSVs obsoletos de wearables v1 en UNIDAD3/Datos
    old_wear_dir = datos_dir / "csv_wearables_ejemplo"
    if old_wear_dir.exists():
        shutil.rmtree(old_wear_dir, ignore_errors=True)
    for old_csv in (
        "plantilla_wearable_glymphocare.csv",
        "wearable_unt001_limpio_7noches.csv",
        "wearable_validacion_mixta_demo.csv",
    ):
        p = datos_dir / old_csv
        if p.exists():
            p.unlink()

    for dest_name, src in [
        ("01_oltp_schema.sql", GLYMPHO_ROOT / "database" / "01_oltp_schema.sql"),
        ("02_datamart_star_schema.sql", GLYMPHO_ROOT / "database" / "02_datamart_star_schema.sql"),
        ("03_seed_reglas_base.sql", GLYMPHO_ROOT / "database" / "03_seed_reglas_base.sql"),
        ("04_etl_oltp_to_datamart.py", GLYMPHO_ROOT / "etl" / "run_etl.py"),
        ("05_consultas_kpis_reportes.sql", GLYMPHO_ROOT / "database" / "04_consultas_kpis_reportes.sql"),
        ("seed_cohorte.py", GLYMPHO_ROOT / "database" / "seed_cohorte.py"),
    ]:
        shutil.copy2(src, datos_dir / dest_name)

    for csv_f in (GLYMPHO_ROOT / "sample_csvs").glob("*.csv"):
        shutil.copy2(csv_f, datos_dir / csv_f.name)

    _export_rds_backup_sql(datos_dir / "backup_glymphocare_postgres.sql")


def main() -> None:
    stats = _fetch_live_stats()
    _generate_diagrams_and_charts(stats)
    informe = build_main_informe(stats)
    # IMPORTANTE: NO tocar 01_INTEGRANTES_GlymphoCare.docx
    build_memoria_descriptiva_doc()
    build_manual_usuario_doc()
    build_codigo_fuente_doc()
    build_zip_and_datos()
    print("Entregables UNIDAD3 v2 (PSQI + DTI-ALPS) generados OK (01_INTEGRANTES intacto):")
    print(" -", informe)
    for fn in [
        "01_INTEGRANTES_GlymphoCare.docx",
        "02_MEMORIA_DESCRIPTIVA_GlymphoCare.docx",
        "03_MANUAL_DE_USUARIO_GlymphoCare.docx",
        "04_CODIGO_FUENTE_GlymphoCare.docx",
        "codigo_fuente_glymphocare.zip",
    ]:
        p = UNIDAD3 / "Software" / fn
        if p.exists():
            print(f" - {p.name}: {p.stat().st_size} bytes")


if __name__ == "__main__":
    main()

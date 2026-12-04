# GlymphoCare v2 · Analítica BI de Calidad del Sueño (PSQI) y Limpieza Cerebral (DTI-ALPS)

**Plataforma analítica web/móvil de Inteligencia de Negocios en AWS** desarrollada para el curso *Inteligencia de Negocios* (Universidad Nacional de Trujillo – Escuela de Ingeniería de Sistemas, **Grupo G5**).

---

## Delimitación Científica y Metodológica

* **Variable Independiente (VI) — Calidad del Sueño (`PSQI`):** evaluada con el *Pittsburgh Sleep Quality Index* (Buysse et al., 1989): 19 ítems agrupados en **7 componentes (`C1–C7`, 0–3)**, puntaje global **ordinal `0–21`**, punto de corte dicotómico uniforme **`> 5`** y 4 categorías graduales.
* **Variable Dependiente (VD) — Limpieza Cerebral (`Índice DTI-ALPS`):** marcador subrogado no invasivo de función glinfática obtenido por MRI-DTI (Taoka et al., 2017):
  $$\text{Índice ALPS} = \frac{\text{media}(D_{xx,\text{proy}}, D_{xx,\text{asoc}})}{\text{media}(D_{yy,\text{proy}}, D_{zz,\text{asoc}})}$$
  En escala **de razón continua** adimensional (`ALPS >= 1.30` = función preservada en adultos jóvenes).
* **Variable Interviniente — Plataforma BI en AWS:** **Amazon RDS PostgreSQL 16** + **FastAPI** + **ETL en Python** + **Motor de Reglas Deterministas** + **Google Gemini API acotado y auditado** + **React 19 + Apache ECharts** *(sin Power BI / Tableau y sin entrenamiento de modelos predictivos)*.

---

## Arquitectura y Data Mart en 4 Esquemas Estrella (`glympho_dw`)

```mermaid
flowchart LR
    OLTP["Amazon RDS · glympho_oltp\n(13 tablas de dominio)"] --> ETL["ETL Idempotente\nPSQI C1-C7 · DTI-ALPS · Deltas Δ"]
    ETL --> DW["Amazon RDS · glympho_dw\n7 Dimensiones · 4 Hechos · 17 Medidas"]
    DW --> API["FastAPI REST API\nSciPy · Reglas · ReportLab PDF/CSV · SQL READ-ONLY"]
    API --> UI["React 19 + TypeScript\nApache ECharts (7 vistas responsive)"]
    API --> IA["Google Gemini Auditado\nValidador anti-predicción (interpretacion_gemini)"]
```

---

## Los 5 KPIs Oficiales (Demostrables vía SQL Directo)

| KPI | Nombre | Fórmula (Columnas del Data Mart) | Semáforo |
| :--- | :--- | :--- | :--- |
| **KPI-01** | Tasa de mala calidad del sueño (PSQI) | `SUM(Indicador_Mal_Dormidor) ÷ SUM(Cantidad_Evaluaciones_PSQI) × 100` | Verde ≤30% · Amarillo 31–50% · Rojo >50% |
| **KPI-02** | Evolución individual favorable | PSQI (`Δ<0`) y ALPS (`Δ>0`) sobre seguimientos `>= 2` (NULL-safe) | Verde ≥70% · Amarillo 45–69% · Rojo <45% |
| **KPI-03** | Brecha de deterioro glinfático (PSQI–ALPS) | `AVG(ALPS \| PSQI<=5) − AVG(ALPS \| PSQI>5)` + Spearman `ρ` | Verde <0.05 · Amarillo 0.05–0.14 · Rojo ≥0.15 |
| **KPI-04** | Índice de función glinfática preservada | `SUM(Indicador_ALPS_Preservado) ÷ SUM(Cantidad_Mediciones_ALPS) × 100` | Verde ≥75% · Amarillo 50–74% · Rojo <50% |
| **KPI-05** | Tasa de alertas críticas y auditoría IA | `SUM(Cantidad_Alertas_Criticas) ÷ SUM(Cantidad_Recomendaciones) × 100` | Verde ≤15% · Amarillo 16–30% · Rojo >30% |

---

## Inicio Rápido (1-Clic en Windows)

1. Copia `.env.example` a `.env` (si deseas conectar a tu instancia de Amazon RDS o agregar `GEMINI_API_KEY`; si lo dejas por defecto usa PostgreSQL local en Docker `:5433`).
2. Haz doble clic en **`INICIAR_GLYMPHOCARE.bat`** (auto-configura `.venv`, instala paquetes faltantes, siembra los 90 participantes si es PostgreSQL local y abre `http://localhost:5173`).

### Credenciales Demo (`Glympho2026!`)
| Rol | Correo | Alcance |
| :--- | :--- | :--- |
| `admin` | `admin@glymphocare.edu.pe` | Control total, CRUD `regla_decision`, auditoría IA y ETL |
| `analista` | `analista@glymphocare.edu.pe` | Dashboards BI, 3 reportes PDF/CSV y Evidencia SQL RDS |
| `investigador` | `investigador@glymphocare.edu.pe` | Captura PSQI/DTI-ALPS, carga CSV y análisis de cohorte |
| `participante` | `estudiante@glymphocare.edu.pe` | Perfil longitudinal `UNT-001` y captura personal |

---

## Capturas del Sistema (v2)

| Login y Registro | Dashboard Ejecutivo (5 KPIs) | Calidad Subjetiva PSQI (C1–C7) |
| :---: | :---: | :---: |
| ![Login](docs/screenshots/01_login.png) | ![Dashboard Ejecutivo](docs/screenshots/02_dashboard_ejecutivo.png) | ![Calidad PSQI](docs/screenshots/03_calidad_psqi.png) |

| Limpieza Cerebral (DTI-ALPS) | Evolución Individual e IA | Evidencia SQL en Amazon RDS |
| :---: | :---: | :---: |
| ![DTI-ALPS](docs/screenshots/04_limpieza_cerebral.png) | ![Participante IA](docs/screenshots/05_participante_ia.png) | ![Evidencia SQL](docs/screenshots/10_evidencia_sql.png) |

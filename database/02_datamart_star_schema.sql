-- ============================================================================
-- GlymphoCare v2 - Data Mart Dimensional (4 Esquemas en Estrella · 7 Dimensiones)
-- Exactamente 17 medidas en grano puro (PSQI Global, Componentes C1-C7, DTI-ALPS, Reglas/IA)
-- Motor: PostgreSQL 16 (compatible 100% con Amazon RDS for PostgreSQL)
-- Grupo G5 - Inteligencia de Negocios UNT (2026)
-- ============================================================================

CREATE SCHEMA IF NOT EXISTS glympho_dw;
SET search_path TO glympho_dw, public;

-- Dimension 1: TIEMPO
CREATE TABLE IF NOT EXISTS dim_tiempo (
    tiempo_key      SERIAL PRIMARY KEY,
    fecha           DATE NOT NULL UNIQUE,
    dia_semana_num  SMALLINT NOT NULL CHECK (dia_semana_num BETWEEN 1 AND 7),
    dia_semana      VARCHAR(15) NOT NULL,
    es_fin_semana   BOOLEAN NOT NULL,
    semana_anio     SMALLINT NOT NULL,
    mes             SMALLINT NOT NULL,
    mes_nombre      VARCHAR(15) NOT NULL,
    semestre        VARCHAR(15) NOT NULL,
    anio            SMALLINT NOT NULL
);

-- Dimension 2: PARTICIPANTE (conformada: codigo anonimo, sexo, edad, ciclo, carrera, facultad)
CREATE TABLE IF NOT EXISTS dim_participante (
    participante_key     SERIAL PRIMARY KEY,
    participante_id_oltp INTEGER NOT NULL UNIQUE,
    codigo_anonimo       VARCHAR(20) NOT NULL UNIQUE,
    sexo                 VARCHAR(20) NOT NULL,
    anio_nac             SMALLINT NOT NULL,
    edad                 SMALLINT NOT NULL,
    rango_edad           VARCHAR(20) NOT NULL,
    ciclo_academico      SMALLINT NOT NULL,
    carrera              VARCHAR(120) NOT NULL,
    facultad             VARCHAR(100) NOT NULL,
    codigo_facultad      VARCHAR(20) NOT NULL
);

-- Dimension 3: CATEGORIA_PSQI (4 categorias graduales + corte dicotomico > 5)
CREATE TABLE IF NOT EXISTS dim_categoria_psqi (
    categoria_psqi_key       SERIAL PRIMARY KEY,
    categoria_psqi           VARCHAR(40) NOT NULL UNIQUE,
    clasificacion_dicotomica VARCHAR(20) NOT NULL CHECK (clasificacion_dicotomica IN ('Buen dormidor', 'Mal dormidor')),
    rango_puntaje            VARCHAR(15) NOT NULL,
    escala_tipo              VARCHAR(30) NOT NULL DEFAULT 'Ordinal (0-21)',
    orden                    SMALLINT NOT NULL
);

-- Dimension 4: COMPONENTE_PSQI (C1 a C7)
CREATE TABLE IF NOT EXISTS dim_componente_psqi (
    componente_psqi_key SERIAL PRIMARY KEY,
    componente_id_oltp  INTEGER NOT NULL UNIQUE,
    codigo              VARCHAR(4) NOT NULL UNIQUE,
    nombre_componente   VARCHAR(80) NOT NULL,
    dominio_sueno       VARCHAR(60) NOT NULL,
    escala_max          SMALLINT NOT NULL DEFAULT 3
);

-- Dimension 5: NEUROIMAGEN_ROI (Protocolos DTI-ALPS: FSL / alps)
CREATE TABLE IF NOT EXISTS dim_neuroimagen_roi (
    neuroimagen_roi_key SERIAL PRIMARY KEY,
    protocolo_id_oltp   INTEGER NOT NULL UNIQUE,
    roi_descripcion     VARCHAR(140) NOT NULL,
    param_adquisicion   VARCHAR(160) NOT NULL,
    pipeline            VARCHAR(80) NOT NULL,
    tipo_marcador       VARCHAR(80) NOT NULL
);

-- Dimension 6: REGLA_DECISION (Trazabilidad determinista)
CREATE TABLE IF NOT EXISTS dim_regla_decision (
    regla_decision_key SERIAL PRIMARY KEY,
    regla_id_oltp      INTEGER NOT NULL UNIQUE,
    codigo_regla       VARCHAR(30) NOT NULL UNIQUE,
    nombre_regla       VARCHAR(140) NOT NULL,
    umbral_condicion   VARCHAR(180) NOT NULL,
    severidad          VARCHAR(20) NOT NULL,
    tipo_recomendacion VARCHAR(60) NOT NULL
);

-- Dimension 7: INTERPRETACION_IA (Auditoria de Gemini API acotada)
CREATE TABLE IF NOT EXISTS dim_interpretacion_ia (
    interpretacion_ia_key SERIAL PRIMARY KEY,
    estado_validacion     VARCHAR(20) NOT NULL CHECK (estado_validacion IN ('APROBADA', 'RECHAZADA', 'SIN_RESUMEN')),
    modelo_llm            VARCHAR(80) NOT NULL,
    nivel_resumen         VARCHAR(30) NOT NULL,
    UNIQUE (estado_validacion, modelo_llm, nivel_resumen)
);

-- ============================================================================
-- Hecho 1: hecho_evaluacion_psqi
-- Grano: 1 evaluacion global PSQI de 1 participante en 1 fecha (Medidas 1 a 5)
-- ============================================================================
CREATE TABLE IF NOT EXISTS hecho_evaluacion_psqi (
    evaluacion_key                     BIGSERIAL PRIMARY KEY,
    evaluacion_id_oltp                 INTEGER NOT NULL UNIQUE,
    tiempo_key                         INTEGER NOT NULL REFERENCES dim_tiempo(tiempo_key),
    participante_key                   INTEGER NOT NULL REFERENCES dim_participante(participante_key),
    categoria_psqi_key                 INTEGER NOT NULL REFERENCES dim_categoria_psqi(categoria_psqi_key),
    puntaje_global_psqi                SMALLINT NOT NULL CHECK (puntaje_global_psqi BETWEEN 0 AND 21),
    indicador_mal_dormidor             SMALLINT NOT NULL CHECK (indicador_mal_dormidor IN (0, 1)),
    cantidad_evaluaciones_psqi         SMALLINT NOT NULL DEFAULT 1,
    delta_psqi_individual              SMALLINT,
    indicador_evolucion_favorable_psqi SMALLINT CHECK (indicador_evolucion_favorable_psqi IN (0, 1)),
    actualizado_en                     TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- ============================================================================
-- Hecho 2: hecho_detalle_componente_psqi
-- Grano: 1 componente (C1-C7) de 1 evaluacion PSQI en 1 fecha (Medidas 6 y 7)
-- ============================================================================
CREATE TABLE IF NOT EXISTS hecho_detalle_componente_psqi (
    detalle_comp_key              BIGSERIAL PRIMARY KEY,
    evaluacion_id_oltp            INTEGER NOT NULL,
    tiempo_key                    INTEGER NOT NULL REFERENCES dim_tiempo(tiempo_key),
    participante_key              INTEGER NOT NULL REFERENCES dim_participante(participante_key),
    componente_psqi_key           INTEGER NOT NULL REFERENCES dim_componente_psqi(componente_psqi_key),
    puntaje_componente_psqi       SMALLINT NOT NULL CHECK (puntaje_componente_psqi BETWEEN 0 AND 3),
    indicador_componente_alterado SMALLINT NOT NULL CHECK (indicador_componente_alterado IN (0, 1)),
    actualizado_en                TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (evaluacion_id_oltp, componente_psqi_key)
);

-- ============================================================================
-- Hecho 3: hecho_limpieza_cerebral_alps
-- Grano: 1 medicion DTI-ALPS de 1 participante en 1 fecha (Medidas 8 a 14)
-- ============================================================================
CREATE TABLE IF NOT EXISTS hecho_limpieza_cerebral_alps (
    alps_key                           BIGSERIAL PRIMARY KEY,
    alps_id_oltp                       INTEGER NOT NULL UNIQUE,
    tiempo_key                         INTEGER NOT NULL REFERENCES dim_tiempo(tiempo_key),
    participante_key                   INTEGER NOT NULL REFERENCES dim_participante(participante_key),
    neuroimagen_roi_key                INTEGER NOT NULL REFERENCES dim_neuroimagen_roi(neuroimagen_roi_key),
    difusividad_perivascular_x         NUMERIC(6,4) NOT NULL,
    difusividad_referencia_yz          NUMERIC(6,4) NOT NULL,
    indice_dti_alps                    NUMERIC(6,4) NOT NULL,
    indicador_alps_preservado          SMALLINT NOT NULL CHECK (indicador_alps_preservado IN (0, 1)),
    cantidad_mediciones_alps           SMALLINT NOT NULL DEFAULT 1,
    delta_alps_individual              NUMERIC(6,4),
    indicador_evolucion_favorable_alps SMALLINT CHECK (indicador_evolucion_favorable_alps IN (0, 1)),
    actualizado_en                     TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- ============================================================================
-- Hecho 4: hecho_recomendacion_ia
-- Grano: 1 recomendacion determinista emitida / interpretacion auditada (Medidas 15 a 17)
-- ============================================================================
CREATE TABLE IF NOT EXISTS hecho_recomendacion_ia (
    rec_ia_key                           BIGSERIAL PRIMARY KEY,
    recomendacion_id_oltp                INTEGER NOT NULL UNIQUE,
    tiempo_key                           INTEGER NOT NULL REFERENCES dim_tiempo(tiempo_key),
    participante_key                     INTEGER NOT NULL REFERENCES dim_participante(participante_key),
    regla_decision_key                   INTEGER NOT NULL REFERENCES dim_regla_decision(regla_decision_key),
    interpretacion_ia_key                INTEGER NOT NULL REFERENCES dim_interpretacion_ia(interpretacion_ia_key),
    cantidad_recomendaciones             SMALLINT NOT NULL DEFAULT 1,
    cantidad_alertas_criticas            SMALLINT NOT NULL CHECK (cantidad_alertas_criticas IN (0, 1)),
    cantidad_interpretaciones_validadas  SMALLINT NOT NULL CHECK (cantidad_interpretaciones_validadas IN (0, 1)),
    actualizado_en                       TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Log auditable del proceso ETL
CREATE TABLE IF NOT EXISTS etl_ejecucion_log (
    id                  SERIAL PRIMARY KEY,
    origen              VARCHAR(60) NOT NULL,
    inicio              TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    fin                 TIMESTAMPTZ,
    estado              VARCHAR(30) NOT NULL CHECK (estado IN ('en_proceso', 'completado', 'completado_con_alertas', 'error')),
    filas_leidas        INTEGER NOT NULL DEFAULT 0,
    filas_cargadas      INTEGER NOT NULL DEFAULT 0,
    filas_rechazadas    INTEGER NOT NULL DEFAULT 0,
    detalle_errores     JSONB NOT NULL DEFAULT '[]'::jsonb
);

CREATE INDEX IF NOT EXISTS idx_hpsqi_tiempo ON hecho_evaluacion_psqi(tiempo_key);
CREATE INDEX IF NOT EXISTS idx_hpsqi_part ON hecho_evaluacion_psqi(participante_key);
CREATE INDEX IF NOT EXISTS idx_hpsqi_cat ON hecho_evaluacion_psqi(categoria_psqi_key);

CREATE INDEX IF NOT EXISTS idx_hcomp_tiempo ON hecho_detalle_componente_psqi(tiempo_key);
CREATE INDEX IF NOT EXISTS idx_hcomp_part ON hecho_detalle_componente_psqi(participante_key);
CREATE INDEX IF NOT EXISTS idx_hcomp_comp ON hecho_detalle_componente_psqi(componente_psqi_key);

CREATE INDEX IF NOT EXISTS idx_halps_tiempo ON hecho_limpieza_cerebral_alps(tiempo_key);
CREATE INDEX IF NOT EXISTS idx_halps_part ON hecho_limpieza_cerebral_alps(participante_key);
CREATE INDEX IF NOT EXISTS idx_halps_roi ON hecho_limpieza_cerebral_alps(neuroimagen_roi_key);

CREATE INDEX IF NOT EXISTS idx_hrec_tiempo ON hecho_recomendacion_ia(tiempo_key);
CREATE INDEX IF NOT EXISTS idx_hrec_part ON hecho_recomendacion_ia(participante_key);
CREATE INDEX IF NOT EXISTS idx_hrec_regla ON hecho_recomendacion_ia(regla_decision_key);
CREATE INDEX IF NOT EXISTS idx_hrec_ia ON hecho_recomendacion_ia(interpretacion_ia_key);

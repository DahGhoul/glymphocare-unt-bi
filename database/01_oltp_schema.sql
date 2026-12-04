-- ============================================================================
-- GlymphoCare v2 - Esquema Transaccional (OLTP · PSQI + Índice DTI-ALPS)
-- 13 tablas de dominio transaccional + tablas operativas de plataforma
-- Motor: PostgreSQL 16 (compatible 100% con Amazon RDS for PostgreSQL)
-- Grupo G5 - Inteligencia de Negocios UNT (2026)
-- ============================================================================

CREATE SCHEMA IF NOT EXISTS glympho_oltp;
SET search_path TO glympho_oltp, public;

-- Tabla operativa de usuarios y control de roles (RBAC)
CREATE TABLE IF NOT EXISTS usuario (
    id              SERIAL PRIMARY KEY,
    email           VARCHAR(160) NOT NULL UNIQUE,
    password_hash   VARCHAR(255) NOT NULL,
    nombre_display  VARCHAR(120) NOT NULL,
    rol             VARCHAR(20) NOT NULL CHECK (rol IN ('participante', 'investigador', 'analista', 'admin')),
    activo          BOOLEAN NOT NULL DEFAULT TRUE,
    creado_en       TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 1. Catalogo de facultades de la universidad
CREATE TABLE IF NOT EXISTS facultad (
    facultad_id      SERIAL PRIMARY KEY,
    nombre_facultad  VARCHAR(100) NOT NULL UNIQUE,
    codigo_facultad  VARCHAR(20) NOT NULL UNIQUE
);

-- 2. Escuelas profesionales asociadas a cada facultad
CREATE TABLE IF NOT EXISTS carrera (
    carrera_id      SERIAL PRIMARY KEY,
    facultad_id     INTEGER NOT NULL REFERENCES facultad(facultad_id) ON DELETE RESTRICT,
    nombre_carrera  VARCHAR(120) NOT NULL UNIQUE
);

-- 3. Participantes anonimizados por codigo
CREATE TABLE IF NOT EXISTS participante (
    participante_id SERIAL PRIMARY KEY,
    usuario_id      INTEGER UNIQUE REFERENCES usuario(id) ON DELETE SET NULL,
    carrera_id      INTEGER NOT NULL REFERENCES carrera(carrera_id) ON DELETE RESTRICT,
    codigo_anonimo  VARCHAR(20) NOT NULL UNIQUE,
    sexo            VARCHAR(20) NOT NULL CHECK (sexo IN ('F', 'M', 'Otro')),
    anio_nac        SMALLINT NOT NULL CHECK (anio_nac BETWEEN 1960 AND 2012),
    ciclo_academico SMALLINT NOT NULL CHECK (ciclo_academico BETWEEN 1 AND 12),
    fecha_registro  DATE NOT NULL DEFAULT CURRENT_DATE
);

-- 4. Consentimiento informado voluntario
CREATE TABLE IF NOT EXISTS consentimiento (
    consentimiento_id SERIAL PRIMARY KEY,
    participante_id   INTEGER NOT NULL REFERENCES participante(participante_id) ON DELETE CASCADE,
    version_texto     VARCHAR(30) NOT NULL DEFAULT 'v2.0-UNT-2026',
    aceptado          BOOLEAN NOT NULL CHECK (aceptado = TRUE),
    fecha_registro    TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 5. Catalogo de los 7 componentes del PSQI (Buysse et al., 1989)
CREATE TABLE IF NOT EXISTS componente_psqi (
    componente_id     SERIAL PRIMARY KEY,
    codigo            VARCHAR(4) NOT NULL UNIQUE CHECK (codigo IN ('C1', 'C2', 'C3', 'C4', 'C5', 'C6', 'C7')),
    nombre_componente VARCHAR(80) NOT NULL,
    dominio_sueno     VARCHAR(60) NOT NULL,
    escala_max        SMALLINT NOT NULL DEFAULT 3
);

-- 6. Cabecera de cada evaluacion global PSQI (escala ordinal 0-21, corte uniforme > 5)
CREATE TABLE IF NOT EXISTS evaluacion_psqi (
    evaluacion_id           SERIAL PRIMARY KEY,
    participante_id         INTEGER NOT NULL REFERENCES participante(participante_id) ON DELETE CASCADE,
    fecha_evaluacion        DATE NOT NULL,
    hora_acostarse          TIME NOT NULL,
    minutos_latencia        SMALLINT NOT NULL CHECK (minutos_latencia BETWEEN 0 AND 360),
    hora_levantarse         TIME NOT NULL,
    horas_sueno_real        NUMERIC(4,2) NOT NULL CHECK (horas_sueno_real > 0 AND horas_sueno_real <= 24),
    eficiencia_habitual_pct NUMERIC(5,2) NOT NULL CHECK (eficiencia_habitual_pct >= 0 AND eficiencia_habitual_pct <= 100),
    puntaje_global          SMALLINT NOT NULL CHECK (puntaje_global BETWEEN 0 AND 21),
    es_mal_dormidor         BOOLEAN NOT NULL,
    categoria_psqi          VARCHAR(40) NOT NULL CHECK (
        categoria_psqi IN (
            'Buena calidad (0-5)',
            'Mala calidad leve/moderada (6-10)',
            'Bastante mala (11-15)',
            'Mala calidad severa (16-21)'
        )
    ),
    creado_en               TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (participante_id, fecha_evaluacion)
);

-- 7. Respuestas crudas de los items codificados del PSQI (0-3)
CREATE TABLE IF NOT EXISTS respuesta_psqi (
    respuesta_id    SERIAL PRIMARY KEY,
    evaluacion_id   INTEGER NOT NULL REFERENCES evaluacion_psqi(evaluacion_id) ON DELETE CASCADE,
    numero_item     VARCHAR(4) NOT NULL CHECK (
        numero_item IN ('5a','5b','5c','5d','5e','5f','5g','5h','5i','5j','6','7','8','9')
    ),
    valor_respuesta SMALLINT NOT NULL CHECK (valor_respuesta BETWEEN 0 AND 3),
    UNIQUE (evaluacion_id, numero_item)
);

-- 8. Puntaje calculado en FastAPI para cada componente (C1-C7)
CREATE TABLE IF NOT EXISTS puntaje_componente_psqi (
    puntaje_comp_id SERIAL PRIMARY KEY,
    evaluacion_id   INTEGER NOT NULL REFERENCES evaluacion_psqi(evaluacion_id) ON DELETE CASCADE,
    componente_id   INTEGER NOT NULL REFERENCES componente_psqi(componente_id) ON DELETE RESTRICT,
    puntaje         SMALLINT NOT NULL CHECK (puntaje BETWEEN 0 AND 3),
    UNIQUE (evaluacion_id, componente_id)
);

-- 9. Metadatos tecnicos de procesamiento de neuroimagen MRI-DTI (FSL / alps)
CREATE TABLE IF NOT EXISTS protocolo_dti (
    protocolo_id      SERIAL PRIMARY KEY,
    pipeline          VARCHAR(80) NOT NULL UNIQUE,
    roi_descripcion   VARCHAR(140) NOT NULL,
    param_adquisicion VARCHAR(160) NOT NULL,
    tipo_marcador     VARCHAR(80) NOT NULL DEFAULT 'Subrogado No Invasivo (MRI-DTI)'
);

-- Tabla operativa para trazabilidad de cargas CSV DTI-ALPS
CREATE TABLE IF NOT EXISTS carga_archivo (
    id                      SERIAL PRIMARY KEY,
    participante_id         INTEGER REFERENCES participante(participante_id) ON DELETE SET NULL,
    usuario_id              INTEGER REFERENCES usuario(id) ON DELETE SET NULL,
    nombre_archivo          VARCHAR(200) NOT NULL,
    s3_key                  VARCHAR(300),
    registros_totales       INTEGER NOT NULL DEFAULT 0,
    registros_validos       INTEGER NOT NULL DEFAULT 0,
    registros_rechazados    INTEGER NOT NULL DEFAULT 0,
    estado                  VARCHAR(30) NOT NULL CHECK (estado IN ('procesado', 'parcial', 'rechazado', 'error')),
    detalle_errores         JSONB NOT NULL DEFAULT '[]'::jsonb,
    fecha                   TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 10. Mediciones del indice DTI-ALPS (marcador subrogado de funcion glinfatica)
CREATE TABLE IF NOT EXISTS medicion_dti_alps (
    alps_id             SERIAL PRIMARY KEY,
    participante_id     INTEGER NOT NULL REFERENCES participante(participante_id) ON DELETE CASCADE,
    protocolo_id        INTEGER NOT NULL REFERENCES protocolo_dti(protocolo_id) ON DELETE RESTRICT,
    fecha_resonancia    DATE NOT NULL,
    dxx_proy            NUMERIC(6,4) NOT NULL CHECK (dxx_proy > 0 AND dxx_proy <= 5.0),
    dxx_asoc            NUMERIC(6,4) NOT NULL CHECK (dxx_asoc > 0 AND dxx_asoc <= 5.0),
    dyy_proy            NUMERIC(6,4) NOT NULL CHECK (dyy_proy > 0 AND dyy_proy <= 5.0),
    dzz_asoc            NUMERIC(6,4) NOT NULL CHECK (dzz_asoc > 0 AND dzz_asoc <= 5.0),
    indice_alps         NUMERIC(6,4) NOT NULL CHECK (indice_alps BETWEEN 0.5 AND 3.0),
    es_alps_preservado  BOOLEAN NOT NULL,
    origen              VARCHAR(15) NOT NULL CHECK (origen IN ('manual', 'csv', 'seed')),
    carga_id            INTEGER REFERENCES carga_archivo(id) ON DELETE SET NULL,
    creado_en           TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (participante_id, fecha_resonancia)
);

-- 11. Reglas deterministas if-then configurables desde el panel Admin
CREATE TABLE IF NOT EXISTS regla_decision (
    regla_id              SERIAL PRIMARY KEY,
    codigo_regla          VARCHAR(30) NOT NULL UNIQUE,
    nombre_regla          VARCHAR(140) NOT NULL,
    umbral_condicion      VARCHAR(180) NOT NULL,
    kpi_objetivo          VARCHAR(30) NOT NULL CHECK (
        kpi_objetivo IN ('PSQI', 'C1', 'C2', 'C3', 'C4', 'C5', 'C6', 'C7', 'ALPS', 'DELTA_PSQI', 'DELTA_ALPS', 'COMPUESTA')
    ),
    operador              VARCHAR(10) NOT NULL CHECK (operador IN ('>', '>=', '<', '<=', 'COMPUESTA')),
    umbral_valor          NUMERIC(8,4) NOT NULL DEFAULT 0,
    severidad             VARCHAR(20) NOT NULL CHECK (severidad IN ('Informativa', 'Moderada', 'Critica')),
    tipo_recomendacion    VARCHAR(60) NOT NULL,
    texto_recomendacion   TEXT NOT NULL,
    referencia_cientifica VARCHAR(180) NOT NULL DEFAULT 'Buysse et al. (1989); Taoka et al. (2017)',
    activo                BOOLEAN NOT NULL DEFAULT TRUE,
    actualizado_en        TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 12. Recomendaciones y alertas emitidas por el motor determinista
CREATE TABLE IF NOT EXISTS recomendacion_generada (
    recomendacion_id  SERIAL PRIMARY KEY,
    participante_id   INTEGER NOT NULL REFERENCES participante(participante_id) ON DELETE CASCADE,
    evaluacion_id     INTEGER REFERENCES evaluacion_psqi(evaluacion_id) ON DELETE CASCADE,
    alps_id           INTEGER REFERENCES medicion_dti_alps(alps_id) ON DELETE CASCADE,
    regla_id          INTEGER NOT NULL REFERENCES regla_decision(regla_id) ON DELETE CASCADE,
    es_alerta_critica BOOLEAN NOT NULL DEFAULT FALSE,
    valor_disparo     VARCHAR(80),
    fecha_generacion  TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE UNIQUE INDEX IF NOT EXISTS uq_rec_disparo
    ON recomendacion_generada (
        participante_id,
        regla_id,
        COALESCE(evaluacion_id, 0),
        COALESCE(alps_id, 0)
    );

-- 13. Auditoria de interpretaciones en lenguaje natural generadas por Gemini (acotadas)
CREATE TABLE IF NOT EXISTS interpretacion_gemini (
    interpretacion_id    SERIAL PRIMARY KEY,
    recomendacion_id     INTEGER REFERENCES recomendacion_generada(recomendacion_id) ON DELETE SET NULL,
    participante_id      INTEGER REFERENCES participante(participante_id) ON DELETE CASCADE,
    facultad_id          INTEGER REFERENCES facultad(facultad_id) ON DELETE SET NULL,
    modelo_llm           VARCHAR(80) NOT NULL,
    nivel_resumen        VARCHAR(30) NOT NULL CHECK (nivel_resumen IN ('Individual', 'Por Facultad', 'Cohorte')),
    estado_validacion    VARCHAR(20) NOT NULL CHECK (estado_validacion IN ('APROBADA', 'RECHAZADA')),
    resumen_texto        TEXT NOT NULL,
    payload_resumen_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    fecha_generacion     TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Tablas operativas de exportacion y configuracion
CREATE TABLE IF NOT EXISTS reporte_generado (
    id              SERIAL PRIMARY KEY,
    usuario_id      INTEGER REFERENCES usuario(id) ON DELETE SET NULL,
    tipo            VARCHAR(40) NOT NULL,
    formato         VARCHAR(10) NOT NULL CHECK (formato IN ('pdf', 'csv')),
    parametros_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    s3_key          VARCHAR(300),
    fecha           TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS configuracion_sistema (
    clave           VARCHAR(80) PRIMARY KEY,
    valor           TEXT NOT NULL,
    actualizado_en  TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Indices de rendimiento para consultas frecuentes
CREATE INDEX IF NOT EXISTS idx_part_carrera ON participante(carrera_id);
CREATE INDEX IF NOT EXISTS idx_eval_part_fecha ON evaluacion_psqi(participante_id, fecha_evaluacion DESC);
CREATE INDEX IF NOT EXISTS idx_comp_eval ON puntaje_componente_psqi(evaluacion_id, componente_id);
CREATE INDEX IF NOT EXISTS idx_alps_part_fecha ON medicion_dti_alps(participante_id, fecha_resonancia DESC);
CREATE INDEX IF NOT EXISTS idx_rec_part_fecha ON recomendacion_generada(participante_id, fecha_generacion DESC);
CREATE INDEX IF NOT EXISTS idx_ai_part_fecha ON interpretacion_gemini(participante_id, fecha_generacion DESC);

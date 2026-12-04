-- ============================================================================
-- GlymphoCare v2 - Catalogos base, Reglas Deterministas e Inicializacion
-- ============================================================================

SET search_path TO glympho_oltp, public;

-- 1. Facultades UNT
INSERT INTO facultad (nombre_facultad, codigo_facultad) VALUES
    ('Ingeniería', 'FING'),
    ('Educación y Ciencias de la Comunicación', 'FEDU'),
    ('Ciencias de la Salud', 'FSAL'),
    ('Ciencias Económicas', 'FECO')
ON CONFLICT (codigo_facultad) DO UPDATE SET nombre_facultad = EXCLUDED.nombre_facultad;

-- 2. Carreras / Escuelas Profesionales
INSERT INTO carrera (facultad_id, nombre_carrera)
SELECT f.facultad_id, v.nombre_carrera
FROM (VALUES
    ('FING', 'Ing. de Sistemas'),
    ('FING', 'Ing. Industrial'),
    ('FING', 'Ing. Civil'),
    ('FEDU', 'Educación Secundaria'),
    ('FEDU', 'Ciencias de la Comunicación'),
    ('FSAL', 'Psicología'),
    ('FSAL', 'Enfermería'),
    ('FECO', 'Administración')
) AS v(codigo_fac, nombre_carrera)
JOIN facultad f ON f.codigo_facultad = v.codigo_fac
ON CONFLICT (nombre_carrera) DO NOTHING;

-- 3. Los 7 Componentes Oficiales del PSQI (Buysse et al., 1989)
INSERT INTO componente_psqi (codigo, nombre_componente, dominio_sueno, escala_max) VALUES
    ('C1', 'Calidad subjetiva del sueño', 'Subjetivo', 3),
    ('C2', 'Latencia del sueño', 'Latencia', 3),
    ('C3', 'Duración del sueño', 'Duración', 3),
    ('C4', 'Eficiencia habitual del sueño', 'Eficiencia', 3),
    ('C5', 'Perturbaciones del sueño', 'Perturbaciones', 3),
    ('C6', 'Uso de medicación para dormir', 'Medicación', 3),
    ('C7', 'Disfunción diurna', 'Diurno', 3)
ON CONFLICT (codigo) DO UPDATE SET
    nombre_componente = EXCLUDED.nombre_componente,
    dominio_sueno = EXCLUDED.dominio_sueno;

-- 4. Protocolos tecnicos de neuroimagen MRI-DTI (DTI-ALPS)
INSERT INTO protocolo_dti (pipeline, roi_descripcion, param_adquisicion, tipo_marcador) VALUES
    (
        'FSL / TBSS + ROI manual',
        'ROI Esferica 5mm (Fibras Proyeccion y Asociacion)',
        'MRI 3T DTI · b=1000 s/mm2 · 64 direcciones',
        'Subrogado No Invasivo (MRI-DTI)'
    ),
    (
        'alps automatizado (GitHub)',
        'ROI Atlas JHU-ICBM (Proyeccion/Asociacion Bilateral)',
        'MRI 3T DTI · b=1000 s/mm2 · Correccion Eddy/Topup',
        'Subrogado No Invasivo (MRI-DTI)'
    )
ON CONFLICT (pipeline) DO UPDATE SET
    roi_descripcion = EXCLUDED.roi_descripcion,
    param_adquisicion = EXCLUDED.param_adquisicion;

-- 5. Reglas Deterministas Oficiales (Motor if-then conectado a KPIs)
INSERT INTO regla_decision (
    codigo_regla, nombre_regla, umbral_condicion, kpi_objetivo, operador, umbral_valor,
    severidad, tipo_recomendacion, texto_recomendacion, referencia_cientifica, activo
) VALUES
(
    'R-LAT',
    'Mala calidad con latencia prolongada',
    'PSQI > 5 y Componente C2 (Latencia) >= 2',
    'COMPUESTA',
    'COMPUESTA',
    2.0,
    'Moderada',
    'Higiene del sueño (Latencia)',
    'Establecer un horario fijo para acostarse y levantarse; evitar pantallas una hora antes de dormir.',
    'Buysse et al. (1989); Irish et al. (2015)',
    TRUE
),
(
    'R-EFI',
    'Mala calidad con eficiencia reducida',
    'PSQI > 5 y Componente C4 (Eficiencia) >= 2',
    'COMPUESTA',
    'COMPUESTA',
    2.0,
    'Moderada',
    'Control de estímulos y eficiencia',
    'Revisar los componentes del cuestionario con puntuación elevada y considerar técnicas de restricción del tiempo en cama.',
    'Buysse et al. (1989); Carney et al. (2012)',
    TRUE
),
(
    'R-PSQI-SEV',
    'Deterioro severo o bastante malo de calidad del sueño',
    'PSQI global >= 11 pts',
    'PSQI',
    '>=',
    11.0,
    'Critica',
    'Intervención prioritaria PSQI',
    'Activar orientación prioritaria de higiene del sueño y revisar factores académicos/ambientales por deterioro severo del PSQI (>= 11 pts).',
    'Buysse et al. (1989)',
    TRUE
),
(
    'R-COMP-DIS',
    'Disfunción diurna elevada',
    'Componente C7 (Disfunción diurna) >= 2',
    'C7',
    '>=',
    2.0,
    'Informativa',
    'Activación diurna y luz natural',
    'Incorporar exposición a luz solar matutina (20 min) y pausas cognitivas para mitigar la disfunción diurna.',
    'Figueiro et al. (2014); Habiltz & Nedergaard (2021)',
    TRUE
),
(
    'R-ALPS-P25',
    'Índice DTI-ALPS por debajo del umbral / P25 de referencia',
    'Indice DTI-ALPS < P25 de cohorte (< 1.30)',
    'ALPS',
    '<',
    1.30,
    'Critica',
    'Seguimiento glinfático (DTI-ALPS)',
    'Reforzar las medidas de higiene del sueño y programar una nueva medición de DTI-ALPS en seis meses para monitorear la evolución.',
    'Taoka et al. (2017); Saito et al. (2023); Lv et al. (2026)',
    TRUE
),
(
    'R-EVOL-NEG',
    'Evolución individual desfavorable (PSQI o ALPS)',
    'Aumento de PSQI (Delta > 0) o descenso de ALPS (Delta < 0) entre mediciones',
    'COMPUESTA',
    'COMPUESTA',
    0.0,
    'Critica',
    'Alerta de seguimiento longitudinal',
    'Activar alerta de seguimiento individual y priorizar la intervención sobre el componente del PSQI que más haya empeorado.',
    'Plan BI GlymphoCare (KPI-02 / KPI-05)',
    TRUE
)
ON CONFLICT (codigo_regla) DO UPDATE SET
    nombre_regla = EXCLUDED.nombre_regla,
    umbral_condicion = EXCLUDED.umbral_condicion,
    umbral_valor = EXCLUDED.umbral_valor,
    severidad = EXCLUDED.severidad,
    texto_recomendacion = EXCLUDED.texto_recomendacion;

-- 6. Dimension Categorias PSQI (seed estatico en Data Mart)
INSERT INTO glympho_dw.dim_categoria_psqi (categoria_psqi, clasificacion_dicotomica, rango_puntaje, escala_tipo, orden) VALUES
    ('Buena calidad (0-5)', 'Buen dormidor', '0-5', 'Ordinal (0-21)', 1),
    ('Mala calidad leve/moderada (6-10)', 'Mal dormidor', '6-10', 'Ordinal (0-21)', 2),
    ('Bastante mala (11-15)', 'Mal dormidor', '11-15', 'Ordinal (0-21)', 3),
    ('Mala calidad severa (16-21)', 'Mal dormidor', '16-21', 'Ordinal (0-21)', 4)
ON CONFLICT (categoria_psqi) DO NOTHING;

-- 7. Configuracion del sistema
INSERT INTO configuracion_sistema (clave, valor) VALUES
    ('gemini_model', 'gemini-3-flash-preview'),
    ('alps_umbral_preservado', '1.30'),
    ('psqi_corte_dicotomico', '5'),
    ('estudio_version', 'GlymphoCare-v2-PSQI-DTI-ALPS')
ON CONFLICT (clave) DO NOTHING;

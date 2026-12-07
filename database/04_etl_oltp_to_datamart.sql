-- ============================================================================
-- GlymphoCare v2 - Proceso ETL 100% en PostgreSQL SQL Puro (OLTP -> Data Mart)
-- Equivalente declarativo e idempotente de etl/run_etl.py para DBeaver / pgAdmin
-- Sincroniza 7 dimensiones y 4 tablas de hechos (17 medidas en grano puro)
-- Motor: PostgreSQL 16 (Amazon RDS) · Grupo G5 - UNT (2026)
-- ============================================================================

-- 1. DIMENSIONES ESTATICAS / CATALOGO
INSERT INTO glympho_dw.dim_categoria_psqi
    (categoria_psqi, clasificacion_dicotomica, rango_puntaje, escala_tipo, orden)
VALUES
    ('Buena calidad (0-5)', 'Buen dormidor', '0-5', 'Ordinal (0-21)', 1),
    ('Mala calidad leve/moderada (6-10)', 'Mal dormidor', '6-10', 'Ordinal (0-21)', 2),
    ('Bastante mala (11-15)', 'Mal dormidor', '11-15', 'Ordinal (0-21)', 3),
    ('Mala calidad severa (16-21)', 'Mal dormidor', '16-21', 'Ordinal (0-21)', 4)
ON CONFLICT (categoria_psqi) DO NOTHING;

INSERT INTO glympho_dw.dim_componente_psqi
    (componente_id_oltp, codigo, nombre_componente, dominio_sueno, escala_max)
SELECT componente_id, codigo, nombre_componente, dominio_sueno, escala_max
FROM glympho_oltp.componente_psqi
ON CONFLICT (componente_id_oltp) DO UPDATE SET
    nombre_componente = EXCLUDED.nombre_componente,
    dominio_sueno     = EXCLUDED.dominio_sueno,
    escala_max        = EXCLUDED.escala_max;

INSERT INTO glympho_dw.dim_neuroimagen_roi
    (protocolo_id_oltp, roi_descripcion, param_adquisicion, pipeline, tipo_marcador)
SELECT protocolo_id, roi_descripcion, param_adquisicion, pipeline, tipo_marcador
FROM glympho_oltp.protocolo_dti
ON CONFLICT (protocolo_id_oltp) DO UPDATE SET
    roi_descripcion   = EXCLUDED.roi_descripcion,
    param_adquisicion = EXCLUDED.param_adquisicion,
    pipeline          = EXCLUDED.pipeline,
    tipo_marcador     = EXCLUDED.tipo_marcador;

INSERT INTO glympho_dw.dim_regla_decision
    (regla_id_oltp, codigo_regla, nombre_regla, umbral_condicion, severidad, tipo_recomendacion)
SELECT regla_id, codigo_regla, nombre_regla, umbral_condicion, severidad, tipo_recomendacion
FROM glympho_oltp.regla_decision
ON CONFLICT (regla_id_oltp) DO UPDATE SET
    codigo_regla       = EXCLUDED.codigo_regla,
    nombre_regla       = EXCLUDED.nombre_regla,
    umbral_condicion   = EXCLUDED.umbral_condicion,
    severidad          = EXCLUDED.severidad,
    tipo_recomendacion = EXCLUDED.tipo_recomendacion;

-- 2. DIMENSION PARTICIPANTE (conformada desde participante + carrera + facultad)
INSERT INTO glympho_dw.dim_participante
    (participante_id_oltp, codigo_anonimo, sexo, anio_nac, edad, rango_edad,
     ciclo_academico, carrera, facultad, codigo_facultad)
SELECT
    p.participante_id,
    p.codigo_anonimo,
    p.sexo,
    p.anio_nac,
    (EXTRACT(YEAR FROM CURRENT_DATE)::SMALLINT - p.anio_nac) AS edad,
    CASE
        WHEN (EXTRACT(YEAR FROM CURRENT_DATE)::INT - p.anio_nac) <= 19 THEN '17-19'
        WHEN (EXTRACT(YEAR FROM CURRENT_DATE)::INT - p.anio_nac) <= 22 THEN '20-22'
        WHEN (EXTRACT(YEAR FROM CURRENT_DATE)::INT - p.anio_nac) <= 25 THEN '23-25'
        ELSE '26+'
    END AS rango_edad,
    p.ciclo_academico,
    c.nombre_carrera,
    f.nombre_facultad,
    f.codigo_facultad
FROM glympho_oltp.participante p
JOIN glympho_oltp.carrera c ON c.carrera_id = p.carrera_id
JOIN glympho_oltp.facultad f ON f.facultad_id = c.facultad_id
ON CONFLICT (participante_id_oltp) DO UPDATE SET
    sexo            = EXCLUDED.sexo,
    anio_nac        = EXCLUDED.anio_nac,
    edad            = EXCLUDED.edad,
    rango_edad      = EXCLUDED.rango_edad,
    ciclo_academico = EXCLUDED.ciclo_academico,
    carrera         = EXCLUDED.carrera,
    facultad        = EXCLUDED.facultad,
    codigo_facultad = EXCLUDED.codigo_facultad;

-- 3. DIMENSION TIEMPO (todas las fechas unicas del OLTP)
INSERT INTO glympho_dw.dim_tiempo
    (fecha, dia_semana_num, dia_semana, es_fin_semana, semana_anio, mes, mes_nombre, semestre, anio)
SELECT DISTINCT
    f::DATE AS fecha,
    EXTRACT(ISODOW FROM f)::SMALLINT AS dia_semana_num,
    CASE EXTRACT(ISODOW FROM f)::INT
        WHEN 1 THEN 'Lunes' WHEN 2 THEN 'Martes' WHEN 3 THEN 'Miercoles'
        WHEN 4 THEN 'Jueves' WHEN 5 THEN 'Viernes' WHEN 6 THEN 'Sabado' ELSE 'Domingo'
    END AS dia_semana,
    (EXTRACT(ISODOW FROM f) >= 6) AS es_fin_semana,
    EXTRACT(WEEK FROM f)::SMALLINT AS semana_anio,
    EXTRACT(MONTH FROM f)::SMALLINT AS mes,
    CASE EXTRACT(MONTH FROM f)::INT
        WHEN 1 THEN 'Enero' WHEN 2 THEN 'Febrero' WHEN 3 THEN 'Marzo' WHEN 4 THEN 'Abril'
        WHEN 5 THEN 'Mayo' WHEN 6 THEN 'Junio' WHEN 7 THEN 'Julio' WHEN 8 THEN 'Agosto'
        WHEN 9 THEN 'Septiembre' WHEN 10 THEN 'Octubre' WHEN 11 THEN 'Noviembre' ELSE 'Diciembre'
    END AS mes_nombre,
    EXTRACT(YEAR FROM f)::TEXT || CASE WHEN EXTRACT(MONTH FROM f) <= 7 THEN '-I' ELSE '-II' END AS semestre,
    EXTRACT(YEAR FROM f)::SMALLINT AS anio
FROM (
    SELECT fecha_evaluacion AS f FROM glympho_oltp.evaluacion_psqi
    UNION
    SELECT fecha_resonancia AS f FROM glympho_oltp.medicion_dti_alps
    UNION
    SELECT fecha_generacion::DATE AS f FROM glympho_oltp.recomendacion_generada
) fechas
WHERE f IS NOT NULL
ON CONFLICT (fecha) DO NOTHING;

-- 4. DIMENSION INTERPRETACION IA (perfiles aprobados/rechazados + pendiente)
INSERT INTO glympho_dw.dim_interpretacion_ia (estado_validacion, modelo_llm, nivel_resumen)
SELECT DISTINCT estado_validacion, modelo_llm, nivel_resumen
FROM glympho_oltp.interpretacion_gemini
UNION
SELECT 'SIN_RESUMEN', 'pendiente', 'Individual'
ON CONFLICT (estado_validacion, modelo_llm, nivel_resumen) DO NOTHING;

-- 5. HECHO 1: hecho_evaluacion_psqi (5 medidas, delta longitudinal NULL-safe via LAG)
WITH ev_calc AS (
    SELECT
        e.evaluacion_id,
        e.fecha_evaluacion,
        e.participante_id,
        e.categoria_psqi,
        e.puntaje_global,
        e.es_mal_dormidor,
        LAG(e.puntaje_global) OVER (
            PARTITION BY e.participante_id ORDER BY e.fecha_evaluacion ASC, e.evaluacion_id ASC
        ) AS prev_psqi
    FROM glympho_oltp.evaluacion_psqi e
)
INSERT INTO glympho_dw.hecho_evaluacion_psqi (
    evaluacion_id_oltp, tiempo_key, participante_key, categoria_psqi_key,
    puntaje_global_psqi, indicador_mal_dormidor, cantidad_evaluaciones_psqi,
    delta_psqi_individual, indicador_evolucion_favorable_psqi, actualizado_en
)
SELECT
    ev.evaluacion_id,
    dt.tiempo_key,
    dp.participante_key,
    dcat.categoria_psqi_key,
    ev.puntaje_global,
    CASE WHEN ev.es_mal_dormidor THEN 1 ELSE 0 END,
    1,
    CASE WHEN ev.prev_psqi IS NOT NULL THEN (ev.puntaje_global - ev.prev_psqi)::SMALLINT ELSE NULL END AS delta_psqi,
    CASE
        WHEN ev.prev_psqi IS NULL THEN NULL
        WHEN (ev.puntaje_global - ev.prev_psqi) < 0 THEN 1
        ELSE 0
    END AS fav_psqi,
    NOW()
FROM ev_calc ev
JOIN glympho_dw.dim_tiempo dt ON dt.fecha = ev.fecha_evaluacion
JOIN glympho_dw.dim_participante dp ON dp.participante_id_oltp = ev.participante_id
JOIN glympho_dw.dim_categoria_psqi dcat ON dcat.categoria_psqi = ev.categoria_psqi
ON CONFLICT (evaluacion_id_oltp) DO UPDATE SET
    tiempo_key                         = EXCLUDED.tiempo_key,
    categoria_psqi_key                 = EXCLUDED.categoria_psqi_key,
    puntaje_global_psqi                = EXCLUDED.puntaje_global_psqi,
    indicador_mal_dormidor             = EXCLUDED.indicador_mal_dormidor,
    delta_psqi_individual              = EXCLUDED.delta_psqi_individual,
    indicador_evolucion_favorable_psqi = EXCLUDED.indicador_evolucion_favorable_psqi,
    actualizado_en                     = NOW();

-- 6. HECHO 2: hecho_detalle_componente_psqi (2 medidas en grano puro C1..C7)
INSERT INTO glympho_dw.hecho_detalle_componente_psqi (
    evaluacion_id_oltp, tiempo_key, participante_key, componente_psqi_key,
    puntaje_componente_psqi, indicador_componente_alterado, actualizado_en
)
SELECT
    e.evaluacion_id,
    dt.tiempo_key,
    dp.participante_key,
    dcomp.componente_psqi_key,
    pc.puntaje,
    CASE WHEN pc.puntaje >= 2 THEN 1 ELSE 0 END,
    NOW()
FROM glympho_oltp.puntaje_componente_psqi pc
JOIN glympho_oltp.evaluacion_psqi e ON e.evaluacion_id = pc.evaluacion_id
JOIN glympho_dw.dim_tiempo dt ON dt.fecha = e.fecha_evaluacion
JOIN glympho_dw.dim_participante dp ON dp.participante_id_oltp = e.participante_id
JOIN glympho_dw.dim_componente_psqi dcomp ON dcomp.componente_id_oltp = pc.componente_id
ON CONFLICT (evaluacion_id_oltp, componente_psqi_key) DO UPDATE SET
    puntaje_componente_psqi       = EXCLUDED.puntaje_componente_psqi,
    indicador_componente_alterado = EXCLUDED.indicador_componente_alterado,
    actualizado_en                = NOW();

-- 7. HECHO 3: hecho_limpieza_cerebral_alps (7 medidas, recalculo + delta NULL-safe via LAG)
WITH alps_base AS (
    SELECT
        m.alps_id,
        m.participante_id,
        m.protocolo_id,
        m.fecha_resonancia,
        ROUND(((m.dxx_proy + m.dxx_asoc) / 2.0)::NUMERIC, 4) AS dif_x,
        ROUND(((m.dyy_proy + m.dzz_asoc) / 2.0)::NUMERIC, 4) AS dif_yz,
        ROUND((((m.dxx_proy + m.dxx_asoc) / 2.0) / NULLIF((m.dyy_proy + m.dzz_asoc) / 2.0, 0))::NUMERIC, 4) AS alps_calc
    FROM glympho_oltp.medicion_dti_alps m
),
alps_lag AS (
    SELECT
        b.*,
        LAG(b.alps_calc) OVER (
            PARTITION BY b.participante_id ORDER BY b.fecha_resonancia ASC, b.alps_id ASC
        ) AS prev_alps
    FROM alps_base b
)
INSERT INTO glympho_dw.hecho_limpieza_cerebral_alps (
    alps_id_oltp, tiempo_key, participante_key, neuroimagen_roi_key,
    difusividad_perivascular_x, difusividad_referencia_yz, indice_dti_alps,
    indicador_alps_preservado, cantidad_mediciones_alps,
    delta_alps_individual, indicador_evolucion_favorable_alps, actualizado_en
)
SELECT
    a.alps_id,
    dt.tiempo_key,
    dp.participante_key,
    droi.neuroimagen_roi_key,
    a.dif_x,
    a.dif_yz,
    a.alps_calc,
    CASE WHEN a.alps_calc >= 1.30 THEN 1 ELSE 0 END,
    1,
    CASE WHEN a.prev_alps IS NOT NULL THEN ROUND((a.alps_calc - a.prev_alps)::NUMERIC, 4) ELSE NULL END,
    CASE
        WHEN a.prev_alps IS NULL THEN NULL
        WHEN (a.alps_calc - a.prev_alps) > 0 THEN 1
        ELSE 0
    END,
    NOW()
FROM alps_lag a
JOIN glympho_dw.dim_tiempo dt ON dt.fecha = a.fecha_resonancia
JOIN glympho_dw.dim_participante dp ON dp.participante_id_oltp = a.participante_id
JOIN glympho_dw.dim_neuroimagen_roi droi ON droi.protocolo_id_oltp = a.protocolo_id
ON CONFLICT (alps_id_oltp) DO UPDATE SET
    tiempo_key                         = EXCLUDED.tiempo_key,
    neuroimagen_roi_key                = EXCLUDED.neuroimagen_roi_key,
    difusividad_perivascular_x         = EXCLUDED.difusividad_perivascular_x,
    difusividad_referencia_yz          = EXCLUDED.difusividad_referencia_yz,
    indice_dti_alps                    = EXCLUDED.indice_dti_alps,
    indicador_alps_preservado          = EXCLUDED.indicador_alps_preservado,
    delta_alps_individual              = EXCLUDED.delta_alps_individual,
    indicador_evolucion_favorable_alps = EXCLUDED.indicador_evolucion_favorable_alps,
    actualizado_en                     = NOW();

-- 8. HECHO 4: hecho_recomendacion_ia (3 medidas: reglas + alertas criticas + auditoria Gemini)
INSERT INTO glympho_dw.hecho_recomendacion_ia (
    recomendacion_id_oltp, tiempo_key, participante_key, regla_decision_key,
    interpretacion_ia_key, cantidad_recomendaciones,
    cantidad_alertas_criticas, cantidad_interpretaciones_validadas, actualizado_en
)
SELECT
    rec.recomendacion_id,
    dt.tiempo_key,
    dp.participante_key,
    dreg.regla_decision_key,
    dia.interpretacion_ia_key,
    1,
    CASE WHEN rec.es_alerta_critica THEN 1 ELSE 0 END,
    CASE WHEN COALESCE(ia.estado_validacion, 'SIN_RESUMEN') = 'APROBADA' THEN 1 ELSE 0 END,
    NOW()
FROM glympho_oltp.recomendacion_generada rec
JOIN glympho_dw.dim_tiempo dt ON dt.fecha = rec.fecha_generacion::DATE
JOIN glympho_dw.dim_participante dp ON dp.participante_id_oltp = rec.participante_id
JOIN glympho_dw.dim_regla_decision dreg ON dreg.regla_id_oltp = rec.regla_id
LEFT JOIN LATERAL (
    SELECT ig.estado_validacion, ig.modelo_llm, ig.nivel_resumen
    FROM glympho_oltp.interpretacion_gemini ig
    WHERE ig.recomendacion_id = rec.recomendacion_id
       OR (ig.recomendacion_id IS NULL AND ig.participante_id = rec.participante_id)
       OR ig.participante_id = rec.participante_id
    ORDER BY COALESCE(ig.recomendacion_id = rec.recomendacion_id, FALSE) DESC, ig.fecha_generacion DESC
    LIMIT 1
) ia ON TRUE
JOIN glympho_dw.dim_interpretacion_ia dia
  ON dia.estado_validacion = COALESCE(ia.estado_validacion, 'SIN_RESUMEN')
 AND dia.modelo_llm        = COALESCE(ia.modelo_llm, 'pendiente')
 AND dia.nivel_resumen     = COALESCE(ia.nivel_resumen, 'Individual')
ON CONFLICT (recomendacion_id_oltp) DO UPDATE SET
    regla_decision_key                  = EXCLUDED.regla_decision_key,
    interpretacion_ia_key               = EXCLUDED.interpretacion_ia_key,
    cantidad_alertas_criticas         = EXCLUDED.cantidad_alertas_criticas,
    cantidad_interpretaciones_validadas = EXCLUDED.cantidad_interpretaciones_validadas,
    actualizado_en                      = NOW();

-- 9. BITACORA ETL
INSERT INTO glympho_dw.etl_ejecucion_log (origen, fin, estado, filas_leidas, filas_cargadas, filas_rechazadas)
VALUES (
    'sql_etl_script',
    NOW(),
    'completado',
    (SELECT COUNT(*) FROM glympho_oltp.evaluacion_psqi)
      + (SELECT COUNT(*) FROM glympho_oltp.medicion_dti_alps)
      + (SELECT COUNT(*) FROM glympho_oltp.recomendacion_generada),
    (SELECT COUNT(*) FROM glympho_dw.hecho_evaluacion_psqi)
      + (SELECT COUNT(*) FROM glympho_dw.hecho_detalle_componente_psqi)
      + (SELECT COUNT(*) FROM glympho_dw.hecho_limpieza_cerebral_alps)
      + (SELECT COUNT(*) FROM glympho_dw.hecho_recomendacion_ia),
    0
);

-- ============================================================================
-- GlymphoCare v2 - Consultas SQL Oficiales de los 5 KPIs (Data Mart Estrella)
-- Demostracion directa sin producto cartesiano sobre Amazon RDS (glympho_dw)
-- ============================================================================

-- KPI-01: Tasa de mala calidad del sueno (PSQI > 5) cortada por Facultad y Carrera
SELECT
    dp.facultad,
    dp.carrera,
    SUM(h.cantidad_evaluaciones_psqi) AS cantidad_evaluaciones_psqi,
    SUM(h.indicador_mal_dormidor)     AS malos_dormidores,
    ROUND(
        SUM(h.indicador_mal_dormidor) * 100.0
        / NULLIF(SUM(h.cantidad_evaluaciones_psqi), 0),
        2
    ) AS tasa_mala_calidad_pct,
    ROUND(AVG(h.puntaje_global_psqi)::numeric, 2) AS psqi_promedio
FROM glympho_dw.hecho_evaluacion_psqi h
JOIN glympho_dw.dim_participante dp ON dp.participante_key = h.participante_key
GROUP BY dp.facultad, dp.carrera
ORDER BY tasa_mala_calidad_pct DESC;

-- KPI-02: Tasa de evolucion individual favorable (NULL-safe en PSQI y DTI-ALPS)
SELECT
    COUNT(*) FILTER (WHERE h.indicador_evolucion_favorable_psqi IS NOT NULL) AS seguimientos_psqi,
    SUM(h.indicador_evolucion_favorable_psqi) AS evoluciones_favorables_psqi,
    ROUND(
        SUM(h.indicador_evolucion_favorable_psqi) * 100.0
        / NULLIF(COUNT(h.indicador_evolucion_favorable_psqi), 0),
        2
    ) AS tasa_evolucion_favorable_psqi_pct
FROM glympho_dw.hecho_evaluacion_psqi h;

SELECT
    COUNT(*) FILTER (WHERE a.indicador_evolucion_favorable_alps IS NOT NULL) AS seguimientos_alps,
    SUM(a.indicador_evolucion_favorable_alps) AS evoluciones_favorables_alps,
    ROUND(
        SUM(a.indicador_evolucion_favorable_alps) * 100.0
        / NULLIF(COUNT(a.indicador_evolucion_favorable_alps), 0),
        2
    ) AS tasa_evolucion_favorable_alps_pct
FROM glympho_dw.hecho_limpieza_cerebral_alps a;

-- KPI-03: Brecha de deterioro glinfatico (PSQI-ALPS) mediante cruce drill-across 1 a 1
WITH ult_psqi AS (
    SELECT DISTINCT ON (h.participante_key)
        h.participante_key,
        h.puntaje_global_psqi,
        h.indicador_mal_dormidor
    FROM glympho_dw.hecho_evaluacion_psqi h
    JOIN glympho_dw.dim_tiempo dt ON dt.tiempo_key = h.tiempo_key
    ORDER BY h.participante_key, dt.fecha DESC
),
ult_alps AS (
    SELECT DISTINCT ON (a.participante_key)
        a.participante_key,
        a.indice_dti_alps
    FROM glympho_dw.hecho_limpieza_cerebral_alps a
    JOIN glympho_dw.dim_tiempo dt ON dt.tiempo_key = a.tiempo_key
    ORDER BY a.participante_key, dt.fecha DESC
)
SELECT
    COUNT(*) AS n_participantes_emparejados,
    ROUND(AVG(ua.indice_dti_alps) FILTER (WHERE up.indicador_mal_dormidor = 0)::numeric, 4) AS alps_buen_dormidor,
    ROUND(AVG(ua.indice_dti_alps) FILTER (WHERE up.indicador_mal_dormidor = 1)::numeric, 4) AS alps_mal_dormidor,
    ROUND(
        (
            AVG(ua.indice_dti_alps) FILTER (WHERE up.indicador_mal_dormidor = 0)
            - AVG(ua.indice_dti_alps) FILTER (WHERE up.indicador_mal_dormidor = 1)
        )::numeric,
        4
    ) AS brecha_deterioro_glinfatico_kpi03,
    ROUND(CORR(up.puntaje_global_psqi, ua.indice_dti_alps)::numeric, 4) AS correlacion_r
FROM ult_psqi up
JOIN ult_alps ua ON ua.participante_key = up.participante_key;

-- KPI-04: Indice de funcion glinfatica preservada (ALPS >= 1.30) por protocolo DTI
SELECT
    r.pipeline,
    r.roi_descripcion,
    SUM(a.cantidad_mediciones_alps)   AS cantidad_mediciones_alps,
    SUM(a.indicador_alps_preservado)  AS mediciones_alps_preservadas,
    ROUND(
        SUM(a.indicador_alps_preservado) * 100.0
        / NULLIF(SUM(a.cantidad_mediciones_alps), 0),
        2
    ) AS tasa_alps_preservado_pct,
    ROUND(AVG(a.indice_dti_alps)::numeric, 4) AS indice_alps_promedio
FROM glympho_dw.hecho_limpieza_cerebral_alps a
JOIN glympho_dw.dim_neuroimagen_roi r ON r.neuroimagen_roi_key = a.neuroimagen_roi_key
GROUP BY r.pipeline, r.roi_descripcion
ORDER BY tasa_alps_preservado_pct DESC;

-- KPI-05: Tasa de alertas criticas de seguimiento y auditoria de Gemini
SELECT
    reg.codigo_regla,
    reg.severidad,
    ia.estado_validacion,
    SUM(f.cantidad_recomendaciones)            AS cantidad_recomendaciones,
    SUM(f.cantidad_alertas_criticas)           AS cantidad_alertas_criticas,
    SUM(f.cantidad_interpretaciones_validadas) AS interpretaciones_aprobadas,
    ROUND(
        SUM(f.cantidad_alertas_criticas) * 100.0
        / NULLIF(SUM(f.cantidad_recomendaciones), 0),
        2
    ) AS tasa_alertas_criticas_pct
FROM glympho_dw.hecho_recomendacion_ia f
JOIN glympho_dw.dim_regla_decision reg ON reg.regla_decision_key = f.regla_decision_key
JOIN glympho_dw.dim_interpretacion_ia ia ON ia.interpretacion_ia_key = f.interpretacion_ia_key
GROUP BY reg.codigo_regla, reg.severidad, ia.estado_validacion
ORDER BY cantidad_recomendaciones DESC;

-- Desglose obligatorio por Componente del PSQI (C1-C7) en su grano puro
SELECT
    dc.codigo,
    dc.nombre_componente,
    dc.dominio_sueno,
    COUNT(*) AS total_registros,
    ROUND(AVG(hd.puntaje_componente_psqi)::numeric, 2) AS puntaje_promedio_0_3,
    SUM(hd.indicador_componente_alterado) AS alterados_ge_2,
    ROUND(AVG(hd.indicador_componente_alterado) * 100.0, 1) AS pct_alterados
FROM glympho_dw.hecho_detalle_componente_psqi hd
JOIN glympho_dw.dim_componente_psqi dc ON dc.componente_psqi_key = hd.componente_psqi_key
GROUP BY dc.codigo, dc.nombre_componente, dc.dominio_sueno
ORDER BY dc.codigo;

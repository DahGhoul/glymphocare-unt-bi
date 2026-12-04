import React, { useEffect, useState } from 'react';
import type { EChartsOption } from 'echarts';
import { Sparkles, AlertTriangle, CheckCircle2 } from 'lucide-react';
import { EChartBox } from '../components/EChartBox';
import { FilterBar } from '../components/FilterBar';
import { KpiCard } from '../components/KpiCard';
import { useFilters } from '../context/FilterContext';
import { apiFetch, filtersToQuery } from '../services/api';
import type { AiInterpretation } from '../types/glympho';

const SEMAFORO_MAP: Record<string, { status: 'good' | 'warn' | 'bad' | 'neutral'; label: string }> = {
  verde: { status: 'good', label: 'Verde · Óptimo' },
  amarillo: { status: 'warn', label: 'Amarillo · Alerta' },
  rojo: { status: 'bad', label: 'Rojo · Crítico' },
  neutral: { status: 'neutral', label: 'Sin muestra' },
};

export const ExecutiveDashboardPage: React.FC = () => {
  const { filters } = useFilters();
  const [data, setData] = useState<any>(null);
  const [loading, setLoading] = useState(true);
  const [ai, setAi] = useState<AiInterpretation | null>(null);
  const [aiBusy, setAiBusy] = useState(false);

  useEffect(() => {
    setLoading(true);
    apiFetch(`/api/dashboard/executive${filtersToQuery(filters)}`)
      .then((res) => setData(res))
      .finally(() => setLoading(false));
  }, [filters]);

  const handleInterpretCohort = async () => {
    setAiBusy(true);
    try {
      const res = await apiFetch<AiInterpretation>('/api/ai/interpret', {
        method: 'POST',
        body: JSON.stringify({
          scope: 'cohort',
          facultad: filters.facultad || null,
        }),
      });
      setAi(res);
    } finally {
      setAiBusy(false);
    }
  };

  const k = data?.kpis;
  const byFac: any[] = data?.by_facultad || [];
  const timeline: any[] = data?.timeline || [];

  const facultyChartOption: EChartsOption = {
    tooltip: { trigger: 'axis' },
    legend: { data: ['% Mala calidad (PSQI > 5)', 'Índice DTI-ALPS'], top: 0, textStyle: { fontSize: 11 } },
    grid: { left: 45, right: 45, top: 46, bottom: 52 },
    xAxis: {
      type: 'category',
      data: byFac.map((f) => f.facultad),
      axisLabel: { fontSize: 11, interval: 0, rotate: 12 },
    },
    yAxis: [
      { type: 'value', name: '% PSQI > 5', min: 0, max: 100, axisLabel: { fontSize: 11 } },
      { type: 'value', name: 'DTI-ALPS', min: 1.0, max: 1.8, axisLabel: { fontSize: 11 } },
    ],
    series: [
      {
        name: '% Mala calidad (PSQI > 5)',
        type: 'bar',
        barMaxWidth: 34,
        data: byFac.map((f) => f.tasa_mala_calidad_pct),
        itemStyle: { color: '#0f766e', borderRadius: [3, 3, 0, 0] },
        label: {
          show: true,
          position: 'insideTop',
          distance: 6,
          formatter: '{c}%',
          fontSize: 10.5,
          fontWeight: 600,
          color: '#ffffff',
        },
      },
      {
        name: 'Índice DTI-ALPS',
        type: 'line',
        yAxisIndex: 1,
        smooth: false,
        symbolSize: 8,
        data: byFac.map((f) => f.alps_promedio),
        itemStyle: { color: '#3b4990' },
        lineStyle: { width: 2.5, color: '#3b4990' },
        label: {
          show: true,
          position: 'top',
          distance: 8,
          formatter: (p: any) => (p.value != null ? Number(p.value).toFixed(2) : ''),
          fontSize: 10.5,
          fontWeight: 600,
          color: '#3b4990',
          backgroundColor: 'rgba(255,255,255,0.9)',
          padding: [1, 3],
          borderRadius: 2,
        },
      },
    ],
  };

  const timelineChartOption: EChartsOption = {
    tooltip: { trigger: 'axis' },
    legend: { data: ['PSQI promedio', 'DTI-ALPS promedio'], top: 0, textStyle: { fontSize: 11 } },
    grid: { left: 42, right: 48, top: 44, bottom: 32 },
    xAxis: { type: 'category', data: timeline.map((t) => t.periodo), axisLabel: { fontSize: 11 } },
    yAxis: [
      { type: 'value', name: 'PSQI (0-21)', min: 0, max: 14, axisLabel: { fontSize: 11 } },
      { type: 'value', name: 'DTI-ALPS', min: 1.1, max: 1.75, axisLabel: { fontSize: 11 } },
    ],
    series: [
      {
        name: 'PSQI promedio',
        type: 'line',
        symbolSize: 8,
        data: timeline.map((t) => t.psqi_promedio),
        itemStyle: { color: '#b45309' },
        lineStyle: { width: 2.5 },
        label: {
          show: true,
          position: 'top',
          distance: 8,
          formatter: (p: any) => (p.value != null ? Number(p.value).toFixed(1) : ''),
          fontSize: 11,
          fontWeight: 600,
          color: '#b45309',
        },
      },
      {
        name: 'DTI-ALPS promedio',
        type: 'line',
        yAxisIndex: 1,
        symbolSize: 8,
        data: timeline.map((t) => t.alps_promedio),
        itemStyle: { color: '#0f766e' },
        lineStyle: { width: 2.5 },
        label: {
          show: true,
          position: 'bottom',
          distance: 8,
          formatter: (p: any) => (p.value != null ? Number(p.value).toFixed(3) : ''),
          fontSize: 11,
          fontWeight: 600,
          color: '#0f766e',
        },
      },
    ],
  };

  return (
    <div>
      <div className="flex flex-wrap items-end justify-between gap-3 mb-3">
        <div>
          <h1 className="text-[20px] font-bold text-[#14202b]">
            Dashboard Ejecutivo · Calidad del Sueño (PSQI) y Limpieza Cerebral (DTI-ALPS)
          </h1>
          <p className="text-[13px] text-[#5a6877]">
            Cohorte universitaria UNT en vivo desde Amazon RDS (glympho_dw · 4 hechos estrella, sin modelos predictivos).
          </p>
        </div>
        {data && (
          <div className="text-[12px] font-mono-num text-[#5a6877] bg-white border border-[#dce2ea] rounded px-3 py-1.5">
            n = <strong>{data.n_participantes}</strong> estudiantes ·{' '}
            <strong>{data.total_evaluaciones_psqi}</strong> PSQI ·{' '}
            <strong>{data.total_mediciones_alps}</strong> DTI-ALPS
          </div>
        )}
      </div>

      <FilterBar />

      {loading && !data ? (
        <div className="p-8 text-center text-[13px] text-[#5a6877] bg-white border border-[#dce2ea] rounded-lg">
          Consultando Data Mart estrella en Amazon RDS...
        </div>
      ) : k && (
        <>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3 mb-4">
            <KpiCard
              label="KPI-01 · Mala Calidad (PSQI > 5)"
              value={k.kpi_01.valor}
              unit="%"
              thresholdLabel={SEMAFORO_MAP[k.kpi_01.estado]?.label || 'KPI-01'}
              status={SEMAFORO_MAP[k.kpi_01.estado]?.status || 'neutral'}
              detail={k.kpi_01.detalle}
            />
            <KpiCard
              label="KPI-02 · Evolución Favorable"
              value={k.kpi_02.valor_psqi != null ? `${k.kpi_02.valor_psqi}% / ${k.kpi_02.valor_alps ?? '–'}%` : '–'}
              thresholdLabel={SEMAFORO_MAP[k.kpi_02.estado]?.label || 'KPI-02'}
              status={SEMAFORO_MAP[k.kpi_02.estado]?.status || 'neutral'}
              detail={k.kpi_02.detalle}
            />
            <KpiCard
              label="KPI-03 · Brecha Glinfática"
              value={k.kpi_03.valor}
              unit={k.kpi_03.spearman_rho != null ? `ρ=${k.kpi_03.spearman_rho}` : ''}
              thresholdLabel={SEMAFORO_MAP[k.kpi_03.estado]?.label || 'KPI-03'}
              status={SEMAFORO_MAP[k.kpi_03.estado]?.status || 'neutral'}
              detail={k.kpi_03.detalle}
            />
            <KpiCard
              label="KPI-04 · ALPS Preservado (≥1.30)"
              value={k.kpi_04.valor}
              unit="%"
              thresholdLabel={SEMAFORO_MAP[k.kpi_04.estado]?.label || 'KPI-04'}
              status={SEMAFORO_MAP[k.kpi_04.estado]?.status || 'neutral'}
              detail={k.kpi_04.detalle}
            />
            <KpiCard
              label="KPI-05 · Alertas Críticas"
              value={k.kpi_05.valor}
              unit="%"
              thresholdLabel={SEMAFORO_MAP[k.kpi_05.estado]?.label || 'KPI-05'}
              status={SEMAFORO_MAP[k.kpi_05.estado]?.status || 'neutral'}
              detail={k.kpi_05.detalle}
            />
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-4 mb-4">
            {byFac.length > 0 && (
              <EChartBox
                title="Comparativa por Facultad (PSQI > 5 vs. DTI-ALPS)"
                subtitle="Corte dimensional de KPI-01 y KPI-04 entre facultades universitarias UNT."
                option={facultyChartOption}
                height={285}
                provenance="Hechos: hecho_evaluacion_psqi + hecho_limpieza_cerebral_alps"
              />
            )}

            {timeline.length > 0 && (
              <EChartBox
                title="Tendencia Longitudinal de Cohorte"
                subtitle="Evolución periódica de PSQI global (0–21) y marcador subrogado DTI-ALPS."
                option={timelineChartOption}
                height={285}
                provenance="Dimensión: dim_tiempo (Sep – Nov 2026)"
              />
            )}
          </div>

          {(data?.insights || []).length > 0 && (
            <div className="bg-white border border-[#dce2ea] rounded-lg p-4 mb-4">
              <div className="flex flex-wrap items-center justify-between gap-2 mb-2.5">
                <div>
                  <h2 className="text-[14px] font-semibold text-[#14202b]">
                    Hallazgos Automáticos BI (Insights de Cohorte)
                  </h2>
                  <p className="text-[12px] text-[#5a6877]">
                    Síntesis cuantitativa generada directamente desde los agregados del Data Mart sobre los filtros activos.
                  </p>
                </div>
              </div>
              <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                {(data.insights as any[]).map((ins, idx) => (
                  <div
                    key={idx}
                    className={`p-3 rounded-lg border-l-4 border border-[#e2e8f0] bg-[#f8fafc] ${
                      ins.tipo === 'warn' ? 'border-l-[#b45309]' : 'border-l-[#0f766e]'
                    }`}
                  >
                    <div className="text-[12.5px] font-semibold text-[#14202b]">{ins.titulo}</div>
                    <p className="text-[12px] text-[#475569] mt-0.5 leading-relaxed">{ins.detalle}</p>
                  </div>
                ))}
              </div>
            </div>
          )}

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
            <div className="bg-white border border-[#dce2ea] rounded-lg p-4">
              <div className="flex items-center justify-between mb-3">
                <div>
                  <h2 className="text-[14px] font-semibold text-[#14202b]">
                    Motor de Reglas Deterministas Activas
                  </h2>
                  <p className="text-[12px] text-[#5a6877]">
                    Disparos reales if-then derivados de KPIs (sin aprendizaje automático).
                  </p>
                </div>
              </div>
              <div className="space-y-2">
                {(data?.rules_summary || []).map((r: any) => (
                  <div
                    key={r.codigo_regla}
                    className="flex items-start justify-between gap-3 p-2.5 rounded border border-[#eef2f6] bg-[#f8fafc]"
                  >
                    <div className="min-w-0">
                      <div className="flex items-center gap-2">
                        <span className="font-mono-num text-[11px] font-semibold text-[#0f766e]">
                          {r.codigo_regla}
                        </span>
                        <span className="text-[12.5px] font-semibold text-[#14202b]">
                          {r.nombre_regla}
                        </span>
                      </div>
                      <p className="text-[12px] text-[#5a6877] mt-0.5">{r.texto_recomendacion}</p>
                    </div>
                    <div className="text-right shrink-0">
                      <span
                        className={`inline-block text-[10.5px] font-semibold px-2 py-0.5 rounded border ${
                          r.severidad === 'Critica'
                            ? 'bg-[#fef2f2] text-[#b91c1c] border-[#fecaca]'
                            : r.severidad === 'Moderada'
                            ? 'bg-[#fffbeb] text-[#b45309] border-[#fde68a]'
                            : 'bg-[#eef2ff] text-[#3b4990] border-[#c7d2fe]'
                        }`}
                      >
                        {r.severidad}
                      </span>
                      <div className="text-[11px] font-mono-num text-[#5a6877] mt-1">
                        {r.disparos} casos
                      </div>
                    </div>
                  </div>
                ))}
              </div>
            </div>

            <div className="bg-white border border-[#dce2ea] rounded-lg p-4 flex flex-col justify-between">
              <div>
                <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
                  <div>
                    <h2 className="text-[14px] font-semibold text-[#14202b]">
                      Interpretación Acotada con Google Gemini
                    </h2>
                    <p className="text-[12px] text-[#5a6877]">
                      Traduce únicamente los KPIs calculados y reglas activas (validada y persistida).
                    </p>
                  </div>
                  <button
                    type="button"
                    disabled={aiBusy}
                    onClick={handleInterpretCohort}
                    className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded bg-[#0f766e] hover:bg-[#0d625b] text-white text-[12.5px] font-semibold cursor-pointer disabled:opacity-60"
                  >
                    <Sparkles size={14} />
                    {aiBusy ? 'Interpretando...' : 'Interpretar con Gemini'}
                  </button>
                </div>

                {ai ? (
                  <div className="space-y-2.5 text-[12.5px]">
                    <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] font-mono-num bg-[#f8fafc] border border-[#dce2ea] rounded px-2.5 py-1.5">
                      <span>Motor: <strong>{ai.provider_used}</strong></span>
                      <span className="inline-flex items-center gap-1 text-[#15803d] font-semibold">
                        <CheckCircle2 size={13} /> {ai.estado_validacion}
                      </span>
                    </div>
                    <div className="p-2.5 rounded border border-[#dce2ea] bg-[#f8fafc]">
                      <div className="text-[10.5px] font-semibold uppercase tracking-wide text-[#0f766e] mb-0.5">
                        Resumen Ejecutivo
                      </div>
                      <p className="text-[#14202b] leading-relaxed">{ai.resumen_ejecutivo}</p>
                    </div>
                    <div className="grid grid-cols-1 md:grid-cols-2 gap-2.5">
                      <div className="p-2.5 rounded border border-[#fde68a] bg-[#fffbeb]">
                        <div className="text-[10.5px] font-semibold uppercase tracking-wide text-[#b45309] mb-0.5">
                          Componentes PSQI Críticos
                        </div>
                        <p className="text-[#334155] leading-relaxed">{ai.componentes_psqi_criticos}</p>
                      </div>
                      <div className="p-2.5 rounded border border-[#c7d2fe] bg-[#eef2ff]">
                        <div className="text-[10.5px] font-semibold uppercase tracking-wide text-[#3b4990] mb-0.5">
                          Lectura DTI-ALPS
                        </div>
                        <p className="text-[#334155] leading-relaxed">{ai.lectura_dti_alps}</p>
                      </div>
                    </div>
                    <div className="p-2.5 rounded border border-[#dce2ea] bg-white">
                      <div className="text-[10.5px] font-semibold uppercase tracking-wide text-[#14202b] mb-1.5">
                        Plan de Acción Sugerido
                      </div>
                      <ol className="space-y-1.5">
                        {ai.plan_accion.map((step, i) => (
                          <li key={i} className="flex items-start gap-2 text-[#334155]">
                            <span className="inline-flex items-center justify-center w-5 h-5 rounded-full bg-[#e6f4f3] text-[#0f766e] font-mono-num text-[11px] font-bold shrink-0 mt-0.5">
                              {i + 1}
                            </span>
                            <span className="leading-relaxed">{step}</span>
                          </li>
                        ))}
                      </ol>
                    </div>
                    <div className="flex items-start gap-1.5 p-2 rounded bg-[#fffbeb] border border-[#fde68a] text-[11px] text-[#92400e]">
                      <AlertTriangle size={13} className="shrink-0 mt-0.5" />
                      <span>{ai.aviso_no_clinico}</span>
                    </div>
                  </div>
                ) : (
                  <div className="p-6 text-center text-[12.5px] text-[#5a6877] border border-dashed border-[#cbd5e1] rounded bg-[#f8fafc]">
                    Haz clic en <strong>Interpretar con Gemini</strong> para generar un resumen ejecutivo validado sobre los filtros activos ({filters.facultad || 'toda la cohorte'}).
                  </div>
                )}
              </div>
            </div>
          </div>
        </>
      )}
    </div>
  );
};

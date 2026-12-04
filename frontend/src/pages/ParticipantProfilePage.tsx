import React, { useEffect, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import type { EChartsOption } from 'echarts';
import { Sparkles, CheckCircle2, AlertTriangle, Info } from 'lucide-react';
import { EChartBox } from '../components/EChartBox';
import { useAuth } from '../context/AuthContext';
import { apiFetch } from '../services/api';
import type { AiInterpretation, RuleAlert } from '../types/glympho';

const COMP_SHORT_LABELS: Record<string, string> = {
  C1: 'C1 Cal.',
  C2: 'C2 Lat.',
  C3: 'C3 Dur.',
  C4: 'C4 Efic.',
  C5: 'C5 Pert.',
  C6: 'C6 Med.',
  C7: 'C7 Diur.',
};

interface StructuredBlockProps {
  structured: {
    resumen_ejecutivo?: string;
    componentes_psqi_criticos?: string;
    lectura_dti_alps?: string;
    plan_accion?: string[];
    aviso_no_clinico?: string;
  };
  providerLabel: string;
  statusLabel: string;
  timestamp?: string;
}

const StructuredAiCard: React.FC<StructuredBlockProps> = ({
  structured,
  providerLabel,
  statusLabel,
  timestamp,
}) => (
  <div className="space-y-2.5 p-3 rounded-lg border border-[#dce2ea] bg-[#f8fafc] text-[12px]">
    <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] font-mono-num">
      <span className="font-semibold text-[#14202b]">{providerLabel}</span>
      <div className="flex items-center gap-2">
        {timestamp && <span className="text-[#5a6877]">{timestamp}</span>}
        <span className="inline-flex items-center gap-1 text-[#15803d] font-semibold">
          <CheckCircle2 size={13} /> {statusLabel}
        </span>
      </div>
    </div>

    {structured.resumen_ejecutivo && (
      <div className="p-2.5 rounded border border-[#dce2ea] bg-white">
        <div className="text-[10.5px] font-semibold uppercase tracking-wide text-[#0f766e] mb-0.5">
          Resumen Ejecutivo
        </div>
        <p className="text-[#14202b] leading-relaxed">{structured.resumen_ejecutivo}</p>
      </div>
    )}

    <div className="grid grid-cols-1 md:grid-cols-2 gap-2">
      {structured.componentes_psqi_criticos && (
        <div className="p-2.5 rounded border border-[#fde68a] bg-[#fffbeb]">
          <div className="text-[10.5px] font-semibold uppercase tracking-wide text-[#b45309] mb-0.5">
            Componentes PSQI
          </div>
          <p className="text-[#334155] leading-relaxed">{structured.componentes_psqi_criticos}</p>
        </div>
      )}
      {structured.lectura_dti_alps && (
        <div className="p-2.5 rounded border border-[#c7d2fe] bg-[#eef2ff]">
          <div className="text-[10.5px] font-semibold uppercase tracking-wide text-[#3b4990] mb-0.5">
            Lectura DTI-ALPS
          </div>
          <p className="text-[#334155] leading-relaxed">{structured.lectura_dti_alps}</p>
        </div>
      )}
    </div>

    {structured.plan_accion && structured.plan_accion.length > 0 && (
      <div className="p-2.5 rounded border border-[#dce2ea] bg-white">
        <div className="text-[10.5px] font-semibold uppercase tracking-wide text-[#14202b] mb-1">
          Recomendaciones / Plan de Acción ({structured.plan_accion.length})
        </div>
        <ol className="space-y-1">
          {structured.plan_accion.map((step, idx) => (
            <li key={idx} className="flex items-start gap-2 text-[#334155]">
              <span className="inline-flex items-center justify-center w-4 h-4 rounded-full bg-[#e6f4f3] text-[#0f766e] font-mono-num text-[10px] font-bold shrink-0 mt-0.5">
                {idx + 1}
              </span>
              <span className="leading-relaxed">{step}</span>
            </li>
          ))}
        </ol>
      </div>
    )}

    {structured.aviso_no_clinico && (
      <div className="flex items-start gap-1.5 text-[11px] text-[#92400e] pt-0.5">
        <AlertTriangle size={12} className="shrink-0 mt-0.5" />
        <span>{structured.aviso_no_clinico}</span>
      </div>
    )}
  </div>
);

export const ParticipantProfilePage: React.FC = () => {
  const { user } = useAuth();
  const [searchParams, setSearchParams] = useSearchParams();
  const urlCode = searchParams.get('codigo');

  const [list, setList] = useState<any[]>([]);
  const [listFilter, setListFilter] = useState<'all' | 'crit' | 'worsened'>('all');
  const [selectedCode, setSelectedCode] = useState(
    user?.participante_codigo || urlCode || 'UNT-001'
  );
  const [detail, setDetail] = useState<any>(null);
  const [ai, setAi] = useState<AiInterpretation | null>(null);
  const [aiBusy, setAiBusy] = useState(false);

  useEffect(() => {
    apiFetch<any[]>('/api/dashboard/participants')
      .then((rows) => {
        setList(rows);
        if (user?.participante_codigo) {
          setSelectedCode(user.participante_codigo);
        } else if (urlCode && rows.some((r) => r.codigo === urlCode)) {
          setSelectedCode(urlCode);
        } else if (rows.length > 0 && !rows.some((r) => r.codigo === selectedCode)) {
          setSelectedCode(rows[0].codigo);
        }
      })
      .catch(() => {});
  }, [user, urlCode]);

  const loadDetail = (cod: string, clearAi = true) => {
    if (clearAi) setAi(null);
    apiFetch(`/api/dashboard/participants/${cod}`)
      .then(setDetail)
      .catch(() => {});
  };

  useEffect(() => {
    if (selectedCode) loadDetail(selectedCode, true);
  }, [selectedCode]);

  const handleSelectChange = (cod: string) => {
    setSelectedCode(cod);
    if (user?.rol !== 'participante') {
      setSearchParams({ codigo: cod }, { replace: true });
    }
  };

  const handleFilterChange = (nextFilter: 'all' | 'crit' | 'worsened') => {
    setListFilter(nextFilter);
    const nextList = list.filter((p) => {
      if (nextFilter === 'crit') return (p.alertas_criticas ?? 0) > 0;
      if (nextFilter === 'worsened') return (p.delta_psqi ?? 0) > 0;
      return true;
    });
    if (nextList.length > 0 && !nextList.some((p) => p.codigo === selectedCode)) {
      handleSelectChange(nextList[0].codigo);
    }
  };

  const handleInterpretParticipant = async () => {
    setAiBusy(true);
    try {
      const res = await apiFetch<AiInterpretation>('/api/ai/interpret', {
        method: 'POST',
        body: JSON.stringify({ scope: 'participant', codigo: selectedCode }),
      });
      setAi(res);
      loadDetail(selectedCode, false);
    } finally {
      setAiBusy(false);
    }
  };

  const critCount = list.filter((p) => (p.alertas_criticas ?? 0) > 0).length;
  const worsenedCount = list.filter((p) => (p.delta_psqi ?? 0) > 0).length;
  const filteredList = list.filter((p) => {
    if (listFilter === 'crit') return (p.alertas_criticas ?? 0) > 0;
    if (listFilter === 'worsened') return (p.delta_psqi ?? 0) > 0;
    return true;
  });

  const psqiHist: any[] = detail?.psqi_history || [];
  const alpsHist: any[] = detail?.alps_history || [];
  const c1c7: any[] = detail?.c1_c7_comparison || [];
  const alerts: RuleAlert[] = detail?.alerts || [];
  const insights: any[] = detail?.individual_insights || [];
  const aiHistory: any[] = detail?.ai_history || [];

  const allDates = Array.from(
    new Set([...psqiHist.map((p) => p.fecha), ...alpsHist.map((a) => a.fecha)])
  ).sort();
  const psqiMap = Object.fromEntries(psqiHist.map((p) => [p.fecha, p.psqi_global]));
  const alpsMap = Object.fromEntries(alpsHist.map((a) => [a.fecha, a.indice_alps]));

  const trajectoryOption: EChartsOption = {
    tooltip: { trigger: 'axis' },
    legend: { data: ['PSQI Global (0–21)', 'Índice DTI-ALPS'], top: 0, textStyle: { fontSize: 11 } },
    grid: { left: 45, right: 48, top: 38, bottom: 32 },
    xAxis: { type: 'category', data: allDates, axisLabel: { fontSize: 11 } },
    yAxis: [
      { type: 'value', name: 'PSQI', min: 0, max: 21, axisLabel: { fontSize: 11 } },
      { type: 'value', name: 'DTI-ALPS', min: 0.9, max: 2.0, axisLabel: { fontSize: 11 } },
    ],
    series: [
      {
        name: 'PSQI Global (0–21)',
        type: 'line',
        connectNulls: true,
        symbolSize: 9,
        data: allDates.map((d) => psqiMap[d] ?? null),
        itemStyle: { color: '#b45309' },
        lineStyle: { width: 2.5 },
        label: {
          show: true,
          position: 'top',
          formatter: (p: any) => (p.value != null ? `${p.value}` : ''),
          fontSize: 11,
          fontWeight: 600,
          color: '#b45309',
        },
      },
      {
        name: 'Índice DTI-ALPS',
        type: 'line',
        yAxisIndex: 1,
        connectNulls: true,
        symbolSize: 9,
        data: allDates.map((d) => alpsMap[d] ?? null),
        itemStyle: { color: '#0f766e' },
        lineStyle: { width: 2.5 },
        label: {
          show: true,
          position: 'bottom',
          formatter: (p: any) => (p.value != null ? Number(p.value).toFixed(3) : ''),
          fontSize: 11,
          fontWeight: 600,
          color: '#0f766e',
        },
      },
    ],
  };

  const compsOption: EChartsOption = {
    tooltip: {
      trigger: 'axis',
      formatter: (params: any) => {
        const items = Array.isArray(params) ? params : [params];
        const idx = items[0]?.dataIndex ?? 0;
        const comp = c1c7[idx];
        const title = comp ? `${comp.codigo} · ${comp.nombre}` : items[0]?.name;
        const lines = items.map((it: any) => `${it.seriesName}: <b>${it.value}</b> / 3`);
        return [title, ...lines].join('<br/>');
      },
    },
    legend: { data: ['Medición Inicial', 'Última Medición'], top: 0, textStyle: { fontSize: 11 } },
    grid: { left: 40, right: 20, top: 36, bottom: 38 },
    xAxis: {
      type: 'category',
      data: c1c7.map((c) => COMP_SHORT_LABELS[c.codigo] || c.codigo),
      axisLabel: { fontSize: 10.5, interval: 0 },
    },
    yAxis: { type: 'value', min: 0, max: 3, interval: 1, name: 'Puntaje (0-3)' },
    series: [
      {
        name: 'Medición Inicial',
        type: 'bar',
        data: c1c7.map((c) => c.inicial ?? 0),
        itemStyle: { color: '#94a3b8', borderRadius: [3, 3, 0, 0] },
        label: { show: true, position: 'top', fontSize: 10.5, fontWeight: 600, color: '#64748b' },
      },
      {
        name: 'Última Medición',
        type: 'bar',
        data: c1c7.map((c) => c.actual ?? 0),
        itemStyle: { color: '#0f766e', borderRadius: [3, 3, 0, 0] },
        label: { show: true, position: 'top', fontSize: 10.5, fontWeight: 600, color: '#0f766e' },
      },
    ],
  };

  return (
    <div>
      <div className="flex flex-wrap items-end justify-between gap-3 mb-3">
        <div>
          <h1 className="text-[20px] font-bold text-[#14202b]">
            Evolución Individual Longitudinal (KPI-02) e Interpretación IA
          </h1>
          <p className="text-[13px] text-[#5a6877]">
            Trayectoria por estudiante anonimizado (primera vs. última medición PSQI C1–C7 y DTI-ALPS), hallazgos clínicos y auditoría Gemini.
          </p>
        </div>

        <select
          value={selectedCode}
          disabled={user?.rol === 'participante'}
          onChange={(e) => handleSelectChange(e.target.value)}
          className="text-[12.5px] font-mono-num border border-[#dce2ea] rounded px-3 py-1.5 bg-white text-[#14202b] max-w-full"
        >
          {filteredList.map((p) => (
            <option key={p.codigo} value={p.codigo}>
              {p.codigo} · {p.facultad} | PSQI {p.psqi_global ?? '–'} (Δ
              {p.delta_psqi != null ? (p.delta_psqi > 0 ? `+${p.delta_psqi}` : p.delta_psqi) : '0'}) | ALPS{' '}
              {p.indice_alps != null ? p.indice_alps.toFixed(2) : '–'}
              {p.alertas_criticas > 0 ? ` [${p.alertas_criticas} CRÍT]` : ''}
            </option>
          ))}
        </select>
      </div>

      {user?.rol !== 'participante' && list.length > 0 && (
        <div className="flex flex-wrap items-center gap-2 mb-3 text-[12px]">
          <span className="text-[#5a6877] font-medium">Filtro rápido:</span>
          <button
            type="button"
            onClick={() => handleFilterChange('all')}
            className={`px-2.5 py-1 rounded border cursor-pointer ${
              listFilter === 'all'
                ? 'bg-[#0f766e] text-white border-[#0f766e]'
                : 'bg-white text-[#334155] border-[#dce2ea] hover:bg-[#f8fafc]'
            }`}
          >
            Todos ({list.length})
          </button>
          <button
            type="button"
            onClick={() => handleFilterChange('crit')}
            className={`px-2.5 py-1 rounded border cursor-pointer ${
              listFilter === 'crit'
                ? 'bg-[#b91c1c] text-white border-[#b91c1c]'
                : 'bg-white text-[#b91c1c] border-[#fecaca] hover:bg-[#fef2f2]'
            }`}
          >
            Con alertas críticas ({critCount})
          </button>
          <button
            type="button"
            onClick={() => handleFilterChange('worsened')}
            className={`px-2.5 py-1 rounded border cursor-pointer ${
              listFilter === 'worsened'
                ? 'bg-[#b45309] text-white border-[#b45309]'
                : 'bg-white text-[#b45309] border-[#fde68a] hover:bg-[#fffbeb]'
            }`}
          >
            Empeoraron ΔPSQI &gt; 0 ({worsenedCount})
          </button>
        </div>
      )}

      {detail && (
        <>
          <div className="grid grid-cols-2 lg:grid-cols-5 gap-3 mb-2.5">
            <div className="bg-white border border-[#dce2ea] rounded-lg p-3">
              <div className="text-[11px] uppercase text-[#5a6877]">Participante</div>
              <div className="text-[18px] font-bold font-mono-num text-[#14202b]">{detail.participante.codigo}</div>
              <div className="text-[11px] text-[#5a6877] truncate">{detail.participante.facultad}</div>
            </div>
            <div className="bg-white border border-[#dce2ea] rounded-lg p-3">
              <div className="text-[11px] uppercase text-[#5a6877]">PSQI Actual</div>
              <div className={`text-[22px] font-bold font-mono-num ${(detail.kpis.PSQI ?? 0) > 5 ? 'text-[#b91c1c]' : 'text-[#0f766e]'}`}>
                {detail.kpis.PSQI ?? '–'} <span className="text-[12px] font-normal text-[#5a6877]">/ 21</span>
              </div>
              <div className="text-[11px] text-[#5a6877]">
                {detail.participante.categoria_psqi || ((detail.kpis.PSQI ?? 0) > 5 ? 'Mal dormidor (>5)' : 'Buen dormidor (<=5)')}
              </div>
            </div>
            <div className="bg-white border border-[#dce2ea] rounded-lg p-3">
              <div className="text-[11px] uppercase text-[#5a6877]">Δ PSQI Longitudinal</div>
              <div className={`text-[22px] font-bold font-mono-num ${(detail.kpis.DELTA_PSQI ?? 0) <= 0 ? 'text-[#0f766e]' : 'text-[#b91c1c]'}`}>
                {detail.kpis.DELTA_PSQI != null ? (detail.kpis.DELTA_PSQI > 0 ? `+${detail.kpis.DELTA_PSQI}` : detail.kpis.DELTA_PSQI) : '–'}
              </div>
              <div className="text-[11px] text-[#5a6877]">Negativo = mejoría</div>
            </div>
            <div className="bg-white border border-[#dce2ea] rounded-lg p-3">
              <div className="text-[11px] uppercase text-[#5a6877]">Índice DTI-ALPS Actual</div>
              <div className={`text-[22px] font-bold font-mono-num ${(detail.kpis.ALPS ?? 0) >= 1.3 ? 'text-[#0f766e]' : 'text-[#b45309]'}`}>
                {detail.kpis.ALPS != null ? detail.kpis.ALPS.toFixed(3) : '–'}
              </div>
              <div className="text-[11px] text-[#5a6877]">Meta &ge; 1.30 (P25={detail.kpis.ALPS_P25?.toFixed(2) ?? '–'})</div>
            </div>
            <div className="bg-white border border-[#dce2ea] rounded-lg p-3">
              <div className="text-[11px] uppercase text-[#5a6877]">Δ ALPS Longitudinal</div>
              <div className={`text-[22px] font-bold font-mono-num ${(detail.kpis.DELTA_ALPS ?? 0) >= 0 ? 'text-[#0f766e]' : 'text-[#b91c1c]'}`}>
                {detail.kpis.DELTA_ALPS != null ? (detail.kpis.DELTA_ALPS > 0 ? `+${detail.kpis.DELTA_ALPS.toFixed(3)}` : detail.kpis.DELTA_ALPS.toFixed(3)) : 'Sin 2ª MRI'}
              </div>
              <div className="text-[11px] text-[#5a6877]">Positivo = mejoría</div>
            </div>
          </div>

          <div className="mb-4 px-3 py-2 rounded-lg bg-[#f8fafc] border border-[#dce2ea] text-[12px] text-[#475569] flex flex-wrap gap-x-5 gap-y-1">
            <span><strong>Escuela:</strong> {detail.participante.carrera}</span>
            <span><strong>Edad:</strong> {detail.participante.edad} años ({detail.participante.rango_edad})</span>
            <span><strong>Sexo:</strong> {detail.participante.sexo}</span>
            <span><strong>Ciclo:</strong> {detail.participante.ciclo}°</span>
            <span><strong>Cortes PSQI:</strong> {psqiHist.length} · <strong>Cortes MRI-DTI:</strong> {alpsHist.length}</span>
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-4 mb-4">
            {allDates.length > 0 && (
              <EChartBox
                title="Evolución Temporal Individual (PSQI y DTI-ALPS)"
                subtitle={`Seguimiento longitudinal de ${detail.participante.codigo}`}
                option={trajectoryOption}
                height={280}
              />
            )}

            {c1c7.length > 0 && (
              <EChartBox
                title="Comparativa de Componentes C1–C7 (Inicial vs. Última)"
                subtitle="Identifica qué subescala mejoró o empeoró entre mediciones."
                option={compsOption}
                height={280}
              />
            )}
          </div>

          {insights.length > 0 && (
            <div className="bg-white border border-[#dce2ea] rounded-lg p-4 mb-4">
              <div className="mb-2.5">
                <div className="flex items-center gap-2">
                  <Info size={16} className="text-[#0f766e]" />
                  <h2 className="text-[14px] font-semibold text-[#14202b]">
                    Hallazgos e Insights Individuales Automáticos (Diagnóstico BI Longitudinal)
                  </h2>
                </div>
                <p className="text-[12px] text-[#5a6877] mt-0.5">
                  Evaluación cuantitativa automática generada para cada participante (buen o mal dormidor).
                </p>
              </div>
              <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
                {insights.map((ins, i) => (
                  <div
                    key={i}
                    className={`p-3 rounded-lg border border-[#e2e8f0] border-l-4 bg-[#f8fafc] ${
                      ins.tipo === 'crit'
                        ? 'border-l-[#b91c1c]'
                        : ins.tipo === 'warn'
                        ? 'border-l-[#b45309]'
                        : 'border-l-[#0f766e]'
                    }`}
                  >
                    <div className="text-[12.5px] font-semibold text-[#14202b]">{ins.titulo}</div>
                    <p className="text-[12px] text-[#475569] mt-1 leading-relaxed">{ins.detalle}</p>
                  </div>
                ))}
              </div>
            </div>
          )}

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-4 mb-4">
            <div className="bg-white border border-[#dce2ea] rounded-lg p-4">
              <h2 className="text-[14px] font-semibold text-[#14202b] mb-2">
                Decisiones Automáticas del Motor de Reglas ({alerts.length})
              </h2>
              {alerts.length === 0 ? (
                <div className="p-3 rounded border border-[#bbf7d0] bg-[#ecfdf5]">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="text-[12.5px] font-semibold text-[#14202b]">
                      <span className="font-mono-num text-[#0f766e] mr-1.5">R-OPT</span>
                      Perfil en Rango Óptimo — Mantenimiento Preventivo
                    </span>
                    <span className="text-[10.5px] font-semibold px-2 py-0.5 rounded border bg-white text-[#15803d] border-[#86efac]">
                      Sin Riesgo / Óptimo
                    </span>
                  </div>
                  <div className="text-[11px] font-mono-num text-[#166534] mt-1">
                    PSQI={detail.kpis.PSQI ?? '–'} (&le; 5) · C1–C7 &lt; 2 · ALPS=
                    {detail.kpis.ALPS != null ? detail.kpis.ALPS.toFixed(3) : '–'} (&ge; P25=
                    {detail.kpis.ALPS_P25 != null ? detail.kpis.ALPS_P25.toFixed(2) : '–'}) · Sin deterioro reciente
                  </div>
                  <p className="text-[12px] text-[#1e293b] mt-1.5 leading-relaxed">
                    Ninguno de los 6 umbrales clínicos de riesgo fue superado. Se recomienda sostener horarios regulares de sueño, limitar pantallas antes de dormir y mantener seguimiento longitudinal cada 4 semanas.
                  </p>
                </div>
              ) : (
                <div className="space-y-2">
                  {alerts.map((a) => (
                    <div key={a.codigo_regla} className="p-2.5 rounded border border-[#eef2f6] bg-[#f8fafc]">
                      <div className="flex items-center justify-between gap-2">
                        <span className="text-[12.5px] font-semibold text-[#14202b]">
                          <span className="font-mono-num text-[#0f766e] mr-1.5">{a.codigo_regla}</span>
                          {a.nombre_regla}
                        </span>
                        <span className={`text-[10.5px] font-semibold px-2 py-0.5 rounded border ${
                          a.severidad === 'Critica'
                            ? 'bg-[#fef2f2] text-[#b91c1c] border-[#fecaca]'
                            : a.severidad === 'Moderada'
                            ? 'bg-[#fffbeb] text-[#b45309] border-[#fde68a]'
                            : 'bg-[#eef2ff] text-[#3b4990] border-[#c7d2fe]'
                        }`}>
                          {a.severidad}
                        </span>
                      </div>
                      <div className="text-[11px] font-mono-num text-[#5a6877] mt-0.5">Disparo: {a.valor_disparo}</div>
                      <p className="text-[12px] text-[#334155] mt-1">{a.texto_recomendacion}</p>
                    </div>
                  ))}
                </div>
              )}
            </div>

            <div className="bg-white border border-[#dce2ea] rounded-lg p-4">
              <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
                <div>
                  <h2 className="text-[14px] font-semibold text-[#14202b]">
                    Interpretación Individual (Google Gemini Auditado)
                  </h2>
                  <p className="text-[12px] text-[#5a6877]">
                    Registra automáticamente cada lectura estructurada en <span className="font-mono-num">interpretacion_gemini</span>.
                  </p>
                </div>
                <button
                  type="button"
                  disabled={aiBusy}
                  onClick={handleInterpretParticipant}
                  className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded bg-[#0f766e] hover:bg-[#0d625b] text-white text-[12.5px] font-semibold cursor-pointer disabled:opacity-60"
                >
                  <Sparkles size={14} />
                  {aiBusy ? 'Generando...' : 'Generar lectura IA'}
                </button>
              </div>

              {ai && (
                <div className="mb-3">
                  <StructuredAiCard
                    structured={ai}
                    providerLabel={`Última generación · ${ai.provider_used}`}
                    statusLabel={ai.estado_validacion}
                  />
                </div>
              )}

              <div className="text-[11.5px] font-semibold text-[#5a6877] mb-1.5">
                Historial auditado en Base de Datos ({aiHistory.length})
              </div>
              {aiHistory.length === 0 ? (
                <div className="p-4 text-center text-[12px] text-[#5a6877] border border-dashed border-[#cbd5e1] rounded bg-[#f8fafc]">
                  Aún no existen interpretaciones persistidas para {detail.participante.codigo}. Presiona <strong>Generar lectura IA</strong>.
                </div>
              ) : (
                <div className="space-y-2 max-h-[360px] overflow-y-auto pr-1">
                  {aiHistory.map((h: any) =>
                    h.structured ? (
                      <StructuredAiCard
                        key={h.interpretacion_id}
                        structured={h.structured}
                        providerLabel={h.modelo_llm}
                        statusLabel={h.estado_validacion}
                        timestamp={h.fecha_generacion.slice(0, 16).replace('T', ' ')}
                      />
                    ) : (
                      <div key={h.interpretacion_id} className="p-2.5 rounded border border-[#eef2f6] bg-[#f8fafc] text-[12px]">
                        <div className="flex justify-between font-mono-num text-[11px] text-[#5a6877] mb-1">
                          <span>{h.modelo_llm} · {h.estado_validacion}</span>
                          <span>{h.fecha_generacion.slice(0, 16).replace('T', ' ')}</span>
                        </div>
                        <p className="text-[#334155] whitespace-pre-line leading-relaxed">
                          {String(h.resumen_texto || '').replace(/\s*\|\s*/g, '\n')}
                        </p>
                      </div>
                    )
                  )}
                </div>
              )}
            </div>
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
            <div className="bg-white border border-[#dce2ea] rounded-lg p-4">
              <h2 className="text-[14px] font-semibold text-[#14202b] mb-2">
                Historial Completo PSQI por Componentes (C1–C7)
              </h2>
              <div className="overflow-x-auto">
                <table className="w-full text-[11.5px] border-collapse">
                  <thead>
                    <tr className="bg-[#f8fafc] border-b border-[#dce2ea] text-[#5a6877] text-left">
                      <th className="py-1.5 px-2">Fecha</th>
                      <th className="py-1.5 px-1 text-center">C1</th>
                      <th className="py-1.5 px-1 text-center">C2</th>
                      <th className="py-1.5 px-1 text-center">C3</th>
                      <th className="py-1.5 px-1 text-center">C4</th>
                      <th className="py-1.5 px-1 text-center">C5</th>
                      <th className="py-1.5 px-1 text-center">C6</th>
                      <th className="py-1.5 px-1 text-center">C7</th>
                      <th className="py-1.5 px-2 text-right">Global</th>
                      <th className="py-1.5 px-2 text-right">Δ</th>
                      <th className="py-1.5 px-2">Categoría</th>
                    </tr>
                  </thead>
                  <tbody>
                    {psqiHist.map((ev) => (
                      <tr key={ev.fecha} className="border-b border-[#f1f5f9] font-mono-num">
                        <td className="py-1.5 px-2 text-[#14202b]">{ev.fecha}</td>
                        {(['C1', 'C2', 'C3', 'C4', 'C5', 'C6', 'C7'] as const).map((code) => {
                          const val = ev.componentes?.[code] ?? 0;
                          return (
                            <td
                              key={code}
                              className={`py-1.5 px-1 text-center ${
                                val >= 2 ? 'font-bold text-[#b91c1c] bg-[#fef2f2]' : 'text-[#334155]'
                              }`}
                            >
                              {val}
                            </td>
                          );
                        })}
                        <td className={`py-1.5 px-2 text-right font-bold ${ev.es_mal_dormidor ? 'text-[#b91c1c]' : 'text-[#0f766e]'}`}>
                          {ev.psqi_global}
                        </td>
                        <td className={`py-1.5 px-2 text-right ${(ev.delta_psqi ?? 0) > 0 ? 'text-[#b91c1c]' : 'text-[#0f766e]'}`}>
                          {ev.delta_psqi != null ? (ev.delta_psqi > 0 ? `+${ev.delta_psqi}` : ev.delta_psqi) : '–'}
                        </td>
                        <td className="py-1.5 px-2 font-sans text-[#475569]">{ev.categoria_psqi}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>

            <div className="bg-white border border-[#dce2ea] rounded-lg p-4">
              <h2 className="text-[14px] font-semibold text-[#14202b] mb-2">
                Mediciones MRI-DTI y Tensor de Difusión (DTI-ALPS)
              </h2>
              <div className="overflow-x-auto">
                <table className="w-full text-[11.5px] border-collapse">
                  <thead>
                    <tr className="bg-[#f8fafc] border-b border-[#dce2ea] text-[#5a6877] text-left">
                      <th className="py-1.5 px-2">Fecha</th>
                      <th className="py-1.5 px-1.5 text-right">Dxx_proy</th>
                      <th className="py-1.5 px-1.5 text-right">Dxx_asoc</th>
                      <th className="py-1.5 px-1.5 text-right">Dyy_proy</th>
                      <th className="py-1.5 px-1.5 text-right">Dzz_asoc</th>
                      <th className="py-1.5 px-2 text-right">ALPS</th>
                      <th className="py-1.5 px-2 text-right">ΔALPS</th>
                      <th className="py-1.5 px-2">Pipeline</th>
                    </tr>
                  </thead>
                  <tbody>
                    {alpsHist.map((m) => (
                      <tr key={m.fecha} className="border-b border-[#f1f5f9] font-mono-num">
                        <td className="py-1.5 px-2 text-[#14202b]">{m.fecha}</td>
                        <td className="py-1.5 px-1.5 text-right">{m.dxx_proy != null ? m.dxx_proy.toFixed(3) : '–'}</td>
                        <td className="py-1.5 px-1.5 text-right">{m.dxx_asoc != null ? m.dxx_asoc.toFixed(3) : '–'}</td>
                        <td className="py-1.5 px-1.5 text-right">{m.dyy_proy != null ? m.dyy_proy.toFixed(3) : '–'}</td>
                        <td className="py-1.5 px-1.5 text-right">{m.dzz_asoc != null ? m.dzz_asoc.toFixed(3) : '–'}</td>
                        <td className={`py-1.5 px-2 text-right font-bold ${m.preservado ? 'text-[#0f766e]' : 'text-[#b45309]'}`}>
                          {m.indice_alps.toFixed(4)}
                        </td>
                        <td className={`py-1.5 px-2 text-right ${(m.delta_alps ?? 0) >= 0 ? 'text-[#0f766e]' : 'text-[#b91c1c]'}`}>
                          {m.delta_alps != null ? (m.delta_alps > 0 ? `+${m.delta_alps.toFixed(4)}` : m.delta_alps.toFixed(4)) : '–'}
                        </td>
                        <td className="py-1.5 px-2 font-sans text-[#475569]">{m.pipeline}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          </div>
        </>
      )}
    </div>
  );
};

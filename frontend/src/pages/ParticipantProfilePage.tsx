import React, { useEffect, useState } from 'react';
import type { EChartsOption } from 'echarts';
import { Sparkles, CheckCircle2, AlertTriangle } from 'lucide-react';
import { EChartBox } from '../components/EChartBox';
import { useAuth } from '../context/AuthContext';
import { apiFetch } from '../services/api';
import type { AiInterpretation, RuleAlert } from '../types/glympho';

export const ParticipantProfilePage: React.FC = () => {
  const { user } = useAuth();
  const [list, setList] = useState<any[]>([]);
  const [selectedCode, setSelectedCode] = useState(user?.participante_codigo || 'UNT-001');
  const [detail, setDetail] = useState<any>(null);
  const [ai, setAi] = useState<AiInterpretation | null>(null);
  const [aiBusy, setAiBusy] = useState(false);

  useEffect(() => {
    apiFetch<any[]>('/api/dashboard/participants')
      .then((rows) => {
        setList(rows);
        if (user?.participante_codigo) {
          setSelectedCode(user.participante_codigo);
        } else if (rows.length > 0 && !rows.some((r) => r.codigo === selectedCode)) {
          setSelectedCode(rows[0].codigo);
        }
      })
      .catch(() => {});
  }, [user]);

  const loadDetail = (cod: string) => {
    setAi(null);
    apiFetch(`/api/dashboard/participants/${cod}`)
      .then(setDetail)
      .catch(() => {});
  };

  useEffect(() => {
    if (selectedCode) loadDetail(selectedCode);
  }, [selectedCode]);

  const handleInterpretParticipant = async () => {
    setAiBusy(true);
    try {
      const res = await apiFetch<AiInterpretation>('/api/ai/interpret', {
        method: 'POST',
        body: JSON.stringify({ scope: 'participant', codigo: selectedCode }),
      });
      setAi(res);
      loadDetail(selectedCode);
    } finally {
      setAiBusy(false);
    }
  };

  const psqiHist: any[] = detail?.psqi_history || [];
  const alpsHist: any[] = detail?.alps_history || [];
  const c1c7: any[] = detail?.c1_c7_comparison || [];
  const alerts: RuleAlert[] = detail?.alerts || [];

  const allDates = Array.from(
    new Set([...psqiHist.map((p) => p.fecha), ...alpsHist.map((a) => a.fecha)])
  ).sort();
  const psqiMap = Object.fromEntries(psqiHist.map((p) => [p.fecha, p.psqi_global]));
  const alpsMap = Object.fromEntries(alpsHist.map((a) => [a.fecha, a.indice_alps]));

  const trajectoryOption: EChartsOption = {
    tooltip: { trigger: 'axis' },
    legend: { data: ['PSQI Global (0–21)', 'Índice DTI-ALPS'], top: 0, textStyle: { fontSize: 11 } },
    grid: { left: 45, right: 48, top: 36, bottom: 32 },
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
        symbolSize: 8,
        data: allDates.map((d) => psqiMap[d] ?? null),
        itemStyle: { color: '#b45309' },
        lineStyle: { width: 2.5 },
      },
      {
        name: 'Índice DTI-ALPS',
        type: 'line',
        yAxisIndex: 1,
        connectNulls: true,
        symbolSize: 8,
        data: allDates.map((d) => alpsMap[d] ?? null),
        itemStyle: { color: '#0f766e' },
        lineStyle: { width: 2.5 },
      },
    ],
  };

  const compsOption: EChartsOption = {
    tooltip: { trigger: 'axis' },
    legend: { data: ['Medición Inicial', 'Última Medición'], top: 0, textStyle: { fontSize: 11 } },
    grid: { left: 40, right: 20, top: 34, bottom: 32 },
    xAxis: { type: 'category', data: c1c7.map((c) => c.codigo), axisLabel: { fontSize: 11 } },
    yAxis: { type: 'value', min: 0, max: 3, interval: 1, name: 'Puntaje (0-3)' },
    series: [
      {
        name: 'Medición Inicial',
        type: 'bar',
        data: c1c7.map((c) => c.inicial ?? 0),
        itemStyle: { color: '#94a3b8' },
      },
      {
        name: 'Última Medición',
        type: 'bar',
        data: c1c7.map((c) => c.actual ?? 0),
        itemStyle: { color: '#0f766e' },
      },
    ],
  };

  return (
    <div>
      <div className="flex flex-wrap items-end justify-between gap-3 mb-4">
        <div>
          <h1 className="text-[20px] font-bold text-[#14202b]">
            Evolución Individual Longitudinal (KPI-02) e Interpretación IA
          </h1>
          <p className="text-[13px] text-[#5a6877]">
            Trayectoria por estudiante anonimizado (primera vs. última medición PSQI y DTI-ALPS), reglas disparadas y auditoría Gemini.
          </p>
        </div>

        <select
          value={selectedCode}
          disabled={user?.rol === 'participante'}
          onChange={(e) => setSelectedCode(e.target.value)}
          className="text-[13px] font-mono-num border border-[#dce2ea] rounded px-3 py-1.5 bg-white text-[#14202b]"
        >
          {list.map((p) => (
            <option key={p.codigo} value={p.codigo}>
              {p.codigo} · {p.facultad} ({p.carrera})
            </option>
          ))}
        </select>
      </div>

      {detail && (
        <>
          <div className="grid grid-cols-2 lg:grid-cols-5 gap-3 mb-4">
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
              <div className="text-[11px] text-[#5a6877]">{(detail.kpis.PSQI ?? 0) > 5 ? 'Mal dormidor (>5)' : 'Buen dormidor (<=5)'}</div>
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
              <div className="text-[11px] text-[#5a6877]">Meta preservada &ge; 1.30</div>
            </div>
            <div className="bg-white border border-[#dce2ea] rounded-lg p-3">
              <div className="text-[11px] uppercase text-[#5a6877]">Δ ALPS Longitudinal</div>
              <div className={`text-[22px] font-bold font-mono-num ${(detail.kpis.DELTA_ALPS ?? 0) >= 0 ? 'text-[#0f766e]' : 'text-[#b91c1c]'}`}>
                {detail.kpis.DELTA_ALPS != null ? (detail.kpis.DELTA_ALPS > 0 ? `+${detail.kpis.DELTA_ALPS.toFixed(3)}` : detail.kpis.DELTA_ALPS.toFixed(3)) : 'Sin 2ª MRI'}
              </div>
              <div className="text-[11px] text-[#5a6877]">Positivo = mejoría</div>
            </div>
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-4 mb-4">
            {allDates.length > 0 && (
              <EChartBox
                title="Evolución Temporal Individual (PSQI y DTI-ALPS)"
                subtitle={`Seguimiento longitudinal de ${detail.participante.codigo}`}
                option={trajectoryOption}
                height={270}
              />
            )}

            {c1c7.length > 0 && (
              <EChartBox
                title="Comparativa de Componentes C1–C7 (Inicial vs. Última)"
                subtitle="Identifica qué subescala mejoró o empeoró entre mediciones."
                option={compsOption}
                height={270}
              />
            )}
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
            <div className="bg-white border border-[#dce2ea] rounded-lg p-4">
              <h2 className="text-[14px] font-semibold text-[#14202b] mb-2">
                Decisiones Automáticas del Motor de Reglas ({alerts.length})
              </h2>
              {alerts.length === 0 ? (
                <p className="text-[12.5px] text-[#0f766e]">Sin reglas de riesgo activas para este participante.</p>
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
              <div className="flex items-center justify-between gap-2 mb-3">
                <div>
                  <h2 className="text-[14px] font-semibold text-[#14202b]">
                    Interpretación Individual (Google Gemini Auditado)
                  </h2>
                  <p className="text-[12px] text-[#5a6877]">
                    Registra automáticamente cada respuesta validada en <span className="font-mono-num">interpretacion_gemini</span>.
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
                <div className="space-y-2 p-3 rounded border border-[#dce2ea] bg-[#f8fafc] text-[12.5px] mb-3">
                  <div className="flex items-center justify-between text-[11px] font-mono-num">
                    <span>{ai.provider_used}</span>
                    <span className="inline-flex items-center gap-1 text-[#15803d] font-semibold">
                      <CheckCircle2 size={13} /> {ai.estado_validacion}
                    </span>
                  </div>
                  <p><strong>Resumen:</strong> {ai.resumen_ejecutivo}</p>
                  <p><strong>Componentes PSQI:</strong> {ai.componentes_psqi_criticos}</p>
                  <p><strong>DTI-ALPS:</strong> {ai.lectura_dti_alps}</p>
                  <div className="flex items-start gap-1 text-[11px] text-[#92400e]">
                    <AlertTriangle size={12} className="shrink-0 mt-0.5" />
                    <span>{ai.aviso_no_clinico}</span>
                  </div>
                </div>
              )}

              <div className="text-[11.5px] font-semibold text-[#5a6877] mb-1.5">
                Historial auditado en Base de Datos ({detail.ai_history.length})
              </div>
              <div className="space-y-1.5 max-h-[180px] overflow-y-auto">
                {detail.ai_history.map((h: any) => (
                  <div key={h.interpretacion_id} className="p-2 rounded border border-[#eef2f6] text-[11.5px]">
                    <div className="flex justify-between font-mono-num text-[#5a6877]">
                      <span>{h.modelo_llm} · {h.estado_validacion}</span>
                      <span>{h.fecha_generacion.slice(0, 16).replace('T', ' ')}</span>
                    </div>
                    <p className="text-[#334155] mt-0.5">{h.resumen_texto}</p>
                  </div>
                ))}
              </div>
            </div>
          </div>
        </>
      )}
    </div>
  );
};

import React, { useEffect, useState } from 'react';
import type { EChartsOption } from 'echarts';
import { Info, Calculator } from 'lucide-react';
import { EChartBox } from '../components/EChartBox';
import { FilterBar } from '../components/FilterBar';
import { useFilters } from '../context/FilterContext';
import { apiFetch, filtersToQuery } from '../services/api';

export const GlymphaticPage: React.FC = () => {
  const { filters } = useFilters();
  const [data, setData] = useState<any>(null);

  // Verificador matematico determinista de la formula DTI-ALPS
  const [dxxProy, setDxxProy] = useState(0.712);
  const [dxxAsoc, setDxxAsoc] = useState(0.698);
  const [dyyProy, setDyyProy] = useState(0.452);
  const [dzzAsoc, setDzzAsoc] = useState(0.448);
  const [verifyRes, setVerifyRes] = useState<any>(null);
  const [verifyErr, setVerifyErr] = useState('');

  useEffect(() => {
    apiFetch(`/api/dashboard/alps${filtersToQuery(filters)}`)
      .then(setData)
      .catch(() => {});
  }, [filters]);

  const handleVerifyFormula = async (e: React.FormEvent) => {
    e.preventDefault();
    setVerifyErr('');
    try {
      const res = await apiFetch('/api/dashboard/verify-alps', {
        method: 'POST',
        body: JSON.stringify({
          dxx_proy: dxxProy,
          dxx_asoc: dxxAsoc,
          dyy_proy: dyyProy,
          dzz_asoc: dzzAsoc,
        }),
      });
      setVerifyRes(res);
    } catch (err) {
      setVerifyErr(err instanceof Error ? err.message : 'Error al verificar fórmula');
    }
  };

  const points: any[] = data?.scatter_points || [];
  const stats = data?.stats || {};
  const byCat: any[] = data?.by_category || [];
  const byPipe: any[] = data?.by_pipeline || [];

  const psqiVals = points.map((pt) => Number(pt.psqi_global));
  const minPsqi = psqiVals.length ? Math.min(...psqiVals) : 0;
  const maxPsqi = psqiVals.length ? Math.max(...psqiVals) : 20;
  const hasTrend = points.length >= 2 && stats.slope != null && stats.intercept != null;
  const trendLineData = hasTrend
    ? [
        [minPsqi, Number((stats.slope * minPsqi + stats.intercept).toFixed(4))],
        [maxPsqi, Number((stats.slope * maxPsqi + stats.intercept).toFixed(4))],
      ]
    : [];

  const scatterOption: EChartsOption = {
    tooltip: {
      trigger: 'item',
      formatter: (p: any) => {
        if (p.seriesName === 'Tendencia lineal') return `Tendencia lineal (pendiente=${stats.slope})`;
        const pt = points[p.dataIndex];
        if (!pt) return '';
        return `${pt.codigo} (${pt.facultad})<br/>PSQI: <b>${pt.psqi_global}</b><br/>DTI-ALPS: <b>${pt.indice_alps.toFixed(4)}</b><br/>${pt.pipeline}`;
      },
    },
    legend: { data: ['Participantes', 'Tendencia lineal'], top: 0, textStyle: { fontSize: 11 } },
    grid: { left: 50, right: 40, top: 34, bottom: 42 },
    xAxis: { type: 'value', name: 'PSQI Global (0–21)', nameLocation: 'middle', nameGap: 25, min: 0, max: 20 },
    yAxis: { type: 'value', name: 'Índice DTI-ALPS', min: 0.95, max: 1.95 },
    series: [
      {
        name: 'Participantes',
        type: 'scatter',
        symbolSize: 9,
        data: points.map((pt) => ({
          value: [pt.psqi_global, pt.indice_alps],
          itemStyle: { color: pt.es_mal_dormidor ? '#b45309' : '#0f766e', opacity: 0.85 },
        })),
        markLine: {
          silent: true,
          lineStyle: { type: 'dashed', color: '#3b4990' },
          label: {
            show: true,
            position: 'insideEndTop',
            formatter: '{b}',
            fontSize: 10,
            color: '#3b4990',
            backgroundColor: 'rgba(255,255,255,0.85)',
            padding: [1, 3],
          },
          data: [
            { yAxis: 1.3, name: 'ALPS 1.30' },
            ...(stats.alps_p25 != null ? [{ yAxis: Number(stats.alps_p25), name: `P25 (${Number(stats.alps_p25).toFixed(2)})` }] : []),
            { xAxis: 5, name: 'PSQI=5' },
          ],
        },
      },
      {
        name: 'Tendencia lineal',
        type: 'line',
        symbol: 'none',
        data: trendLineData,
        lineStyle: { color: '#b91c1c', width: 2, type: 'solid' },
        itemStyle: { color: '#b91c1c' },
      },
    ],
  };

  const catAlpsOption: EChartsOption = {
    tooltip: { trigger: 'axis' },
    grid: { left: 50, right: 20, top: 28, bottom: 56 },
    xAxis: {
      type: 'category',
      data: byCat.map((c) => c.categoria),
      axisLabel: { fontSize: 10.5, interval: 0, rotate: 12 },
    },
    yAxis: { type: 'value', name: 'ALPS promedio', min: 1.0, max: 1.85 },
    series: [
      {
        type: 'bar',
        barMaxWidth: 42,
        data: byCat.map((c) => c.alps_promedio),
        itemStyle: { color: '#3b4990', borderRadius: [4, 4, 0, 0] },
        label: {
          show: true,
          position: 'top',
          formatter: (p: any) => `${Number(p.value).toFixed(3)} (n=${byCat[p.dataIndex]?.n ?? 0})`,
          fontSize: 10.5,
          fontWeight: 600,
          color: '#1e293b',
        },
      },
    ],
  };

  return (
    <div>
      <div className="flex flex-wrap items-start justify-between gap-2 mb-3">
        <div>
          <h1 className="text-[20px] font-bold text-[#14202b]">
            Limpieza Cerebral · Marcador Subrogado DTI-ALPS (MRI-DTI)
          </h1>
          <p className="text-[13px] text-[#5a6877]">
            Escala de razón continua adimensional (Taoka et al., 2017). Valores &ge; 1.30 reflejan función glinfática preservada en adultos jóvenes.
          </p>
        </div>
        <span className="text-[11px] font-mono-num font-semibold px-2.5 py-1 rounded bg-[#eef2ff] text-[#3b4990] border border-[#c7d2fe]">
          VI (PSQI Ordinal 0–21) → VD (DTI-ALPS Razón Continua)
        </span>
      </div>

      {data?.limitacion_conceptual && (
        <div className="mb-4 flex items-start gap-2.5 p-3 rounded-lg bg-[#eef2ff] border border-[#c7d2fe] text-[12.5px] text-[#1e293b]">
          <Info size={16} className="text-[#3b4990] shrink-0 mt-0.5" />
          <div>
            <strong>Limitación conceptual declarada:</strong> {data.limitacion_conceptual}
          </div>
        </div>
      )}

      <FilterBar />

      {!data ? (
        <div className="p-8 text-center text-[13px] text-[#5a6877] bg-white border border-[#dce2ea] rounded-lg">
          Cargando mediciones DTI-ALPS desde Amazon RDS...
        </div>
      ) : (
        <>
          <div className="grid grid-cols-2 lg:grid-cols-5 gap-3 mb-4">
            <div className="bg-white border border-[#dce2ea] rounded-lg p-3">
              <div className="text-[11px] uppercase text-[#5a6877]">Correlación Spearman ρ</div>
              <div className="text-[22px] font-bold font-mono-num text-[#14202b]">{stats.spearman_rho ?? '–'}</div>
              <div className="text-[11px] font-mono-num text-[#5a6877]">p = {stats.spearman_p ?? '–'}</div>
            </div>
            <div className="bg-white border border-[#dce2ea] rounded-lg p-3">
              <div className="text-[11px] uppercase text-[#5a6877]">Brecha KPI-03</div>
              <div className="text-[22px] font-bold font-mono-num text-[#b45309]">{stats.brecha_kpi03 ?? '–'}</div>
              <div className="text-[11px] font-mono-num text-[#5a6877]">Buenos vs Malos</div>
            </div>
            <div className="bg-white border border-[#dce2ea] rounded-lg p-3">
              <div className="text-[11px] uppercase text-[#5a6877]">ALPS Buenos (PSQI &le; 5)</div>
              <div className="text-[22px] font-bold font-mono-num text-[#0f766e]">{stats.mean_alps_good ?? '–'}</div>
              <div className="text-[11px] text-[#5a6877]">Última medición</div>
            </div>
            <div className="bg-white border border-[#dce2ea] rounded-lg p-3">
              <div className="text-[11px] uppercase text-[#5a6877]">ALPS Malos (PSQI &gt; 5)</div>
              <div className="text-[22px] font-bold font-mono-num text-[#b91c1c]">{stats.mean_alps_poor ?? '–'}</div>
              <div className="text-[11px] font-mono-num text-[#5a6877]">d Cohen: {stats.cohens_d ?? '–'}</div>
            </div>
            <div className="bg-white border border-[#dce2ea] rounded-lg p-3">
              <div className="text-[11px] uppercase text-[#5a6877]">Percentil 25 (P25 ALPS)</div>
              <div className="text-[22px] font-bold font-mono-num text-[#3b4990]">{stats.alps_p25 ?? '–'}</div>
              <div className="text-[11px] text-[#5a6877]">Ref. alerta R-ALPS-P25</div>
            </div>
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-4 mb-4">
            {points.length > 0 && (
              <EChartBox
                title="Asociación Descriptiva PSQI vs. Índice DTI-ALPS (1 a 1)"
                subtitle="Cruce drill-across de última medición vigente por participante (verde <= 5 · ámbar > 5)."
                option={scatterOption}
                height={295}
                provenance={`Spearman ρ = ${stats.spearman_rho ?? '–'} (p = ${stats.spearman_p ?? '–'})`}
              />
            )}

            {byCat.length > 0 && (
              <EChartBox
                title="DTI-ALPS Promedio por Categoría PSQI"
                subtitle="Gradiente funcional glinfático según severidad del puntaje PSQI."
                option={catAlpsOption}
                height={295}
                provenance="Umbral preservado: ALPS >= 1.30 (Taoka et al., 2017)"
              />
            )}
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
            <div className="bg-white border border-[#dce2ea] rounded-lg p-4">
              <h2 className="text-[14px] font-semibold text-[#14202b] mb-2">
                Desempeño por Pipeline y ROI de Neuroimagen (MRI-DTI)
              </h2>
              <table className="w-full text-[12.5px] border-collapse">
                <thead>
                  <tr className="bg-[#f8fafc] border-b border-[#dce2ea] text-left text-[11px] uppercase text-[#5a6877]">
                    <th className="py-2 px-2">Pipeline</th>
                    <th className="py-2 px-2 text-right">Mediciones</th>
                    <th className="py-2 px-2 text-right">ALPS Prom.</th>
                    <th className="py-2 px-2 text-right">% Preservado</th>
                  </tr>
                </thead>
                <tbody>
                  {byPipe.map((p) => (
                    <tr key={p.pipeline} className="border-b border-[#f1f5f9]">
                      <td className="py-2 px-2">
                        <div className="font-semibold text-[#14202b]">{p.pipeline}</div>
                        <div className="text-[11px] text-[#5a6877]">{p.roi_descripcion}</div>
                      </td>
                      <td className="py-2 px-2 text-right font-mono-num">{p.mediciones}</td>
                      <td className="py-2 px-2 text-right font-mono-num font-semibold">{p.alps_promedio.toFixed(4)}</td>
                      <td className="py-2 px-2 text-right font-mono-num text-[#0f766e] font-semibold">{p.pct_preservado}%</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            <div className="bg-white border border-[#dce2ea] rounded-lg p-4">
              <div className="flex items-center gap-2 mb-1">
                <Calculator size={16} className="text-[#0f766e]" />
                <h2 className="text-[14px] font-semibold text-[#14202b]">
                  Verificador Matemático Determinista · Fórmula DTI-ALPS
                </h2>
              </div>
              <p className="text-[12px] text-[#5a6877] mb-3">
                Índice ALPS = media(Dxx_proy, Dxx_asoc) &divide; media(Dyy_proy, Dzz_asoc). Herramienta exacta de cálculo (cero ML).
              </p>
              <form onSubmit={handleVerifyFormula} className="grid grid-cols-2 sm:grid-cols-4 gap-2 mb-3">
                <div>
                  <label className="block text-[11px] font-mono-num text-[#5a6877]">Dxx_proy</label>
                  <input type="number" step="0.0001" value={dxxProy} onChange={(e) => setDxxProy(Number(e.target.value))} className="w-full px-2 py-1 text-[12.5px] font-mono-num border border-[#dce2ea] rounded" />
                </div>
                <div>
                  <label className="block text-[11px] font-mono-num text-[#5a6877]">Dxx_asoc</label>
                  <input type="number" step="0.0001" value={dxxAsoc} onChange={(e) => setDxxAsoc(Number(e.target.value))} className="w-full px-2 py-1 text-[12.5px] font-mono-num border border-[#dce2ea] rounded" />
                </div>
                <div>
                  <label className="block text-[11px] font-mono-num text-[#5a6877]">Dyy_proy</label>
                  <input type="number" step="0.0001" value={dyyProy} onChange={(e) => setDyyProy(Number(e.target.value))} className="w-full px-2 py-1 text-[12.5px] font-mono-num border border-[#dce2ea] rounded" />
                </div>
                <div>
                  <label className="block text-[11px] font-mono-num text-[#5a6877]">Dzz_asoc</label>
                  <input type="number" step="0.0001" value={dzzAsoc} onChange={(e) => setDzzAsoc(Number(e.target.value))} className="w-full px-2 py-1 text-[12.5px] font-mono-num border border-[#dce2ea] rounded" />
                </div>
                <div className="col-span-2 sm:col-span-4">
                  <button type="submit" className="px-3.5 py-1.5 rounded bg-[#0f766e] hover:bg-[#0d625b] text-white text-[12.5px] font-semibold cursor-pointer">
                    Verificar cociente DTI-ALPS
                  </button>
                </div>
              </form>
              {verifyErr && <div className="text-[12px] text-[#b91c1c]">{verifyErr}</div>}
              {verifyRes && (
                <div className="p-2.5 rounded bg-[#f8fafc] border border-[#dce2ea] text-[12px] font-mono-num space-y-1">
                  <div>Difusividad Perivascular X: <strong>{verifyRes.difusividad_perivascular_x}</strong> · Referencia YZ: <strong>{verifyRes.difusividad_referencia_yz}</strong></div>
                  <div>
                    Índice DTI-ALPS calculado:{' '}
                    <strong className={verifyRes.es_alps_preservado ? 'text-[#0f766e]' : 'text-[#b91c1c]'}>
                      {verifyRes.indice_alps}
                    </strong>{' '}
                    ({verifyRes.clasificacion_alps})
                  </div>
                </div>
              )}
            </div>
          </div>
        </>
      )}
    </div>
  );
};

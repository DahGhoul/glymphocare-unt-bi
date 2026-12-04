import React, { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import type { EChartsOption } from 'echarts';
import { EChartBox } from '../components/EChartBox';
import { FilterBar } from '../components/FilterBar';
import { useFilters } from '../context/FilterContext';
import { apiFetch, filtersToQuery } from '../services/api';

export const SubjectiveQualityPage: React.FC = () => {
  const { filters } = useFilters();
  const [data, setData] = useState<any>(null);

  useEffect(() => {
    apiFetch(`/api/dashboard/psqi${filtersToQuery(filters)}`)
      .then(setData)
      .catch(() => {});
  }, [filters]);

  const cats: any[] = data?.distribution_4cat || [];
  const comps: any[] = data?.components_breakdown || [];
  const boxFacs: string[] = data?.faculty_boxplot?.facultades || [];
  const boxVals: number[][] = data?.faculty_boxplot?.boxplots || [];
  const topRisk: any[] = data?.top_risk || [];

  const catOption: EChartsOption = {
    tooltip: { trigger: 'axis' },
    grid: { left: 40, right: 20, top: 24, bottom: 56 },
    xAxis: {
      type: 'category',
      data: cats.map((c) => c.categoria),
      axisLabel: { fontSize: 10.5, interval: 0, rotate: 12 },
    },
    yAxis: { type: 'value', name: 'Evaluaciones', axisLabel: { fontSize: 11 } },
    series: [
      {
        type: 'bar',
        barMaxWidth: 46,
        data: cats.map((c) => ({
          value: c.cantidad,
          itemStyle: {
            color: c.dicotomica === 'Buen dormidor' ? '#0f766e' : '#b45309',
            borderRadius: [4, 4, 0, 0],
          },
        })),
        label: {
          show: true,
          position: 'top',
          formatter: (p: any) =>
            `${cats[p.dataIndex]?.cantidad ?? 0} (${cats[p.dataIndex]?.porcentaje ?? 0}%)`,
          fontSize: 10.5,
          fontWeight: 600,
          color: '#14202b',
        },
      },
    ],
  };

  const radarOption: EChartsOption = {
    tooltip: { trigger: 'item' },
    radar: {
      indicator: comps.map((c) => ({ name: `${c.codigo} ${c.dominio}`, max: 3 })),
      radius: '62%',
      axisName: { color: '#334155', fontSize: 11 },
    },
    series: [
      {
        type: 'radar',
        symbolSize: 6,
        label: {
          show: true,
          fontSize: 10.5,
          fontWeight: 600,
          color: '#0f766e',
          formatter: (p: any) => Number(p.value).toFixed(2),
        },
        data: [
          {
            value: comps.map((c) => c.promedio),
            name: 'Promedio PSQI (0–3)',
            areaStyle: { color: 'rgba(15, 118, 110, 0.22)' },
            lineStyle: { color: '#0f766e', width: 2 },
            itemStyle: { color: '#0f766e' },
          },
        ],
      },
    ],
  };

  const boxplotOption: EChartsOption = {
    tooltip: { trigger: 'item' },
    grid: { left: 45, right: 24, top: 28, bottom: 50 },
    xAxis: {
      type: 'category',
      data: boxFacs,
      axisLabel: { fontSize: 11, interval: 0, rotate: 10 },
    },
    yAxis: { type: 'value', name: 'PSQI Global (0-21)', min: 0, max: 21, axisLabel: { fontSize: 11 } },
    series: [
      {
        name: 'PSQI por Facultad',
        type: 'boxplot',
        data: boxVals,
        itemStyle: { color: '#e6f4f3', borderColor: '#0f766e', borderWidth: 1.8 },
      },
    ],
  };

  return (
    <div>
      <div className="mb-3">
        <h1 className="text-[20px] font-bold text-[#14202b]">
          Calidad Subjetiva del Sueño · Desglose PSQI (C1–C7)
        </h1>
        <p className="text-[13px] text-[#5a6877]">
          Instrumento validado de Buysse et al. (1989): escala ordinal 0–21, corte dicotómico uniforme &gt; 5 y análisis obligatorio por componente.
        </p>
      </div>

      <FilterBar />

      {!data ? (
        <div className="p-8 text-center text-[13px] text-[#5a6877] bg-white border border-[#dce2ea] rounded-lg">
          Cargando análisis por componentes del PSQI...
        </div>
      ) : (
        <>
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-4 mb-4">
            {cats.length > 0 && (
              <EChartBox
                title="Distribución Gradual (4 Categorías PSQI)"
                subtitle="Buen dormidor (0–5) vs. Mal dormidor (> 5) desagregado en severidad."
                option={catOption}
                height={275}
                provenance="Dimensión: dim_categoria_psqi (Buysse et al., 1989)"
              />
            )}

            {comps.length === 7 && (
              <EChartBox
                title="Perfil de los 7 Componentes PSQI (C1–C7)"
                subtitle="Evita que el puntaje promedio oculte qué componente específico está deteriorado."
                option={radarOption}
                height={275}
                provenance="Hecho: hecho_detalle_componente_psqi (grano C1–C7)"
              />
            )}
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-4 mb-4">
            <div className="bg-white border border-[#dce2ea] rounded-lg p-4">
              <h2 className="text-[14px] font-semibold text-[#14202b] mb-2">
                Detalle de Componentes Alterados (Puntaje &ge; 2)
              </h2>
              <div className="overflow-x-auto">
                <table className="w-full text-[12.5px] border-collapse">
                  <thead>
                    <tr className="bg-[#f8fafc] border-b border-[#dce2ea] text-left text-[11px] uppercase text-[#5a6877]">
                      <th className="py-2 px-2">Cód.</th>
                      <th className="py-2 px-2">Componente</th>
                      <th className="py-2 px-2 text-right">Prom (0–3)</th>
                      <th className="py-2 px-2 text-right">Alterados (&ge;2)</th>
                    </tr>
                  </thead>
                  <tbody>
                    {comps.map((c) => (
                      <tr key={c.codigo} className="border-b border-[#f1f5f9]">
                        <td className="py-1.5 px-2 font-mono-num font-semibold text-[#0f766e]">{c.codigo}</td>
                        <td className="py-1.5 px-2 text-[#14202b]">{c.nombre}</td>
                        <td className="py-1.5 px-2 text-right font-mono-num">{c.promedio.toFixed(2)}</td>
                        <td className={`py-1.5 px-2 text-right font-mono-num font-semibold ${c.pct_alterados >= 40 ? 'text-[#b91c1c]' : 'text-[#14202b]'}`}>
                          {c.pct_alterados}% ({c.alterados})
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>

            {boxFacs.length > 0 && (
              <div className="space-y-2">
                <EChartBox
                  title="Dispersión del PSQI Global por Facultad"
                  subtitle="Mediana, cuartiles y extremos de calidad del sueño entre facultades."
                  option={boxplotOption}
                  height={235}
                  provenance="Dimensión: dim_participante.facultad"
                />
                <div className="bg-white border border-[#dce2ea] rounded-lg px-3 py-2 overflow-x-auto">
                  <table className="w-full text-[11px] font-mono-num border-collapse">
                    <thead>
                      <tr className="text-[#5a6877] border-b border-[#eef2f6] text-left">
                        <th className="py-1 pr-2 font-sans">Facultad</th>
                        <th className="py-1 px-1 text-right">Mín</th>
                        <th className="py-1 px-1 text-right">Q1</th>
                        <th className="py-1 px-1 text-right text-[#0f766e]">Mediana</th>
                        <th className="py-1 px-1 text-right">Q3</th>
                        <th className="py-1 pl-1 text-right">Máx</th>
                      </tr>
                    </thead>
                    <tbody>
                      {boxFacs.map((fac, idx) => {
                        const row = boxVals[idx] || [];
                        return (
                          <tr key={fac} className="border-b border-[#f8fafc]">
                            <td className="py-1 pr-2 font-sans text-[#14202b] truncate max-w-[140px]">{fac}</td>
                            <td className="py-1 px-1 text-right">{row[0] ?? '–'}</td>
                            <td className="py-1 px-1 text-right">{row[1] ?? '–'}</td>
                            <td className="py-1 px-1 text-right font-bold text-[#0f766e]">{row[2] ?? '–'}</td>
                            <td className="py-1 px-1 text-right">{row[3] ?? '–'}</td>
                            <td className="py-1 pl-1 text-right">{row[4] ?? '–'}</td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              </div>
            )}
          </div>

          <div className="bg-white border border-[#dce2ea] rounded-lg p-4">
            <h2 className="text-[14px] font-semibold text-[#14202b] mb-2">
              Top 10 Participantes con Mayor Riesgo PSQI (Última Evaluación)
            </h2>
            <div className="overflow-x-auto">
              <table className="w-full text-[12.5px] border-collapse">
                <thead>
                  <tr className="bg-[#0f766e] text-white text-left text-[11px] uppercase">
                    <th className="py-2 px-3">Código</th>
                    <th className="py-2 px-3">Facultad / Escuela</th>
                    <th className="py-2 px-3 text-right">PSQI Global</th>
                    <th className="py-2 px-3 text-right">Δ PSQI</th>
                    <th className="py-2 px-3 text-right">DTI-ALPS</th>
                    <th className="py-2 px-3">Componentes alterados (&ge; 2)</th>
                  </tr>
                </thead>
                <tbody>
                  {topRisk.map((r) => (
                    <tr key={r.codigo} className="border-b border-[#eef2f6] odd:bg-white even:bg-[#f8fafc]">
                      <td className="py-1.5 px-3 font-mono-num font-semibold">
                        <Link to={`/participantes?codigo=${r.codigo}`} className="text-[#0f766e] hover:underline">
                          {r.codigo}
                        </Link>
                      </td>
                      <td className="py-1.5 px-3 text-[#334155]">
                        {r.facultad} · <span className="text-[#5a6877]">{r.carrera}</span>
                      </td>
                      <td className="py-1.5 px-3 text-right font-mono-num font-bold text-[#b91c1c]">{r.psqi_global}</td>
                      <td className={`py-1.5 px-3 text-right font-mono-num ${(r.delta_psqi ?? 0) > 0 ? 'text-[#b91c1c]' : 'text-[#15803d]'}`}>
                        {r.delta_psqi != null ? (r.delta_psqi > 0 ? `+${r.delta_psqi}` : r.delta_psqi) : '–'}
                      </td>
                      <td className="py-1.5 px-3 text-right font-mono-num">
                        {r.indice_alps != null ? r.indice_alps.toFixed(3) : '–'}
                      </td>
                      <td className="py-1.5 px-3 font-mono-num text-[11.5px] text-[#334155]">{r.componentes_alterados}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </>
      )}
    </div>
  );
};

import React, { useEffect, useState } from 'react';
import { Database, FileDown, Play } from 'lucide-react';
import { ClinicalReportTable } from '../components/ClinicalReportTable';
import { FilterBar } from '../components/FilterBar';
import { useFilters } from '../context/FilterContext';
import { apiDownload, apiFetch, filtersToQuery } from '../services/api';
import type { ReportData } from '../types/glympho';

interface SqlQuerySpec {
  id: string;
  title: string;
  description: string;
  sql: string;
}

interface SqlRunResult {
  query_id: string;
  title: string;
  sql: string;
  columns: string[];
  rows: Record<string, any>[];
  row_count: number;
  elapsed_ms: number;
  engine: string;
}

export const ReportsPage: React.FC = () => {
  const { filters } = useFilters();
  const [activeTab, setActiveTab] = useState<'facultades' | 'evolucion' | 'asociacion_reglas' | 'sql_evidence'>('facultades');
  const [report, setReport] = useState<ReportData | null>(null);
  const [history, setHistory] = useState<any[]>([]);
  const [exporting, setExporting] = useState(false);

  const [sqlQueries, setSqlQueries] = useState<SqlQuerySpec[]>([]);
  const [selectedQueryId, setSelectedQueryId] = useState('kpi01_facultades');
  const [customSql, setCustomSql] = useState<string>('');
  const [sqlResult, setSqlResult] = useState<SqlRunResult | null>(null);
  const [sqlError, setSqlError] = useState<string | null>(null);
  const [sqlRunning, setSqlRunning] = useState(false);

  const loadReport = () => {
    if (activeTab === 'sql_evidence') return;
    apiFetch<ReportData>(`/api/reports/preview/${activeTab}${filtersToQuery(filters)}`)
      .then(setReport)
      .catch(() => {});
  };

  const loadHistory = () => {
    apiFetch<any[]>('/api/reports/history').then(setHistory).catch(() => {});
  };

  useEffect(() => {
    loadReport();
  }, [activeTab, filters]);

  useEffect(() => {
    loadHistory();
    apiFetch<SqlQuerySpec[]>('/api/reports/sql-evidence')
      .then((list) => {
        setSqlQueries(list);
        const first = list.find((q) => q.id === 'kpi01_facultades') || list[0];
        if (first) setCustomSql(first.sql);
      })
      .catch(() => {});
  }, []);

  const handleRunSql = async (qid?: string, useCustom = false) => {
    setSqlRunning(true);
    setSqlError(null);
    try {
      const payload = useCustom
        ? { custom_sql: customSql }
        : { query_id: qid || selectedQueryId };
      const res = await apiFetch<SqlRunResult>('/api/reports/sql-evidence/run', {
        method: 'POST',
        body: JSON.stringify(payload),
      });
      setSqlResult(res);
    } catch (e: unknown) {
      setSqlError(e instanceof Error ? e.message : 'Error al ejecutar consulta SQL');
    } finally {
      setSqlRunning(false);
    }
  };

  const handleExport = async (format: 'pdf' | 'csv') => {
    if (activeTab === 'sql_evidence') return;
    setExporting(true);
    try {
      await apiDownload(
        '/api/reports/export',
        {
          method: 'POST',
          body: JSON.stringify({ report_type: activeTab, format, filters }),
        },
        `glymphocare_${activeTab}.${format}`
      );
      loadHistory();
    } finally {
      setExporting(false);
    }
  };

  const activeSqlSpec = sqlQueries.find((q) => q.id === selectedQueryId);

  return (
    <div>
      <div className="flex flex-wrap items-end justify-between gap-3 mb-4">
        <div>
          <h1 className="text-[20px] font-bold text-[#14202b]">Reportes Oficiales, Evidencia SQL y Exportación</h1>
          <p className="text-[13px] text-[#5a6877]">
            Tablas clínicas conectadas en vivo al Data Mart (glympho_dw), consultas SQL demostrables en Amazon RDS y exportación PDF/CSV.
          </p>
        </div>
        {activeTab !== 'sql_evidence' && (
          <div className="flex gap-2">
            <button
              type="button"
              disabled={exporting}
              onClick={() => handleExport('pdf')}
              className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded bg-[#0f766e] hover:bg-[#0d625b] text-white text-[13px] font-semibold cursor-pointer disabled:opacity-50"
            >
              <FileDown size={15} />
              Exportar PDF
            </button>
            <button
              type="button"
              disabled={exporting}
              onClick={() => handleExport('csv')}
              className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded border border-[#dce2ea] bg-white hover:bg-[#f8fafc] text-[#14202b] text-[13px] font-semibold cursor-pointer disabled:opacity-50"
            >
              <FileDown size={15} />
              Exportar CSV
            </button>
          </div>
        )}
      </div>

      {activeTab !== 'sql_evidence' && <FilterBar />}

      <div className="flex flex-wrap gap-1.5 mb-3">
        {[
          { id: 'facultades', label: '1 · Comparativa Facultades (KPI-01 / KPI-04)' },
          { id: 'evolucion', label: '2 · Evolución Longitudinal (KPI-02)' },
          { id: 'asociacion_reglas', label: '3 · Reglas e IA (KPI-05)' },
          { id: 'sql_evidence', label: '4 · Evidencia SQL en Amazon RDS' },
        ].map((t) => (
          <button
            key={t.id}
            type="button"
            onClick={() => {
              const next = t.id as typeof activeTab;
              setActiveTab(next);
              if (next === 'sql_evidence' && !sqlResult && sqlQueries.length > 0) {
                handleRunSql(selectedQueryId, false);
              }
            }}
            className={`px-3.5 py-2 rounded-md text-[13px] font-medium border cursor-pointer ${
              activeTab === t.id
                ? 'bg-[#0f766e] text-white border-[#0f766e]'
                : 'bg-white text-[#334155] border-[#dce2ea] hover:bg-[#f8fafc]'
            }`}
          >
            {t.label}
          </button>
        ))}
      </div>

      {activeTab === 'sql_evidence' ? (
        <div className="bg-white border border-[#dce2ea] rounded-lg p-4 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-2">
              <Database size={16} className="text-[#0f766e]" />
              <select
                value={selectedQueryId}
                onChange={(e) => {
                  const id = e.target.value;
                  setSelectedQueryId(id);
                  const found = sqlQueries.find((q) => q.id === id);
                  if (found) setCustomSql(found.sql);
                  handleRunSql(id, false);
                }}
                className="text-[13px] font-medium border border-[#dce2ea] rounded px-3 py-1.5 bg-[#f8fafc]"
              >
                {sqlQueries.map((q) => (
                  <option key={q.id} value={q.id}>{q.title}</option>
                ))}
              </select>
            </div>
            <button
              type="button"
              onClick={() => handleRunSql(undefined, true)}
              disabled={sqlRunning}
              className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded bg-[#0f766e] text-white text-[13px] font-semibold cursor-pointer disabled:opacity-60"
            >
              <Play size={14} />
              {sqlRunning ? 'Consultando RDS...' : 'Ejecutar SQL en Amazon RDS'}
            </button>
          </div>

          <div>
            <p className="text-[12.5px] text-[#5a6877] mb-2">
              {activeSqlSpec ? activeSqlSpec.description : 'Escribe cualquier consulta SELECT (solo lectura) sobre glympho_dw o glympho_oltp.'}
            </p>
            <textarea
              value={customSql}
              onChange={(e) => setCustomSql(e.target.value)}
              rows={7}
              spellCheck={false}
              className="w-full p-3 rounded bg-[#14202b] text-[#e2e8f0] text-[12px] font-mono-num leading-relaxed border border-[#2d3b4e] focus:outline-none focus:border-[#0f766e]"
              placeholder="SELECT * FROM glympho_dw.hecho_evaluacion_psqi LIMIT 10;"
            />
          </div>

          {sqlError && (
            <div className="p-2.5 rounded bg-[#fef2f2] border border-[#fecaca] text-[#991b1b] text-[12.5px]">
              {sqlError}
            </div>
          )}

          {sqlResult && (
            <div>
              <div className="flex flex-wrap items-center justify-between gap-2 text-[12px] text-[#5a6877] mb-2 font-mono-num">
                <span>Motor: <strong className="text-[#14202b]">{sqlResult.engine}</strong></span>
                <span>Filas: <strong className="text-[#14202b]">{sqlResult.row_count}</strong> · Tiempo: <strong className="text-[#0f766e]">{sqlResult.elapsed_ms} ms</strong></span>
              </div>
              <div className="overflow-x-auto border border-[#dce2ea] rounded">
                <table className="w-full text-[12.5px] border-collapse">
                  <thead>
                    <tr className="bg-[#0f766e] text-white text-left">
                      {sqlResult.columns.map((c) => (
                        <th key={c} className="px-3 py-2 font-mono-num text-[11.5px] whitespace-nowrap">{c}</th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {sqlResult.rows.map((r, idx) => (
                      <tr key={idx} className="border-b border-[#eef2f6] odd:bg-white even:bg-[#f8fafc]">
                        {sqlResult.columns.map((c) => (
                          <td key={c} className="px-3 py-1.5 font-mono-num whitespace-nowrap">
                            {r[c] ?? '–'}
                          </td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}
        </div>
      ) : (
        report && <ClinicalReportTable report={report} />
      )}

      <div className="mt-4 bg-white border border-[#dce2ea] rounded-lg p-4">
        <h3 className="text-[14px] font-semibold text-[#14202b] mb-2">Historial de Exportaciones (reporte_generado)</h3>
        {history.length === 0 ? (
          <p className="text-[12px] text-[#5a6877]">Aún no se han generado descargas en esta sesión.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-[12.5px] border-collapse">
              <thead>
                <tr className="border-b border-[#dce2ea] text-left text-[11px] uppercase text-[#5a6877]">
                  <th className="py-1.5 pr-3">Fecha</th>
                  <th className="py-1.5 pr-3">Reporte</th>
                  <th className="py-1.5 pr-3">Formato</th>
                  <th className="py-1.5">Generado por</th>
                </tr>
              </thead>
              <tbody>
                {history.map((h) => (
                  <tr key={h.id} className="border-b border-[#f1f5f9]">
                    <td className="py-1.5 pr-3 font-mono-num">{h.fecha.slice(0, 19).replace('T', ' ')}</td>
                    <td className="py-1.5 pr-3">{h.tipo}</td>
                    <td className="py-1.5 pr-3 uppercase font-mono-num">{h.formato}</td>
                    <td className="py-1.5 text-[#5a6877]">{h.generado_por}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
};

import React, { useEffect, useState } from 'react';
import { RefreshCw, Save, Trash2, Plus, Pencil, Check, X, Play } from 'lucide-react';
import { apiFetch } from '../services/api';

export const AdminPage: React.FC = () => {
  const [rules, setRules] = useState<any[]>([]);
  const [users, setUsers] = useState<any[]>([]);
  const [etlLogs, setEtlLogs] = useState<any[]>([]);
  const [aiLogs, setAiLogs] = useState<any[]>([]);
  const [aiConfig, setAiConfig] = useState<any>(null);
  const [geminiKey, setGeminiKey] = useState('');
  const [msg, setMsg] = useState('');
  const [etlRunning, setEtlRunning] = useState(false);
  const [reevalRunning, setReevalRunning] = useState(false);

  // Edición inline de regla
  const [editingRuleId, setEditingRuleId] = useState<number | null>(null);
  const [editVal, setEditVal] = useState<number>(0);
  const [editSev, setEditSev] = useState<string>('Moderada');
  const [editText, setEditText] = useState<string>('');

  // Nueva regla simple
  const [newCode, setNewCode] = useState('R-CUSTOM-01');
  const [newName, setNewName] = useState('');
  const [newKpi, setNewKpi] = useState('PSQI');
  const [newOp, setNewOp] = useState('>');
  const [newVal, setNewVal] = useState(8);
  const [newSev, setNewSev] = useState('Moderada');
  const [newText, setNewText] = useState('');

  const loadAll = () => {
    apiFetch<any[]>('/api/admin/rules').then(setRules).catch(() => {});
    apiFetch<any[]>('/api/admin/users').then(setUsers).catch(() => {});
    apiFetch<any[]>('/api/admin/etl/logs').then(setEtlLogs).catch(() => {});
    apiFetch<any[]>('/api/admin/ai-logs').then(setAiLogs).catch(() => {});
    apiFetch('/api/admin/ai-config').then(setAiConfig).catch(() => {});
  };

  useEffect(() => {
    loadAll();
  }, []);

  const handleToggleRule = async (r: any) => {
    setReevalRunning(true);
    try {
      await apiFetch(`/api/admin/rules/${r.regla_id}`, {
        method: 'PUT',
        body: JSON.stringify({ ...r, activo: !r.activo }),
      });
      setMsg(`Regla ${r.codigo_regla} actualizada y cohorte re-evaluada.`);
      loadAll();
    } finally {
      setReevalRunning(false);
    }
  };

  const startEditRule = (r: any) => {
    setEditingRuleId(r.regla_id);
    setEditVal(Number(r.umbral_valor));
    setEditSev(r.severidad);
    setEditText(r.texto_recomendacion);
  };

  const handleSaveRuleEdit = async (r: any) => {
    setReevalRunning(true);
    try {
      const updatedCond = `${r.kpi_objetivo} ${r.operador} ${editVal}`;
      await apiFetch(`/api/admin/rules/${r.regla_id}`, {
        method: 'PUT',
        body: JSON.stringify({
          ...r,
          umbral_valor: editVal,
          umbral_condicion: r.codigo_regla === 'R-EVOL-NEG' ? r.umbral_condicion : updatedCond,
          severidad: editSev,
          texto_recomendacion: editText,
        }),
      });
      setEditingRuleId(null);
      setMsg(`Regla ${r.codigo_regla} editada y cohorte re-evaluada automáticamente.`);
      loadAll();
    } finally {
      setReevalRunning(false);
    }
  };

  const handleReevaluateAll = async () => {
    setReevalRunning(true);
    try {
      const res = await apiFetch<any>('/api/admin/rules/reevaluate', { method: 'POST' });
      setMsg(
        `Reglas re-evaluadas en ${res.participantes} participantes: ${res.disparos} disparos activos (ALPS P25=${res.alps_p25}, ETL #${res.etl?.log_id}).`
      );
      loadAll();
    } finally {
      setReevalRunning(false);
    }
  };

  const handleCreateRule = async (e: React.FormEvent) => {
    e.preventDefault();
    await apiFetch('/api/admin/rules', {
      method: 'POST',
      body: JSON.stringify({
        codigo_regla: newCode,
        nombre_regla: newName,
        umbral_condicion: `${newKpi} ${newOp} ${newVal}`,
        kpi_objetivo: newKpi,
        operador: newOp,
        umbral_valor: newVal,
        severidad: newSev,
        tipo_recomendacion: 'Regla personalizada BI',
        texto_recomendacion: newText,
        activo: true,
      }),
    });
    setNewName('');
    setNewText('');
    setMsg(`Regla ${newCode} creada.`);
    loadAll();
  };

  const handleDeleteRule = async (id: number) => {
    await apiFetch(`/api/admin/rules/${id}`, { method: 'DELETE' });
    setMsg('Regla eliminada.');
    loadAll();
  };

  const handleRunEtl = async () => {
    setEtlRunning(true);
    try {
      const res = await apiFetch<any>('/api/admin/etl/run', { method: 'POST' });
      setMsg(`ETL ejecutado (#${res.log_id}): ${res.filas_cargadas} registros cargados en glympho_dw.`);
      loadAll();
    } finally {
      setEtlRunning(false);
    }
  };

  const handleRoleChange = async (userId: number, rol: string) => {
    await apiFetch(`/api/admin/users/${userId}/role`, {
      method: 'PATCH',
      body: JSON.stringify({ rol }),
    });
    setMsg('Rol de usuario actualizado.');
    loadAll();
  };

  const handleSaveGeminiKey = async (e: React.FormEvent) => {
    e.preventDefault();
    await apiFetch('/api/admin/ai-config', {
      method: 'PUT',
      body: JSON.stringify({ gemini_api_key: geminiKey }),
    });
    setGeminiKey('');
    setMsg('Configuración de Google Gemini actualizada.');
    loadAll();
  };

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-[20px] font-bold text-[#14202b]">
            Administración · Motor de Reglas, Auditoría IA y Pipeline ETL
          </h1>
          <p className="text-[13px] text-[#5a6877]">
            Configura umbrales clínicos en <span className="font-mono-num">regla_decision</span>, audita interpretaciones Gemini y ejecuta el ETL sobre Amazon RDS.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            disabled={reevalRunning}
            onClick={handleReevaluateAll}
            className="inline-flex items-center gap-1.5 px-3 py-2 rounded bg-[#3b4990] hover:bg-[#2f3b76] text-white text-[13px] font-semibold cursor-pointer disabled:opacity-60"
          >
            <Play size={14} />
            {reevalRunning ? 'Re-evaluando...' : 'Re-evaluar reglas en cohorte'}
          </button>
          <button
            type="button"
            disabled={etlRunning}
            onClick={handleRunEtl}
            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded bg-[#0f766e] hover:bg-[#0d625b] text-white text-[13px] font-semibold cursor-pointer disabled:opacity-60"
          >
            <RefreshCw size={14} className={etlRunning ? 'animate-spin' : ''} />
            {etlRunning ? 'Ejecutando ETL...' : 'Ejecutar ETL Manual'}
          </button>
        </div>
      </div>

      {msg && (
        <div className="p-2.5 rounded bg-[#ecfdf5] border border-[#bbf7d0] text-[#15803d] text-[12.5px] font-medium">
          {msg}
        </div>
      )}

      <div className="bg-white border border-[#dce2ea] rounded-lg p-4 space-y-3">
        <h2 className="text-[14px] font-semibold text-[#14202b]">
          Reglas Deterministas en Base de Datos (glympho_oltp.regla_decision)
        </h2>
        <div className="overflow-x-auto">
          <table className="w-full text-[12.5px] border-collapse">
            <thead>
              <tr className="bg-[#f8fafc] border-b border-[#dce2ea] text-left text-[11px] uppercase text-[#5a6877]">
                <th className="py-2 px-2">Código</th>
                <th className="py-2 px-2">Regla / Condición</th>
                <th className="py-2 px-2">Severidad / Umbral</th>
                <th className="py-2 px-2">Recomendación</th>
                <th className="py-2 px-2 text-right">Casos / Acción</th>
              </tr>
            </thead>
            <tbody>
              {rules.map((r) => {
                const isEditing = editingRuleId === r.regla_id;
                return (
                  <tr key={r.regla_id} className="border-b border-[#f1f5f9] align-top">
                    <td className="py-2 px-2 font-mono-num font-semibold text-[#0f766e] whitespace-nowrap">
                      {r.codigo_regla}
                    </td>
                    <td className="py-2 px-2">
                      <div className="font-semibold text-[#14202b]">{r.nombre_regla}</div>
                      <div className="text-[11px] font-mono-num text-[#5a6877]">{r.umbral_condicion}</div>
                      {r.referencia_cientifica && (
                        <div className="text-[10.5px] text-[#64748b] mt-0.5">{r.referencia_cientifica}</div>
                      )}
                    </td>
                    <td className="py-2 px-2 whitespace-nowrap">
                      {isEditing ? (
                        <div className="space-y-1">
                          <select
                            value={editSev}
                            onChange={(e) => setEditSev(e.target.value)}
                            className="block text-[11.5px] border border-[#dce2ea] rounded px-1.5 py-0.5 bg-white"
                          >
                            <option value="Informativa">Informativa</option>
                            <option value="Moderada">Moderada</option>
                            <option value="Critica">Critica</option>
                          </select>
                          <div className="flex items-center gap-1 text-[11px] font-mono-num text-[#5a6877]">
                            <span>{r.kpi_objetivo} {r.operador}</span>
                            <input
                              type="number"
                              step="0.01"
                              value={editVal}
                              onChange={(e) => setEditVal(Number(e.target.value))}
                              className="w-16 px-1.5 py-0.5 border border-[#0f766e] rounded text-[#14202b]"
                            />
                          </div>
                        </div>
                      ) : (
                        <div>
                          <span className={`inline-block text-[11px] font-semibold px-2 py-0.5 rounded border ${
                            r.severidad === 'Critica'
                              ? 'bg-[#fef2f2] text-[#b91c1c] border-[#fecaca]'
                              : r.severidad === 'Moderada'
                              ? 'bg-[#fffbeb] text-[#b45309] border-[#fde68a]'
                              : 'bg-[#eef2ff] text-[#3b4990] border-[#c7d2fe]'
                          }`}>
                            {r.severidad}
                          </span>
                          <div className="text-[10.5px] font-mono-num text-[#5a6877] mt-1">
                            Umbral: {r.umbral_valor}
                          </div>
                        </div>
                      )}
                    </td>
                    <td className="py-2 px-2 text-[#334155] max-w-[360px]">
                      {isEditing ? (
                        <textarea
                          rows={2}
                          value={editText}
                          onChange={(e) => setEditText(e.target.value)}
                          className="w-full px-2 py-1 text-[12px] border border-[#0f766e] rounded"
                        />
                      ) : (
                        r.texto_recomendacion
                      )}
                    </td>
                    <td className="py-2 px-2 text-right whitespace-nowrap">
                      <div className="font-mono-num text-[11px] font-semibold text-[#14202b] mb-1">
                        {r.disparos_activos ?? 0} disparos
                      </div>
                      <div className="inline-flex items-center gap-1.5">
                        {isEditing ? (
                          <>
                            <button
                              type="button"
                              onClick={() => handleSaveRuleEdit(r)}
                              className="inline-flex items-center gap-0.5 px-2 py-0.5 rounded bg-[#0f766e] text-white text-[11px] font-semibold cursor-pointer"
                              title="Guardar cambios y re-evaluar"
                            >
                              <Check size={12} /> Guardar
                            </button>
                            <button
                              type="button"
                              onClick={() => setEditingRuleId(null)}
                              className="inline-flex items-center gap-0.5 px-1.5 py-0.5 rounded border border-[#dce2ea] text-[#5a6877] text-[11px] cursor-pointer"
                              title="Cancelar"
                            >
                              <X size={12} />
                            </button>
                          </>
                        ) : (
                          <>
                            <button
                              type="button"
                              onClick={() => handleToggleRule(r)}
                              className={`px-2 py-0.5 rounded text-[11px] font-semibold border cursor-pointer ${
                                r.activo ? 'bg-[#ecfdf5] text-[#15803d] border-[#bbf7d0]' : 'bg-[#f1f5f9] text-[#5a6877] border-[#dce2ea]'
                              }`}
                            >
                              {r.activo ? 'Activa' : 'Inactiva'}
                            </button>
                            <button
                              type="button"
                              onClick={() => startEditRule(r)}
                              className="text-[#3b4990] hover:text-[#1e293b] cursor-pointer p-0.5"
                              title="Editar umbral o recomendación"
                            >
                              <Pencil size={13} />
                            </button>
                            <button
                              type="button"
                              onClick={() => handleDeleteRule(r.regla_id)}
                              className="text-[#b91c1c] hover:underline cursor-pointer p-0.5"
                              title="Eliminar regla"
                            >
                              <Trash2 size={14} />
                            </button>
                          </>
                        )}
                      </div>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>

        <form onSubmit={handleCreateRule} className="grid grid-cols-1 md:grid-cols-6 gap-2 pt-2 border-t border-[#eef2f6]">
          <input value={newCode} onChange={(e) => setNewCode(e.target.value)} placeholder="Código" required className="px-2 py-1 text-[12px] font-mono-num border border-[#dce2ea] rounded" />
          <input value={newName} onChange={(e) => setNewName(e.target.value)} placeholder="Nombre regla" required className="px-2 py-1 text-[12px] border border-[#dce2ea] rounded" />
          <div className="flex gap-1">
            <select value={newKpi} onChange={(e) => setNewKpi(e.target.value)} className="px-1.5 py-1 text-[12px] border border-[#dce2ea] rounded">
              {['PSQI', 'C1', 'C2', 'C3', 'C4', 'C5', 'C6', 'C7', 'ALPS', 'DELTA_PSQI', 'DELTA_ALPS'].map((k) => (
                <option key={k} value={k}>{k}</option>
              ))}
            </select>
            <select value={newOp} onChange={(e) => setNewOp(e.target.value)} className="px-1.5 py-1 text-[12px] border border-[#dce2ea] rounded">
              {['>', '>=', '<', '<='].map((op) => <option key={op} value={op}>{op}</option>)}
            </select>
            <input type="number" step="0.01" value={newVal} onChange={(e) => setNewVal(Number(e.target.value))} className="w-16 px-1.5 py-1 text-[12px] font-mono-num border border-[#dce2ea] rounded" />
          </div>
          <select value={newSev} onChange={(e) => setNewSev(e.target.value)} className="px-2 py-1 text-[12px] border border-[#dce2ea] rounded">
            <option value="Informativa">Informativa</option>
            <option value="Moderada">Moderada</option>
            <option value="Critica">Critica</option>
          </select>
          <input value={newText} onChange={(e) => setNewText(e.target.value)} placeholder="Texto recomendación" required className="px-2 py-1 text-[12px] border border-[#dce2ea] rounded" />
          <button type="submit" className="inline-flex items-center justify-center gap-1 px-2.5 py-1 rounded bg-[#0f766e] text-white text-[12px] font-semibold cursor-pointer">
            <Plus size={13} /> Crear regla
          </button>
        </form>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <div className="bg-white border border-[#dce2ea] rounded-lg p-4">
          <h2 className="text-[14px] font-semibold text-[#14202b] mb-2">
            Auditoría de Interpretaciones IA (interpretacion_gemini)
          </h2>
          <div className="max-h-[240px] overflow-y-auto space-y-1.5">
            {aiLogs.map((l) => (
              <div key={l.interpretacion_id} className="p-2 rounded border border-[#eef2f6] bg-[#f8fafc] text-[12px]">
                <div className="flex justify-between font-mono-num text-[11px] text-[#5a6877]">
                  <span>{l.nivel_resumen} ({l.participante_codigo || 'Cohorte'}) · {l.modelo_llm}</span>
                  <span className={l.estado_validacion === 'APROBADA' ? 'text-[#15803d] font-semibold' : 'text-[#b91c1c] font-semibold'}>
                    {l.estado_validacion}
                  </span>
                </div>
                <p className="text-[#334155] mt-1 whitespace-pre-line text-[11.5px] leading-relaxed">
                  {String(l.resumen_texto || '').replace(/\s*\|\s*/g, '\n')}
                </p>
              </div>
            ))}
          </div>
        </div>

        <div className="bg-white border border-[#dce2ea] rounded-lg p-4">
          <h2 className="text-[14px] font-semibold text-[#14202b] mb-2">
            Logs de Ejecución ETL (etl_ejecucion_log)
          </h2>
          <div className="overflow-x-auto max-h-[240px]">
            <table className="w-full text-[12px] border-collapse">
              <thead>
                <tr className="border-b border-[#dce2ea] text-left text-[11px] uppercase text-[#5a6877]">
                  <th className="py-1.5">Origen</th>
                  <th className="py-1.5">Estado</th>
                  <th className="py-1.5 text-right">Leídas / Cargadas</th>
                </tr>
              </thead>
              <tbody>
                {etlLogs.map((e) => (
                  <tr key={e.id} className="border-b border-[#f1f5f9]">
                    <td className="py-1.5 font-mono-num">{e.origen}</td>
                    <td className="py-1.5 text-[#0f766e] font-semibold">{e.estado}</td>
                    <td className="py-1.5 text-right font-mono-num">{e.filas_leidas} / {e.filas_cargadas}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <div className="bg-white border border-[#dce2ea] rounded-lg p-4">
          <h2 className="text-[14px] font-semibold text-[#14202b] mb-2">Usuarios y Roles RBAC</h2>
          <table className="w-full text-[12.5px] border-collapse">
            <thead>
              <tr className="border-b border-[#dce2ea] text-left text-[11px] uppercase text-[#5a6877]">
                <th className="py-1.5">Correo</th>
                <th className="py-1.5">Código</th>
                <th className="py-1.5">Rol</th>
              </tr>
            </thead>
            <tbody>
              {users.map((u) => (
                <tr key={u.id} className="border-b border-[#f1f5f9]">
                  <td className="py-1.5">{u.email}</td>
                  <td className="py-1.5 font-mono-num text-[#5a6877]">{u.participante_codigo || '–'}</td>
                  <td className="py-1.5">
                    <select value={u.rol} onChange={(e) => handleRoleChange(u.id, e.target.value)} className="text-[12px] border border-[#dce2ea] rounded px-2 py-0.5">
                      {['participante', 'investigador', 'analista', 'admin'].map((r) => (
                        <option key={r} value={r}>{r}</option>
                      ))}
                    </select>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        <div className="bg-white border border-[#dce2ea] rounded-lg p-4">
          <h2 className="text-[14px] font-semibold text-[#14202b] mb-2">Configuración Google Gemini API</h2>
          <p className="text-[12px] text-[#5a6877] mb-3">
            Estado actual: <strong>{aiConfig?.configured ? `Configurada (${aiConfig.masked_key}) · ${aiConfig.model}` : 'Sin clave (usando respaldo local determinista)'}</strong>
          </p>
          <form onSubmit={handleSaveGeminiKey} className="flex gap-2">
            <input
              type="password"
              value={geminiKey}
              onChange={(e) => setGeminiKey(e.target.value)}
              placeholder="Pegar nueva GEMINI_API_KEY"
              className="flex-1 px-3 py-1.5 text-[12.5px] border border-[#dce2ea] rounded"
            />
            <button type="submit" className="inline-flex items-center gap-1 px-3 py-1.5 rounded bg-[#0f766e] text-white text-[12.5px] font-semibold cursor-pointer">
              <Save size={14} /> Guardar
            </button>
          </form>
        </div>
      </div>
    </div>
  );
};

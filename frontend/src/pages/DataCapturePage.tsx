import React, { useEffect, useState } from 'react';
import { CheckCircle2, FileDown, Upload, ClipboardList, BrainCircuit } from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import { apiDownload, apiFetch } from '../services/api';

const PSQI_ITEM_LABELS: { key: string; label: string }[] = [
  { key: '5a', label: '5a. No poder conciliar el sueño en la primera media hora' },
  { key: '5b', label: '5b. Despertarse en mitad de la noche o de madrugada' },
  { key: '5c', label: '5c. Tener que levantarse para ir al baño' },
  { key: '5d', label: '5d. No poder respirar bien' },
  { key: '5e', label: '5e. Toser o roncar ruidosamente' },
  { key: '5f', label: '5f. Sentir frío' },
  { key: '5g', label: '5g. Sentir demasiado calor' },
  { key: '5h', label: '5h. Tener pesadillas o malos sueños' },
  { key: '5i', label: '5i. Sufrir dolores' },
  { key: '5j', label: '5j. Otras razones que perturben el sueño' },
  { key: '6', label: '6. Calidad subjetiva global del sueño (0=Muy buena .. 3=Muy mala)' },
  { key: '7', label: '7. Uso de medicación para dormir en el último mes' },
  { key: '8', label: '8. Somnolencia diurna (dificultad para mantenerse despierto)' },
  { key: '9', label: '9. Falta de ánimo o entusiasmo para realizar tareas' },
];

const DEFAULT_ITEMS: Record<string, number> = {
  '5a': 1, '5b': 1, '5c': 0, '5d': 0, '5e': 0,
  '5f': 0, '5g': 1, '5h': 0, '5i': 0, '5j': 0,
  '6': 1, '7': 0, '8': 1, '9': 1,
};

export const DataCapturePage: React.FC = () => {
  const { user } = useAuth();
  const [tab, setTab] = useState<'psqi' | 'alps' | 'csv'>('psqi');
  const [participants, setParticipants] = useState<any[]>([]);
  const [codigo, setCodigo] = useState(user?.participante_codigo || 'UNT-001');

  // PSQI form state
  const [consent, setConsent] = useState(true);
  const [fechaEval, setFechaEval] = useState(new Date().toISOString().slice(0, 10));
  const [horaAcostarse, setHoraAcostarse] = useState('23:30');
  const [latencia, setLatencia] = useState(25);
  const [horaLevantarse, setHoraLevantarse] = useState('06:30');
  const [horasReal, setHorasReal] = useState(6.2);
  const [items, setItems] = useState<Record<string, number>>(DEFAULT_ITEMS);
  const [psqiRes, setPsqiRes] = useState<any>(null);
  const [psqiErr, setPsqiErr] = useState('');

  // DTI-ALPS form state
  const [fechaAlps, setFechaAlps] = useState(new Date().toISOString().slice(0, 10));
  const [pipeline, setPipeline] = useState('FSL / TBSS + ROI manual');
  const [roiDesc, setRoiDesc] = useState('ROI Esferica 5mm (Fibras Proyeccion y Asociacion)');
  const [dxxProy, setDxxProy] = useState(0.712);
  const [dxxAsoc, setDxxAsoc] = useState(0.698);
  const [dyyProy, setDyyProy] = useState(0.452);
  const [dzzAsoc, setDzzAsoc] = useState(0.448);
  const [alpsRes, setAlpsRes] = useState<any>(null);
  const [alpsErr, setAlpsErr] = useState('');

  // CSV upload state
  const [csvFile, setCsvFile] = useState<File | null>(null);
  const [csvRes, setCsvRes] = useState<any>(null);
  const [csvErr, setCsvErr] = useState('');
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    apiFetch<any[]>('/api/dashboard/participants')
      .then((rows) => {
        setParticipants(rows);
        if (user?.participante_codigo) setCodigo(user.participante_codigo);
        else if (rows.length > 0) setCodigo(rows[0].codigo);
      })
      .catch(() => {});
  }, [user]);

  const liveAlpsPreview =
    dyyProy + dzzAsoc > 0 ? ((dxxProy + dxxAsoc) / 2 / ((dyyProy + dzzAsoc) / 2)).toFixed(4) : '–';

  const livePsqiPreview = (() => {
    const recode06 = (t: number) => (t === 0 ? 0 : t <= 2 ? 1 : t <= 4 ? 2 : 3);
    const c1 = items['6'] ?? 0;
    const latScore = latencia <= 15 ? 0 : latencia <= 30 ? 1 : latencia <= 60 ? 2 : 3;
    const c2 = recode06(latScore + (items['5a'] ?? 0));
    const c3 = horasReal > 7 ? 0 : horasReal >= 6 ? 1 : horasReal >= 5 ? 2 : 3;
    const [bh, bm] = (horaAcostarse || '23:30').split(':').map(Number);
    const [wh, wm] = (horaLevantarse || '06:30').split(':').map(Number);
    let diffMin = (wh || 0) * 60 + (wm || 0) - ((bh || 0) * 60 + (bm || 0));
    if (diffMin <= 0) diffMin += 24 * 60;
    const tib = diffMin / 60;
    const effPct = tib > 0 ? (horasReal / tib) * 100 : 0;
    const c4 = effPct >= 85 ? 0 : effPct >= 75 ? 1 : effPct >= 65 ? 2 : 3;
    const c5Sum = ['b', 'c', 'd', 'e', 'f', 'g', 'h', 'i', 'j'].reduce(
      (acc, ch) => acc + (items[`5${ch}`] ?? 0),
      0
    );
    const c5 = c5Sum === 0 ? 0 : c5Sum <= 9 ? 1 : c5Sum <= 18 ? 2 : 3;
    const c6 = items['7'] ?? 0;
    const c7 = recode06((items['8'] ?? 0) + (items['9'] ?? 0));
    const total = c1 + c2 + c3 + c4 + c5 + c6 + c7;
    const cat =
      total <= 5
        ? 'Buena calidad (0-5)'
        : total <= 10
        ? 'Mala calidad leve/moderada (6-10)'
        : total <= 15
        ? 'Bastante mala (11-15)'
        : 'Mala calidad severa (16-21)';
    return { c1, c2, c3, c4, c5, c6, c7, total, effPct: effPct.toFixed(1), cat, isMal: total > 5 };
  })();

  const handleSubmitPsqi = async (e: React.FormEvent) => {
    e.preventDefault();
    setPsqiErr('');
    setPsqiRes(null);
    setBusy(true);
    try {
      const res = await apiFetch('/api/capture/psqi', {
        method: 'POST',
        body: JSON.stringify({
          participante_codigo: codigo,
          consentimiento_aceptado: consent,
          fecha_evaluacion: fechaEval,
          hora_acostarse: horaAcostarse,
          minutos_latencia: latencia,
          hora_levantarse: horaLevantarse,
          horas_sueno_real: horasReal,
          psqi_items: items,
        }),
      });
      setPsqiRes(res);
    } catch (err) {
      setPsqiErr(err instanceof Error ? err.message : 'Error al registrar PSQI');
    } finally {
      setBusy(false);
    }
  };

  const handleSubmitAlps = async (e: React.FormEvent) => {
    e.preventDefault();
    setAlpsErr('');
    setAlpsRes(null);
    setBusy(true);
    try {
      const res = await apiFetch('/api/capture/alps', {
        method: 'POST',
        body: JSON.stringify({
          participante_codigo: codigo,
          fecha_resonancia: fechaAlps,
          pipeline,
          roi_descripcion: roiDesc,
          dxx_proy: dxxProy,
          dxx_asoc: dxxAsoc,
          dyy_proy: dyyProy,
          dzz_asoc: dzzAsoc,
        }),
      });
      setAlpsRes(res);
    } catch (err) {
      setAlpsErr(err instanceof Error ? err.message : 'Error al registrar DTI-ALPS');
    } finally {
      setBusy(false);
    }
  };

  const handleUploadCsv = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!csvFile) return;
    setCsvErr('');
    setCsvRes(null);
    setBusy(true);
    try {
      const fd = new FormData();
      fd.append('file', csvFile);
      const res = await apiFetch('/api/capture/alps-csv', { method: 'POST', body: fd });
      setCsvRes(res);
    } catch (err) {
      setCsvErr(err instanceof Error ? err.message : 'Error al procesar CSV DTI-ALPS');
    } finally {
      setBusy(false);
    }
  };

  return (
    <div>
      <div className="flex flex-wrap items-end justify-between gap-3 mb-4">
        <div>
          <h1 className="text-[20px] font-bold text-[#14202b]">
            Captura de Instrumentos · PSQI Digital y Medición DTI-ALPS
          </h1>
          <p className="text-[13px] text-[#5a6877]">
            Digitaliza los 19 ítems del PSQI y las mediciones MRI-DTI (FSL/alps) con cálculo, reglas deterministas y ETL automático a Amazon RDS.
          </p>
        </div>

        <select
          value={codigo}
          disabled={user?.rol === 'participante'}
          onChange={(e) => setCodigo(e.target.value)}
          className="text-[13px] font-mono-num border border-[#dce2ea] rounded px-3 py-1.5 bg-white"
        >
          {participants.map((p) => (
            <option key={p.codigo} value={p.codigo}>
              {p.codigo} · {p.facultad}
            </option>
          ))}
        </select>
      </div>

      <div className="flex flex-wrap gap-1.5 mb-4">
        <button
          type="button"
          onClick={() => setTab('psqi')}
          className={`inline-flex items-center gap-1.5 px-3.5 py-2 rounded-md text-[13px] font-medium border cursor-pointer ${
            tab === 'psqi' ? 'bg-[#0f766e] text-white border-[#0f766e]' : 'bg-white text-[#334155] border-[#dce2ea]'
          }`}
        >
          <ClipboardList size={15} />
          1 · Cuestionario PSQI (19 ítems)
        </button>
        <button
          type="button"
          onClick={() => setTab('alps')}
          className={`inline-flex items-center gap-1.5 px-3.5 py-2 rounded-md text-[13px] font-medium border cursor-pointer ${
            tab === 'alps' ? 'bg-[#0f766e] text-white border-[#0f766e]' : 'bg-white text-[#334155] border-[#dce2ea]'
          }`}
        >
          <BrainCircuit size={15} />
          2 · Registro DTI-ALPS (MRI-DTI)
        </button>
        <button
          type="button"
          onClick={() => setTab('csv')}
          className={`inline-flex items-center gap-1.5 px-3.5 py-2 rounded-md text-[13px] font-medium border cursor-pointer ${
            tab === 'csv' ? 'bg-[#0f766e] text-white border-[#0f766e]' : 'bg-white text-[#334155] border-[#dce2ea]'
          }`}
        >
          <Upload size={15} />
          3 · Carga Masiva CSV (DTI-ALPS)
        </button>
      </div>

      {tab === 'psqi' && (
        <form onSubmit={handleSubmitPsqi} className="bg-white border border-[#dce2ea] rounded-lg p-4 space-y-4">
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3">
            <div>
              <label className="block text-[12px] font-medium text-[#334155] mb-1">Fecha evaluación</label>
              <input type="date" value={fechaEval} onChange={(e) => setFechaEval(e.target.value)} required className="w-full px-2.5 py-1.5 text-[13px] border border-[#dce2ea] rounded" />
            </div>
            <div>
              <label className="block text-[12px] font-medium text-[#334155] mb-1">Hora acostarse</label>
              <input type="time" value={horaAcostarse} onChange={(e) => setHoraAcostarse(e.target.value)} required className="w-full px-2.5 py-1.5 text-[13px] border border-[#dce2ea] rounded" />
            </div>
            <div>
              <label className="block text-[12px] font-medium text-[#334155] mb-1">Latencia dormir (min)</label>
              <input type="number" min={0} max={360} value={latencia} onChange={(e) => setLatencia(Number(e.target.value))} required className="w-full px-2.5 py-1.5 text-[13px] border border-[#dce2ea] rounded" />
            </div>
            <div>
              <label className="block text-[12px] font-medium text-[#334155] mb-1">Hora levantarse</label>
              <input type="time" value={horaLevantarse} onChange={(e) => setHoraLevantarse(e.target.value)} required className="w-full px-2.5 py-1.5 text-[13px] border border-[#dce2ea] rounded" />
            </div>
            <div>
              <label className="block text-[12px] font-medium text-[#334155] mb-1">Horas reales dormidas</label>
              <input type="number" step="0.1" min={1} max={16} value={horasReal} onChange={(e) => setHorasReal(Number(e.target.value))} required className="w-full px-2.5 py-1.5 text-[13px] border border-[#dce2ea] rounded" />
            </div>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-2.5">
            {PSQI_ITEM_LABELS.map((it) => (
              <div key={it.key} className="flex items-center justify-between gap-2 p-2 rounded border border-[#eef2f6] bg-[#f8fafc]">
                <span className="text-[12px] text-[#334155]">{it.label}</span>
                <select
                  value={items[it.key]}
                  onChange={(e) => setItems((prev) => ({ ...prev, [it.key]: Number(e.target.value) }))}
                  className="text-[12px] font-mono-num border border-[#dce2ea] rounded px-2 py-1 bg-white shrink-0"
                >
                  <option value={0}>0 · Ninguna / Muy buena</option>
                  <option value={1}>1 · &lt;1/sem / Bastante buena</option>
                  <option value={2}>2 · 1-2/sem / Bastante mala</option>
                  <option value={3}>3 · &ge;3/sem / Muy mala</option>
                </select>
              </div>
            ))}
          </div>

          <label className="flex items-center gap-2 text-[12px] text-[#334155]">
            <input type="checkbox" checked={consent} onChange={(e) => setConsent(e.target.checked)} className="accent-[#0f766e]" />
            Confirmo consentimiento informado para el registro anonimizado de esta evaluación PSQI.
          </label>

          <div className="p-3 rounded-lg border border-[#dce2ea] bg-[#f8fafc] flex flex-wrap items-center justify-between gap-3">
            <div>
              <div className="text-[11px] font-semibold uppercase tracking-wide text-[#5a6877]">
                Vista previa en tiempo real (Algoritmo Buysse et al., 1989)
              </div>
              <div className="font-mono-num text-[12px] text-[#14202b] mt-0.5">
                C1={livePsqiPreview.c1} · C2={livePsqiPreview.c2} · C3={livePsqiPreview.c3} · C4={livePsqiPreview.c4} ({livePsqiPreview.effPct}%) · C5={livePsqiPreview.c5} · C6={livePsqiPreview.c6} · C7={livePsqiPreview.c7}
              </div>
            </div>
            <div className="text-right">
              <span className={`font-mono-num text-[18px] font-bold ${livePsqiPreview.isMal ? 'text-[#b91c1c]' : 'text-[#0f766e]'}`}>
                Global: {livePsqiPreview.total} / 21
              </span>
              <div className={`text-[11.5px] font-semibold ${livePsqiPreview.isMal ? 'text-[#b91c1c]' : 'text-[#0f766e]'}`}>
                {livePsqiPreview.cat}
              </div>
            </div>
          </div>

          {psqiErr && <div className="p-2.5 rounded bg-[#fef2f2] border border-[#fecaca] text-[#b91c1c] text-[12.5px]">{psqiErr}</div>}

          <button type="submit" disabled={busy} className="px-4 py-2 rounded bg-[#0f766e] hover:bg-[#0d625b] text-white text-[13px] font-semibold cursor-pointer disabled:opacity-60">
            {busy ? 'Calculando C1–C7 y cargando Data Mart...' : 'Guardar Evaluación PSQI y Ejecutar ETL'}
          </button>

          {psqiRes && (
            <div className="p-3 rounded bg-[#ecfdf5] border border-[#bbf7d0] text-[12.5px] space-y-1">
              <div className="flex items-center gap-1.5 font-semibold text-[#15803d]">
                <CheckCircle2 size={15} />
                Evaluación PSQI guardada para {psqiRes.participante_codigo}: Global = {psqiRes.psqi.psqi_global} pts ({psqiRes.psqi.categoria_psqi})
              </div>
              <div className="font-mono-num text-[12px] text-[#14202b]">
                Componentes: C1={psqiRes.psqi.c1_calidad} · C2={psqiRes.psqi.c2_latencia} · C3={psqiRes.psqi.c3_duracion} · C4={psqiRes.psqi.c4_eficiencia} · C5={psqiRes.psqi.c5_alteraciones} · C6={psqiRes.psqi.c6_medicacion} · C7={psqiRes.psqi.c7_disfuncion}
              </div>
              <div className="text-[12px] text-[#334155]">
                Reglas disparadas: {psqiRes.reglas_disparadas.length} · Filas ETL actualizadas: {psqiRes.etl?.filas_cargadas ?? 0}
              </div>
            </div>
          )}
        </form>
      )}

      {tab === 'alps' && (
        <form onSubmit={handleSubmitAlps} className="bg-white border border-[#dce2ea] rounded-lg p-4 space-y-4">
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
            <div>
              <label className="block text-[12px] font-medium text-[#334155] mb-1">Fecha de resonancia (MRI-DTI)</label>
              <input type="date" value={fechaAlps} onChange={(e) => setFechaAlps(e.target.value)} required className="w-full px-2.5 py-1.5 text-[13px] border border-[#dce2ea] rounded" />
            </div>
            <div>
              <label className="block text-[12px] font-medium text-[#334155] mb-1">Pipeline de neuroimagen</label>
              <select value={pipeline} onChange={(e) => setPipeline(e.target.value)} className="w-full px-2.5 py-1.5 text-[13px] border border-[#dce2ea] rounded">
                <option value="FSL / TBSS + ROI manual">FSL / TBSS + ROI manual</option>
                <option value="alps automatizado (GitHub)">alps automatizado (GitHub)</option>
              </select>
            </div>
            <div>
              <label className="block text-[12px] font-medium text-[#334155] mb-1">Región de interés (ROI)</label>
              <input type="text" value={roiDesc} onChange={(e) => setRoiDesc(e.target.value)} required className="w-full px-2.5 py-1.5 text-[13px] border border-[#dce2ea] rounded" />
            </div>
          </div>

          <div className="grid grid-cols-2 lg:grid-cols-5 gap-3 items-end">
            <div>
              <label className="block text-[12px] font-mono-num text-[#334155] mb-1">Dxx_proy</label>
              <input type="number" step="0.0001" value={dxxProy} onChange={(e) => setDxxProy(Number(e.target.value))} required className="w-full px-2.5 py-1.5 text-[13px] font-mono-num border border-[#dce2ea] rounded" />
            </div>
            <div>
              <label className="block text-[12px] font-mono-num text-[#334155] mb-1">Dxx_asoc</label>
              <input type="number" step="0.0001" value={dxxAsoc} onChange={(e) => setDxxAsoc(Number(e.target.value))} required className="w-full px-2.5 py-1.5 text-[13px] font-mono-num border border-[#dce2ea] rounded" />
            </div>
            <div>
              <label className="block text-[12px] font-mono-num text-[#334155] mb-1">Dyy_proy</label>
              <input type="number" step="0.0001" value={dyyProy} onChange={(e) => setDyyProy(Number(e.target.value))} required className="w-full px-2.5 py-1.5 text-[13px] font-mono-num border border-[#dce2ea] rounded" />
            </div>
            <div>
              <label className="block text-[12px] font-mono-num text-[#334155] mb-1">Dzz_asoc</label>
              <input type="number" step="0.0001" value={dzzAsoc} onChange={(e) => setDzzAsoc(Number(e.target.value))} required className="w-full px-2.5 py-1.5 text-[13px] font-mono-num border border-[#dce2ea] rounded" />
            </div>
            <div className="p-2 rounded bg-[#f8fafc] border border-[#dce2ea]">
              <div className="text-[11px] text-[#5a6877]">ALPS calculado (vivo)</div>
              <div className="text-[18px] font-bold font-mono-num text-[#0f766e]">{liveAlpsPreview}</div>
            </div>
          </div>

          {alpsErr && <div className="p-2.5 rounded bg-[#fef2f2] border border-[#fecaca] text-[#b91c1c] text-[12.5px]">{alpsErr}</div>}

          <button type="submit" disabled={busy} className="px-4 py-2 rounded bg-[#0f766e] hover:bg-[#0d625b] text-white text-[13px] font-semibold cursor-pointer disabled:opacity-60">
            {busy ? 'Verificando fórmula y guardando...' : 'Registrar Medición DTI-ALPS y Ejecutar ETL'}
          </button>

          {alpsRes && (
            <div className="p-3 rounded bg-[#ecfdf5] border border-[#bbf7d0] text-[12.5px] space-y-1">
              <div className="flex items-center gap-1.5 font-semibold text-[#15803d]">
                <CheckCircle2 size={15} />
                DTI-ALPS guardado para {alpsRes.participante_codigo}: Índice = {alpsRes.alps.indice_alps} ({alpsRes.alps.clasificacion_alps})
              </div>
              <div className="text-[12px] text-[#334155]">
                Reglas disparadas: {alpsRes.reglas_disparadas.length} · Filas ETL actualizadas: {alpsRes.etl?.filas_cargadas ?? 0}
              </div>
            </div>
          )}
        </form>
      )}

      {tab === 'csv' && (
        <div className="bg-white border border-[#dce2ea] rounded-lg p-4 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="text-[14px] font-semibold text-[#14202b]">Carga por Lote desde Pipeline DTI (CSV)</h2>
              <p className="text-[12px] text-[#5a6877]">
                Valida rangos fisiológicos y coherencia matemática de la fórmula DTI-ALPS fila por fila.
              </p>
            </div>
            <button
              type="button"
              onClick={() => apiDownload('/api/capture/alps-template', {}, 'plantilla_dti_alps_glymphocare.csv')}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded border border-[#dce2ea] bg-[#f8fafc] hover:bg-white text-[12.5px] font-medium cursor-pointer"
            >
              <FileDown size={14} />
              Descargar Plantilla CSV DTI-ALPS
            </button>
          </div>

          <form onSubmit={handleUploadCsv} className="flex flex-wrap items-center gap-3">
            <input
              type="file"
              accept=".csv"
              onChange={(e) => setCsvFile(e.target.files?.[0] || null)}
              className="text-[12.5px] border border-[#dce2ea] rounded p-1.5 bg-[#f8fafc]"
            />
            <button
              type="submit"
              disabled={!csvFile || busy}
              className="px-4 py-2 rounded bg-[#0f766e] hover:bg-[#0d625b] text-white text-[13px] font-semibold cursor-pointer disabled:opacity-50"
            >
              {busy ? 'Validando lote...' : 'Procesar Lote DTI-ALPS'}
            </button>
          </form>

          {csvErr && <div className="p-2.5 rounded bg-[#fef2f2] border border-[#fecaca] text-[#b91c1c] text-[12.5px]">{csvErr}</div>}

          {csvRes && (
            <div className="p-3 rounded border border-[#dce2ea] bg-[#f8fafc] text-[12.5px] space-y-2">
              <div className="font-mono-num">
                Total filas: <strong>{csvRes.registros_totales}</strong> · Válidas:{' '}
                <strong className="text-[#0f766e]">{csvRes.registros_validos}</strong> · Rechazadas:{' '}
                <strong className="text-[#b91c1c]">{csvRes.registros_rechazados}</strong>
              </div>
              {csvRes.errores?.length > 0 && (
                <ul className="list-disc pl-5 text-[12px] text-[#b91c1c] space-y-0.5">
                  {csvRes.errores.map((er: string, i: number) => (
                    <li key={i}>{er}</li>
                  ))}
                </ul>
              )}
            </div>
          )}
        </div>
      )}
    </div>
  );
};

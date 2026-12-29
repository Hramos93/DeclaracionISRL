import { useEffect, useId, useState, type FormEvent } from 'react';
import {
  fetchResumenAnual,
  fetchTasasBcvList,
  upsertManualTasaBcv
} from '../../services/apiClient';
import {
  RUBRO_LABELS,
  type ResumenAnualResponse,
  type TasaBcvRecord
} from '../../types/factura';

const MESES_CORTOS = [
  'Enero',
  'Febrero',
  'Marzo',
  'Abril',
  'Mayo',
  'Junio',
  'Julio',
  'Agosto',
  'Septiembre',
  'Octubre',
  'Noviembre',
  'Diciembre'
];

export function ConsolidadoAnualPanel({ anio }: { anio: number }) {
  const captionId = useId();
  const [data, setData] = useState<ResumenAnualResponse | null>(null);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    let active = true;
    setLoading(true);
    void (async () => {
      try {
        const res = await fetchResumenAnual(anio);
        if (active) setData(res);
      } finally {
        if (active) setLoading(false);
      }
    })();
    return () => {
      active = false;
    };
  }, [anio]);

  return (
    <div className="space-y-4">
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <article className="rounded-2xl border border-emerald-500/40 bg-slate-900 p-4 text-white">
          <p className="text-xs font-semibold uppercase text-emerald-300">
            IVA Deducible Anual ({anio})
          </p>
          <p className="mt-1.5 text-2xl font-extrabold font-mono text-emerald-400">
            Bs. {data?.iva_deducible_anual_bs ?? '0.00'}
          </p>
          <p className="mt-1 text-xs text-slate-300">
            Equiv. BCV: <strong>USD {data?.iva_deducible_anual_usd_bcv ?? '0.00'}</strong>
          </p>
        </article>

        <article className="rounded-2xl border border-slate-200 bg-white p-4">
          <p className="text-xs font-semibold uppercase text-slate-500">
            Gasto Confirmado Anual
          </p>
          <p className="mt-1.5 text-2xl font-extrabold font-mono text-slate-900">
            Bs. {data?.total_anual_bs ?? '0.00'}
          </p>
          <p className="mt-1 text-xs text-slate-600">
            Equiv. BCV: <strong>USD {data?.total_anual_usd_bcv ?? '0.00'}</strong>
          </p>
        </article>

        <article className="rounded-2xl border border-slate-200 bg-white p-4">
          <p className="text-xs font-semibold uppercase text-slate-500">Base Imponible Anual</p>
          <p className="mt-1.5 text-xl font-bold font-mono text-slate-900">
            Bs. {data?.base_imponible_anual_bs ?? '0.00'}
          </p>
          <p className="mt-1 text-xs text-slate-500">
            {data?.cantidad_confirmadas_anual ?? 0} comprobantes en {anio}
          </p>
        </article>

        <article className="rounded-2xl border border-slate-200 bg-white p-4">
          <p className="text-xs font-semibold uppercase text-slate-500">Exento Anual (0%)</p>
          <p className="mt-1.5 text-xl font-bold font-mono text-slate-900">
            Bs. {data?.monto_exento_anual_bs ?? '0.00'}
          </p>
          <p className="mt-1 text-xs text-slate-500">Respaldo acumulado ISLR / IVA</p>
        </article>
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        <div className="rounded-2xl border border-slate-200 bg-white p-4">
          <h3 id={captionId} className="text-sm font-bold text-slate-900 mb-2.5">
            Evolución Mensual ({anio}) {loading ? '• Cargando...' : ''}
          </h3>
          {!data || data.por_mes.length === 0 ? (
            <p className="py-6 text-center text-xs text-slate-500">
              Aún no hay meses con facturas confirmadas en {anio}.
            </p>
          ) : (
            <div tabIndex={0} role="region" aria-labelledby={captionId} className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-slate-200 bg-slate-50 text-slate-600">
                  <tr>
                    <th className="px-2.5 py-2">Mes</th>
                    <th className="px-2.5 py-2 text-center">Docs</th>
                    <th className="px-2.5 py-2 text-right">Total Bs.</th>
                    <th className="px-2.5 py-2 text-right">IVA Ded. Bs.</th>
                    <th className="px-2.5 py-2 text-right">IVA USD BCV</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 font-mono">
                  {data.por_mes.map((m) => (
                    <tr key={m.mes}>
                      <td className="px-2.5 py-2 font-sans font-semibold">
                        {MESES_CORTOS[m.mes - 1]}
                      </td>
                      <td className="px-2.5 py-2 text-center">{m.cantidad_confirmadas}</td>
                      <td className="px-2.5 py-2 text-right">{m.total_gastado_bs}</td>
                      <td className="px-2.5 py-2 text-right font-bold text-emerald-700">
                        {m.iva_deducible_bs}
                      </td>
                      <td className="px-2.5 py-2 text-right">USD {m.iva_deducible_usd_bcv}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>

        <div className="rounded-2xl border border-slate-200 bg-white p-4">
          <h3 className="text-sm font-bold text-slate-900 mb-2.5">
            Distribución Anual por Rubro ({anio})
          </h3>
          {!data || data.por_categoria.length === 0 ? (
            <p className="py-6 text-center text-xs text-slate-500">
              Sin rubros acumulados en {anio}.
            </p>
          ) : (
            <ul className="divide-y divide-slate-100 text-xs">
              {data.por_categoria.map((cat) => (
                <li
                  key={cat.categoria_slug}
                  className="flex items-center justify-between py-2.5 gap-2"
                >
                  <div>
                    <span className="font-bold text-slate-900">
                      {RUBRO_LABELS[cat.categoria_slug]}
                    </span>
                    <span className="ml-2 text-slate-500">
                      ({cat.cantidad_facturas} comprobantes)
                    </span>
                  </div>
                  <div className="text-right font-mono">
                    <span className="block font-bold text-emerald-700">
                      IVA: Bs. {cat.iva_deducible_bs}
                    </span>
                    <span className="text-slate-500">
                      Total: Bs. {cat.total_bs} (USD {cat.total_usd_bcv})
                    </span>
                  </div>
                </li>
              ))}
            </ul>
          )}
        </div>
      </div>
    </div>
  );
}

export function HistorialTasasBcvPanel({
  onRateSaved
}: {
  onRateSaved: () => Promise<void>;
}) {
  const fechaId = useId();
  const montoId = useId();
  const [tasas, setTasas] = useState<TasaBcvRecord[]>([]);
  const [fecha, setFecha] = useState('');
  const [usdBs, setUsdBs] = useState('');
  const [saving, setSaving] = useState(false);

  const loadTasas = async () => {
    const list = await fetchTasasBcvList();
    setTasas(list);
  };

  useEffect(() => {
    void loadTasas();
  }, []);

  const handleSaveManual = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    if (!fecha || !usdBs.trim()) return;
    setSaving(true);
    try {
      await upsertManualTasaBcv({
        fecha_valor: fecha,
        usd_bs: usdBs.replace(',', '.').trim()
      });
      setUsdBs('');
      await loadTasas();
      await onRateSaved();
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="grid gap-4 lg:grid-cols-12">
      <form
        onSubmit={handleSaveManual}
        className="space-y-3 rounded-2xl border border-slate-200 bg-white p-4 lg:col-span-5"
      >
        <h3 className="text-sm font-bold text-slate-900">
          Registrar / Corregir Tasa BCV Histórica
        </h3>
        <p className="text-xs text-slate-600">
          Útil para cargar tasas de meses pasados o ajustar una fecha valor específica en SQLite.
        </p>

        <div className="flex flex-col gap-1">
          <label htmlFor={fechaId} className="text-xs font-semibold text-slate-700">
            Fecha Valor BCV *
          </label>
          <input
            id={fechaId}
            name="fecha_valor"
            type="date"
            required
            value={fecha}
            onChange={(e) => setFecha(e.target.value)}
            className="rounded-xl border border-slate-300 px-3 py-2 text-sm text-slate-900"
          />
        </div>

        <div className="flex flex-col gap-1">
          <label htmlFor={montoId} className="text-xs font-semibold text-slate-700">
            Tasa Oficial (Bs./USD) *
          </label>
          <input
            id={montoId}
            name="usd_bs"
            type="text"
            inputMode="decimal"
            required
            placeholder="Ej: 949.2226"
            value={usdBs}
            onChange={(e) => setUsdBs(e.target.value)}
            className="rounded-xl border border-slate-300 px-3 py-2 font-mono text-sm text-slate-900"
          />
        </div>

        <button
          type="submit"
          disabled={saving}
          className="w-full rounded-xl bg-slate-900 px-4 py-2.5 text-xs font-bold text-white hover:bg-slate-800 disabled:opacity-60"
        >
          {saving ? 'Guardando...' : 'Guardar en Tabla tasas_bcv'}
        </button>
      </form>

      <div className="rounded-2xl border border-slate-200 bg-white p-4 lg:col-span-7">
        <h3 className="text-sm font-bold text-slate-900 mb-2.5">
          Últimas Tasas BCV Guardadas en SQLite ({tasas.length})
        </h3>
        {tasas.length === 0 ? (
          <p className="py-6 text-center text-xs text-slate-500">
            Aún no hay tasas cacheadas. Usa el botón Actualizar Tasa BCV o registra una a la
            izquierda.
          </p>
        ) : (
          <div className="max-h-80 overflow-y-auto">
            <table className="w-full text-left text-xs">
              <thead className="sticky top-0 border-b border-slate-200 bg-slate-50 text-slate-600">
                <tr>
                  <th className="px-3 py-2">Fecha Valor</th>
                  <th className="px-3 py-2 text-right">Tasa (Bs./USD)</th>
                  <th className="px-3 py-2">Fuente</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {tasas.map((t) => (
                  <tr key={t.fecha_valor}>
                    <td className="px-3 py-2 font-mono font-semibold">{t.fecha_valor}</td>
                    <td className="px-3 py-2 text-right font-mono font-bold text-emerald-700">
                      {Number(t.usd_bs).toFixed(4)}
                    </td>
                    <td className="px-3 py-2 text-slate-600">{t.fuente}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}

import { useId, useMemo, useRef, useState } from 'react';
import {
  ConsolidadoAnualPanel,
  HistorialTasasBcvPanel
} from '../components/dashboard/AnualYBCVPanel';
import { CierreForma30Panel } from '../components/dashboard/CierreForma30Panel';
import { getExportUrl } from '../services/apiClient';
import {
  RUBRO_LABELS,
  type DashboardMensualResponse,
  type EstadoFactura,
  type FacturaGuardada,
  type RubroGasto
} from '../types/factura';

interface DashboardMensualViewProps {
  anio: number;
  mes: number;
  quincena: number;
  isEmpresaJuridica?: boolean;
  categoriaFiltro: RubroGasto | null;
  estadoFiltro: EstadoFactura | null;
  dashboard: DashboardMensualResponse | null;
  facturas: FacturaGuardada[];
  isLoading: boolean;
  tasaHoyDisponible: boolean;
  tasaHoyTexto: string | null;
  isRefreshingTasaHoy: boolean;
  onRefreshTasaHoy: () => Promise<void>;
  onChangePeriodo: (anio: number, mes: number) => void;
  onChangeQuincena: (quincena: number) => void;
  onChangeCategoria: (cat: RubroGasto | null) => void;
  onChangeEstado: (est: EstadoFactura | null) => void;
  onEditFactura: (factura: FacturaGuardada) => void;
  onDeleteFactura: (facturaId: string) => Promise<void>;
}

const MESES = [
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

const FILTROS_RUBRO: Array<{ value: RubroGasto | null; label: string }> = [
  { value: null, label: 'Todos' },
  { value: 'salud_hcm', label: '🏥 Salud/HCM' },
  { value: 'educacion', label: '🎓 Educación' },
  { value: 'vivienda', label: '🏠 Vivienda' },
  { value: 'operativo_actividad', label: '💼 Operativo' },
  { value: 'alimentos', label: 'Alimentos' },
  { value: 'ropa', label: 'Ropa' },
  { value: 'calzado', label: 'Calzado' },
  { value: 'mixto', label: 'Mixto' },
  { value: 'otros', label: 'Otros' }
];

const FILTROS_ESTADO: Array<{ value: EstadoFactura | null; label: string }> = [
  { value: null, label: 'Todos los estados' },
  { value: 'revisar', label: '! Por Revisar' },
  { value: 'confirmada', label: '✓ Confirmadas' }
];

export function DashboardMensualView({
  anio,
  mes,
  quincena,
  isEmpresaJuridica = false,
  categoriaFiltro,
  estadoFiltro,
  dashboard,
  facturas,
  isLoading,
  tasaHoyDisponible,
  tasaHoyTexto,
  isRefreshingTasaHoy,
  onRefreshTasaHoy,
  onChangePeriodo,
  onChangeQuincena,
  onChangeCategoria,
  onChangeEstado,
  onEditFactura,
  onDeleteFactura
}: DashboardMensualViewProps) {
  const tableCaptionId = useId();
  const deleteDialogTitleId = useId();
  const searchInputId = useId();
  const dialogRef = useRef<HTMLDialogElement | null>(null);

  const [queryText, setQueryText] = useState('');
  const [targetDelete, setTargetDelete] = useState<FacturaGuardada | null>(null);
  const [subMode, setSubMode] = useState<'mensual' | 'forma30' | 'anual' | 'bcv'>('mensual');

  const visibleFacturas = useMemo(() => {
    const q = queryText.trim().toLowerCase();
    if (!q) return facturas;
    return facturas.filter(
      (f) =>
        f.razon_social_emisor.toLowerCase().includes(q) ||
        f.rif_emisor.toLowerCase().includes(q) ||
        f.numero_factura.toLowerCase().includes(q)
    );
  }, [facturas, queryText]);

  const openDeleteConfirm = (factura: FacturaGuardada) => {
    setTargetDelete(factura);
    dialogRef.current?.showModal();
  };

  const handleDialogClose = () => {
    const dialog = dialogRef.current;
    if (!dialog) return;
    const choice = dialog.returnValue;
    dialog.returnValue = '';
    if (choice === 'delete' && targetDelete) {
      const idToDelete = targetDelete.id;
      setTargetDelete(null);
      void onDeleteFactura(idToDelete);
    } else {
      setTargetDelete(null);
    }
  };

  return (
    <section aria-label="Resumen mensual de IVA y Libro de Compras" className="space-y-5">
      <div
        role="tablist"
        aria-label="Vistas de reportes y tasas"
        className={`grid gap-2 rounded-2xl border border-slate-200 bg-white p-1.5 shadow-xs ${
          isEmpresaJuridica ? 'grid-cols-2 sm:grid-cols-4' : 'grid-cols-3'
        }`}
      >
        <button
          type="button"
          role="tab"
          aria-selected={subMode === 'mensual'}
          onClick={() => setSubMode('mensual')}
          className={`rounded-xl px-3 py-2 text-xs font-bold transition ${
            subMode === 'mensual'
              ? 'bg-slate-900 text-white'
              : 'text-slate-600 hover:bg-slate-100'
          }`}
        >
          📅 Libro Compras
        </button>
        {isEmpresaJuridica && (
          <button
            type="button"
            role="tab"
            aria-selected={subMode === 'forma30'}
            onClick={() => setSubMode('forma30')}
            className={`rounded-xl px-3 py-2 text-xs font-bold transition ${
              subMode === 'forma30'
                ? 'bg-slate-900 text-white'
                : 'text-slate-600 hover:bg-slate-100'
            }`}
          >
            🏢 Cierre / Forma 30
          </button>
        )}
        <button
          type="button"
          role="tab"
          aria-selected={subMode === 'anual'}
          onClick={() => setSubMode('anual')}
          className={`rounded-xl px-3 py-2 text-xs font-bold transition ${
            subMode === 'anual'
              ? 'bg-slate-900 text-white'
              : 'text-slate-600 hover:bg-slate-100'
          }`}
        >
          📈 Anual {anio}
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={subMode === 'bcv'}
          onClick={() => setSubMode('bcv')}
          className={`rounded-xl px-3 py-2 text-xs font-bold transition ${
            subMode === 'bcv'
              ? 'bg-slate-900 text-white'
              : 'text-slate-600 hover:bg-slate-100'
          }`}
        >
          💱 Tasas BCV
        </button>
      </div>

      {subMode === 'forma30' && isEmpresaJuridica && (
        <CierreForma30Panel
          anio={anio}
          mes={mes}
          quincena={quincena}
          onChangeQuincena={onChangeQuincena}
        />
      )}

      {subMode === 'anual' && <ConsolidadoAnualPanel anio={anio} />}

      {subMode === 'bcv' && (
        <HistorialTasasBcvPanel onRateSaved={() => Promise.resolve(onChangePeriodo(anio, mes))} />
      )}

      {subMode === 'mensual' && (
        <>
      <search className="rounded-2xl border border-slate-200 bg-white p-4 shadow-xs space-y-3.5">
        <div className="flex flex-wrap items-end justify-between gap-3">
          <div className="flex flex-wrap items-end gap-3">
            <div className="flex flex-col gap-1">
              <label htmlFor="select-mes" className="text-xs font-semibold text-slate-600">
                Mes Fiscal
              </label>
              <select
                id="select-mes"
                name="mes"
                value={mes}
                onChange={(e) => onChangePeriodo(anio, Number(e.target.value))}
                className="rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm font-semibold text-slate-900"
              >
                {MESES.map((nombre, idx) => (
                  <option key={nombre} value={idx + 1}>
                    {nombre}
                  </option>
                ))}
              </select>
            </div>

            <div className="flex flex-col gap-1">
              <label htmlFor="select-anio" className="text-xs font-semibold text-slate-600">
                Año
              </label>
              <select
                id="select-anio"
                name="anio"
                value={anio}
                onChange={(e) => onChangePeriodo(Number(e.target.value), mes)}
                className="rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm font-semibold text-slate-900"
              >
                {[2025, 2026, 2027].map((y) => (
                  <option key={y} value={y}>
                    {y}
                  </option>
                ))}
              </select>
            </div>

            {isEmpresaJuridica && (
              <div className="flex flex-col gap-1">
                <label htmlFor="select-quincena" className="text-xs font-semibold text-slate-600">
                  Corte Quincenal / Mensual
                </label>
                <select
                  id="select-quincena"
                  value={quincena}
                  onChange={(e) => onChangeQuincena(Number(e.target.value))}
                  className="rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm font-semibold text-slate-900"
                >
                  <option value={0}>Mes Completo</option>
                  <option value={1}>1ra Quincena (Días 1-15)</option>
                  <option value={2}>2da Quincena (Días 16-Fin)</option>
                </select>
              </div>
            )}

            <div className="flex flex-col gap-1">
              <label htmlFor={searchInputId} className="text-xs font-semibold text-slate-600">
                Buscar Comercio / RIF / Factura
              </label>
              <input
                id={searchInputId}
                name="q"
                type="search"
                value={queryText}
                onChange={(e) => setQueryText(e.target.value)}
                placeholder="Ej: Hiper Newtons o 00100977"
                autoCorrect="off"
                spellCheck={false}
                className="rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900"
              />
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            {!tasaHoyDisponible ? (
              <button
                type="button"
                disabled={isRefreshingTasaHoy}
                onClick={() => void onRefreshTasaHoy()}
                className="inline-flex min-h-11 items-center gap-1.5 rounded-xl bg-emerald-600 px-3.5 py-2 text-xs font-bold text-white shadow-xs hover:bg-emerald-700 disabled:opacity-60"
              >
                {isRefreshingTasaHoy ? 'Consultando BCV...' : '🔄 Actualizar Tasa BCV'}
              </button>
            ) : (
              tasaHoyTexto && (
                <span className="inline-flex min-h-11 items-center rounded-xl border border-emerald-200 bg-emerald-50/70 px-3 py-2 text-xs font-semibold text-emerald-900">
                  ✓ {tasaHoyTexto}
                </span>
              )
            )}
            <a
              href={getExportUrl({ anio, mes, quincena, formato: 'csv' })}
              download
              className="inline-flex min-h-11 items-center rounded-xl border border-slate-300 bg-slate-50 px-3.5 py-2 text-xs font-bold text-slate-800 hover:bg-slate-100"
            >
              ⬇ CSV
            </a>
            <a
              href={getExportUrl({ anio, mes, quincena, formato: 'xlsx' })}
              download
              className="inline-flex min-h-11 items-center rounded-xl border border-emerald-300 bg-emerald-50 px-3.5 py-2 text-xs font-bold text-emerald-900 hover:bg-emerald-100"
            >
              📗 Excel Libro Compras
            </a>
            <a
              href={getExportUrl({ anio, mes, quincena, formato: 'zip' })}
              download
              className="inline-flex min-h-11 items-center rounded-xl bg-slate-900 px-3.5 py-2 text-xs font-bold text-white hover:bg-slate-800"
            >
              📦 ZIP + Soportes
            </a>
          </div>
        </div>

        <div className="grid gap-3 sm:grid-cols-2">
          <fieldset>
            <legend className="text-xs font-semibold text-slate-600 mb-1.5">
              Filtrar por Rubro Aprovechable
            </legend>
            <div className="flex flex-wrap gap-2">
              {FILTROS_RUBRO.map((item) => {
                const active = categoriaFiltro === item.value;
                return (
                  <button
                    key={item.label}
                    type="button"
                    aria-pressed={active}
                    onClick={() => onChangeCategoria(item.value)}
                    className={`rounded-full px-3.5 py-1.5 text-xs font-semibold transition ${
                      active
                        ? 'bg-emerald-600 text-white shadow-xs'
                        : 'border border-slate-300 bg-white text-slate-700 hover:bg-slate-100'
                    }`}
                  >
                    {item.label}
                  </button>
                );
              })}
            </div>
          </fieldset>

          <fieldset>
            <legend className="text-xs font-semibold text-slate-600 mb-1.5">
              Filtrar por Estado de Revisión
            </legend>
            <div className="flex flex-wrap gap-2">
              {FILTROS_ESTADO.map((item) => {
                const active = estadoFiltro === item.value;
                return (
                  <button
                    key={item.label}
                    type="button"
                    aria-pressed={active}
                    onClick={() => onChangeEstado(item.value)}
                    className={`rounded-full px-3.5 py-1.5 text-xs font-semibold transition ${
                      active
                        ? 'bg-slate-900 text-white shadow-xs'
                        : 'border border-slate-300 bg-white text-slate-700 hover:bg-slate-100'
                    }`}
                  >
                    {item.label}
                  </button>
                );
              })}
            </div>
          </fieldset>
        </div>
      </search>

      {/* Tarjetas KPI Bimonetarias (Bs. y USD BCV) */}
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <article className="rounded-2xl border border-emerald-500/40 bg-slate-900 p-4 text-white shadow-xs">
          <p className="text-xs font-semibold uppercase tracking-wide text-emerald-300">
            IVA Deducible Acumulado
          </p>
          <p className="mt-1.5 text-2xl font-extrabold font-mono text-emerald-400">
            Bs. {dashboard?.iva_deducible_acumulado_bs ?? '0.00'}
          </p>
          <p className="mt-1 text-xs text-slate-300">
            Equiv. BCV: <strong>USD {dashboard?.iva_deducible_acumulado_usd_bcv ?? '0.00'}</strong>
            {dashboard?.iva_rubros_prioritarios_bs && (
              <span className="block text-[11px] text-emerald-200 mt-0.5">
                Rubros prioritarios: Bs. {dashboard.iva_rubros_prioritarios_bs}
              </span>
            )}
          </p>
        </article>

        <article className="rounded-2xl border border-slate-200 bg-white p-4 shadow-xs">
          <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">
            Total Gastado Confirmado
          </p>
          <p className="mt-1.5 text-2xl font-extrabold font-mono text-slate-900">
            Bs. {dashboard?.total_gastado_bs ?? '0.00'}
          </p>
          <p className="mt-1 text-xs text-slate-600">
            Equiv. BCV: <strong>USD {dashboard?.total_gastado_usd_bcv ?? '0.00'}</strong>
          </p>
        </article>

        <article className="rounded-2xl border border-slate-200 bg-white p-4 shadow-xs">
          <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">
            Base Imponible Gravada
          </p>
          <p className="mt-1.5 text-xl font-bold font-mono text-slate-900">
            Bs. {dashboard?.base_imponible_total_bs ?? '0.00'}
          </p>
          <p className="mt-1 text-xs text-slate-500">
            {dashboard?.cantidad_confirmadas ?? 0} confirmadas •{' '}
            {dashboard?.cantidad_por_revisar ?? 0} por revisar
          </p>
        </article>

        <article className="rounded-2xl border border-slate-200 bg-white p-4 shadow-xs">
          <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">
            Monto Exento (0%)
          </p>
          <p className="mt-1.5 text-xl font-bold font-mono text-slate-900">
            Bs. {dashboard?.monto_exento_bs ?? '0.00'}
          </p>
          <p className="mt-1 text-xs text-slate-500">
            IGTF 3% info: Bs. {dashboard?.igtf_informativo_bs ?? '0.00'}
          </p>
        </article>
      </div>

      {/* Tabla Responsiva de Comprobantes del Mes */}
      <div className="rounded-2xl border border-slate-200 bg-white p-4 shadow-xs">
        <div className="mb-3 flex items-center justify-between">
          <h2 id={tableCaptionId} className="text-base font-bold text-slate-900">
            Comprobantes del Período ({MESES[mes - 1]} {anio})
          </h2>
          {isLoading && <span className="text-xs text-slate-500">Actualizando...</span>}
        </div>

        {visibleFacturas.length === 0 ? (
          <p className="py-8 text-center text-sm text-slate-500">
            No hay facturas que coincidan con este filtro para {MESES[mes - 1]} {anio}.
          </p>
        ) : (
          <div
            tabIndex={0}
            role="region"
            aria-labelledby={tableCaptionId}
            className="facturas-table-region"
          >
            <table className="facturas-table w-full text-left text-sm">
              <thead className="border-b border-slate-200 bg-slate-50 text-xs uppercase text-slate-600">
                <tr>
                  <th className="px-3 py-2.5">Fecha / Comercio</th>
                  <th className="px-3 py-2.5">RIF / Factura</th>
                  <th className="px-3 py-2.5">Rubro</th>
                  <th className="px-3 py-2.5 text-right">Total Bs.</th>
                  <th className="px-3 py-2.5 text-right">IVA Ded. Bs.</th>
                  <th className="px-3 py-2.5 text-right">USD BCV</th>
                  <th className="px-3 py-2.5 text-center">Estado</th>
                  <th className="px-3 py-2.5 text-right">Acciones</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {visibleFacturas.map((f) => (
                  <tr key={f.id} className="hover:bg-slate-50/80">
                    <td data-label="Fecha / Comercio" className="px-3 py-2.5">
                      <div>
                        <span className="block font-semibold text-slate-900">
                          {f.razon_social_emisor}
                        </span>
                        <span className="text-xs text-slate-500">{f.fecha_emision}</span>
                      </div>
                    </td>
                    <td data-label="RIF / Factura" className="px-3 py-2.5 font-mono text-xs">
                      <div>
                        <span className="block font-semibold">{f.rif_emisor}</span>
                        <span className="text-slate-500">
                          {f.tipo_documento === 'nota_credito'
                            ? `NC #${f.numero_factura} (Afec: #${f.numero_factura_afectada ?? '?'})`
                            : `#${f.numero_factura}`}
                        </span>
                      </div>
                    </td>
                    <td data-label="Rubro" className="px-3 py-2.5">
                      <span className="rounded-full bg-slate-100 px-2.5 py-1 text-xs font-semibold text-slate-700">
                        {RUBRO_LABELS[f.categoria_slug]}
                      </span>
                    </td>
                    <td data-label="Total Bs." className="px-3 py-2.5 text-right font-mono">
                      {f.tipo_documento === 'nota_credito' ? `-${f.total_bs}` : f.total_bs}
                    </td>
                    <td
                      data-label="IVA Deducible"
                      className={`px-3 py-2.5 text-right font-mono font-semibold ${
                        f.tipo_documento === 'nota_credito' ? 'text-rose-700' : 'text-emerald-700'
                      }`}
                    >
                      {f.tipo_documento === 'nota_credito'
                        ? `-${f.iva_deducible_bs}`
                        : f.iva_deducible_bs}
                    </td>
                    <td data-label="USD BCV" className="px-3 py-2.5 text-right font-mono text-xs">
                      <div>
                        <span className="block font-semibold">USD {f.total_usd_bcv}</span>
                        <span className="text-slate-500">
                          Tasa: {Number(f.tasa_bcv_aplicada).toFixed(2)} Bs./USD
                        </span>
                      </div>
                    </td>
                    <td data-label="Estado" className="px-3 py-2.5 text-center">
                      <span
                        className={`inline-flex rounded-full px-2.5 py-1 text-xs font-bold ${
                          f.estado === 'confirmada'
                            ? 'bg-emerald-100 text-emerald-800'
                            : 'bg-amber-100 text-amber-900'
                        }`}
                      >
                        {f.estado === 'confirmada' ? '✓ Confirmada' : '! Revisar'}
                      </span>
                    </td>
                    <td className="px-3 py-2.5 text-right">
                      <div className="inline-flex items-center gap-1.5">
                        <button
                          type="button"
                          onClick={() => onEditFactura(f)}
                          className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs font-semibold text-slate-800 hover:bg-slate-100"
                        >
                          Editar
                        </button>
                        <button
                          type="button"
                          onClick={() => openDeleteConfirm(f)}
                          aria-label={`Eliminar factura ${f.numero_factura} de ${f.razon_social_emisor}`}
                          className="rounded-lg border border-red-200 bg-red-50 px-2.5 py-1.5 text-xs font-semibold text-red-800 hover:bg-red-100"
                        >
                          Eliminar
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
        </>
      )}

      {/* Modal Nativo <dialog> Accesible (sin role="dialog" ni aria-modal redundantes) */}
      <dialog
        ref={dialogRef}
        aria-labelledby={deleteDialogTitleId}
        onClose={handleDialogClose}
        className="m-auto max-w-md rounded-2xl border border-slate-200 bg-white p-5 text-slate-900 shadow-xl"
      >
        <h1 id={deleteDialogTitleId} className="text-base font-bold text-slate-900">
          ¿Eliminar comprobante fiscal?
        </h1>
        {targetDelete && (
          <p className="mt-2 text-sm text-slate-600">
            Se eliminará la factura <strong>#{targetDelete.numero_factura}</strong> de{' '}
            <strong>{targetDelete.razon_social_emisor}</strong> (Bs. {targetDelete.total_bs}) y su
            respaldo asociado. Esta acción no se puede deshacer.
          </p>
        )}
        <form method="dialog" className="mt-4 flex justify-end gap-2.5">
          <button
            value="cancel"
            autoFocus
            className="rounded-xl border border-slate-300 bg-white px-4 py-2 text-xs font-bold text-slate-800 hover:bg-slate-100"
          >
            Cancelar
          </button>
          <button
            value="delete"
            className="rounded-xl bg-red-600 px-4 py-2 text-xs font-bold text-white hover:bg-red-700"
          >
            Sí, eliminar factura
          </button>
        </form>
      </dialog>
    </section>
  );
}

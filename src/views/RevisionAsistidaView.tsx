import { useId, useMemo, useState, type FormEvent } from 'react';
import { CuadreBadge } from '../components/ui/CuadreBadge';
import {
  RUBRO_LABELS,
  evaluarCuadreFiscal,
  evaluarTitularidadCliente,
  formatCentavos,
  normalizeRifClient,
  parseToCentavos,
  type EstadoFactura,
  type FacturaExtraida,
  type FacturaItem,
  type RubroGasto,
  type TipoAlicuotaItem,
  type TipoDocumentoFiscal,
  type ProyectoFiscal,
  type UsuarioPerfil
} from '../types/factura';

interface RevisionAsistidaViewProps {
  draft: FacturaExtraida | null;
  editingId: string | null;
  previewImageUrl: string | null;
  mimeType: string;
  tasaBcv: string;
  tasaBcvDisponible: boolean;
  tasaBcvMensaje: string | null;
  isRefreshingTasa: boolean;
  motorOcrUsado: string | null;
  posibleDuplicada: boolean;
  isSaving: boolean;
  saveError: string | null;
  activeUser: UsuarioPerfil | null;
  activeProject?: ProyectoFiscal | null;
  onOpenProfileModal: () => void;
  onDiscardDraft: () => Promise<void>;
  onChangeDraft: (updated: FacturaExtraida) => void;
  onChangeTasaBcv: (tasa: string) => void;
  onRefreshTasaBcv: (fechaIso: string) => Promise<void>;
  onSubmitFactura: (targetEstado: EstadoFactura) => Promise<void>;
  onBackToCapture: () => void;
}

export function RevisionAsistidaView({
  draft,
  editingId,
  previewImageUrl,
  mimeType,
  tasaBcv,
  tasaBcvDisponible,
  tasaBcvMensaje,
  isRefreshingTasa,
  motorOcrUsado,
  posibleDuplicada,
  isSaving,
  saveError,
  activeUser,
  activeProject = null,
  onOpenProfileModal,
  onDiscardDraft,
  onChangeDraft,
  onChangeTasaBcv,
  onRefreshTasaBcv,
  onSubmitFactura,
  onBackToCapture
}: RevisionAsistidaViewProps) {
  const formHeadingId = useId();
  const titularidadHintId = useId();
  const [zoomed, setZoomed] = useState(false);
  const [rotationDeg, setRotationDeg] = useState(0);

  const evaluacion = useMemo(
    () => (draft ? evaluarCuadreFiscal(draft) : null),
    [draft]
  );

  const titularidad = useMemo(
    () => (draft ? evaluarTitularidadCliente(draft, activeUser) : null),
    [draft, activeUser]
  );

  const equivalentesUsd = useMemo(() => {
    if (!draft) return { totalUsd: '0.00', ivaUsd: '0.00' };
    const rate = Number.parseFloat(tasaBcv.replace(',', '.'));
    if (!Number.isFinite(rate) || rate <= 0) return { totalUsd: '0.00', ivaUsd: '0.00' };
    const totalBs = parseToCentavos(draft.total_bs) / 100;
    const ivaBs =
      (parseToCentavos(draft.iva_16) + parseToCentavos(draft.iva_8)) / 100;
    return {
      totalUsd: (totalBs / rate).toFixed(2),
      ivaUsd: (ivaBs / rate).toFixed(2)
    };
  }, [draft, tasaBcv]);

  const prorrateoItems = useMemo(() => {
    if (!draft || draft.items.length === 0) return null;
    const prioritarios = new Set<RubroGasto>(['alimentos', 'ropa', 'calzado']);
    let subPrioritarioCents = 0;
    let subOtrosCents = 0;
    let ivaPrioritarioCents = 0;
    let ivaOtrosCents = 0;

    for (const it of draft.items) {
      const sub = parseToCentavos(it.subtotal_bs);
      const rate =
        it.tipo_alicuota === 'G16' ? 0.16 : it.tipo_alicuota === 'R8' ? 0.08 : 0;
      const ivaEst = Math.round(sub * rate);
      const isPrio = prioritarios.has(it.rubro_sugerido ?? draft.categoria_slug);
      if (isPrio) {
        subPrioritarioCents += sub;
        ivaPrioritarioCents += ivaEst;
      } else {
        subOtrosCents += sub;
        ivaOtrosCents += ivaEst;
      }
    }

    return {
      subPrioritarioBs: formatCentavos(subPrioritarioCents),
      subOtrosBs: formatCentavos(subOtrosCents),
      ivaPrioritarioBs: formatCentavos(ivaPrioritarioCents),
      ivaOtrosBs: formatCentavos(ivaOtrosCents)
    };
  }, [draft]);

  if (!draft || !evaluacion || !titularidad) {
    return (
      <section className="rounded-2xl border border-slate-200 bg-white p-6 text-center shadow-xs">
        <h2 className="text-lg font-bold text-slate-900">Sin comprobante en revisión</h2>
        <p className="mt-1 text-sm text-slate-600">
          Fotografía o sube una factura primero para revisar sus datos fiscales y aprobar su cuadre.
        </p>
        <button
          type="button"
          onClick={onBackToCapture}
          className="mt-4 rounded-xl bg-emerald-600 px-5 py-3 text-sm font-bold text-white hover:bg-emerald-700"
        >
          Ir a Capturar Factura
        </button>
      </section>
    );
  }

  const updateField = <K extends keyof FacturaExtraida>(key: K, value: FacturaExtraida[K]) => {
    onChangeDraft({ ...draft, [key]: value });
  };

  const updateItemRow = (idx: number, patch: Partial<FacturaItem>) => {
    const next = draft.items.map((it, i) => (i === idx ? { ...it, ...patch } : it));
    onChangeDraft({ ...draft, items: next });
  };

  const removeItemRow = (idx: number) => {
    onChangeDraft({ ...draft, items: draft.items.filter((_, i) => i !== idx) });
  };

  const addEmptyItemRow = () => {
    onChangeDraft({
      ...draft,
      items: [
        ...draft.items,
        {
          descripcion: 'NUEVO ITEM',
          cantidad: '1.000',
          precio_unitario_bs: '0.00',
          subtotal_bs: '0.00',
          tipo_alicuota: 'G16',
          rubro_sugerido: draft.categoria_slug === 'mixto' ? 'alimentos' : draft.categoria_slug
        }
      ]
    });
  };

  const handleRecalcularTotales = () => {
    const exento = parseToCentavos(draft.monto_exento);
    const base16 = parseToCentavos(draft.base_imponible_16);
    const iva16 = Math.round(base16 * 0.16);
    const base8 = parseToCentavos(draft.base_imponible_8);
    const iva8 = Math.round(base8 * 0.08);
    const total = exento + base16 + iva16 + base8 + iva8;

    onChangeDraft({
      ...draft,
      iva_16: formatCentavos(iva16),
      iva_8: formatCentavos(iva8),
      total_bs: formatCentavos(total)
    });
  };

  const handleFormSubmit = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    if (!titularidad.esValida) return;
    const targetEstado: EstadoFactura = evaluacion.esCuadreValido ? 'confirmada' : 'revisar';
    await onSubmitFactura(targetEstado);
  };

  return (
    <section aria-labelledby={formHeadingId} className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h2 id={formHeadingId} className="text-lg font-bold text-slate-900">
            {editingId ? 'Editar Factura Guardada' : 'Revisión Asistida del Comprobante'}
          </h2>
          <p className="text-xs text-slate-600">
            Verifica los montos extraídos frente a la imagen antes de pasar a{' '}
            <strong>Confirmada</strong>.
            {motorOcrUsado && (
              <span className="ml-2 inline-flex items-center rounded-md bg-slate-200 px-2 py-0.5 font-mono text-[11px] font-semibold text-slate-800">
                Motor: {motorOcrUsado}
              </span>
            )}
          </p>
        </div>
        <button
          type="button"
          onClick={handleRecalcularTotales}
          className="rounded-xl border border-slate-300 bg-white px-3.5 py-2 text-xs font-semibold text-slate-800 hover:bg-slate-100"
        >
          ⚡ Autocalcular IVA y Total
        </button>
      </div>

      <CuadreBadge evaluacion={evaluacion} />

      {titularidad.esValida && activeUser ? (
        <div
          role="status"
          className="flex flex-wrap items-center justify-between gap-2 rounded-2xl border border-emerald-300 bg-emerald-50/90 px-4 py-3 text-xs text-emerald-950"
        >
          <div className="space-y-0.5">
            <div>
              <strong className="font-bold">🛡️ Titularidad Verificada del Contribuyente:</strong>{' '}
              Factura emitida a <strong>{draft.cliente_nombre}</strong> (
              <span className="font-mono">{draft.cliente_documento}</span>) — coincide con{' '}
              <strong>{activeUser.nombre_completo}</strong> (
              <span className="font-mono">{activeUser.rif_fiscal}</span>).
            </div>
            {activeProject && (
              <div className="font-mono text-[11px] text-emerald-800">
                📦 Cajita: <strong>{activeProject.nombre_proyecto}</strong> • 📁 Destino aislado:{' '}
                comprobantes/{activeProject.carpeta_comprobantes}/
              </div>
            )}
          </div>
          <span className="rounded-full bg-emerald-700 px-2.5 py-0.5 text-[11px] font-bold text-white">
            Titular Válido
          </span>
        </div>
      ) : (
        <div
          role="alert"
          className="rounded-2xl border-2 border-red-400 bg-red-50 p-4 text-xs text-red-950 shadow-xs"
        >
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div className="space-y-1">
              <p className="text-sm font-extrabold text-red-900">
                🛑 Factura No Aceptada por Titularidad Fiscal
              </p>
              <p className="font-medium text-red-900">{titularidad.motivo}</p>
              <p className="text-[11px] text-red-800">
                Si el ticket físico sí tiene tu Nombre y Cédula impresos pero el OCR confundió una
                letra o número, corrígelo abajo mirando la foto. Si la factura fue emitida sin tus
                datos o a otra persona, descártala.
              </p>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <button
                type="button"
                onClick={onOpenProfileModal}
                className="rounded-xl border border-red-300 bg-white px-3 py-2 text-xs font-bold text-red-900 hover:bg-red-100"
              >
                📦 {activeProject ? 'Cambiar de Proyecto' : 'Seleccionar Proyecto'}
              </button>
              <button
                type="button"
                disabled={isSaving}
                onClick={() => void onDiscardDraft()}
                className="rounded-xl bg-red-700 px-3.5 py-2 text-xs font-bold text-white hover:bg-red-800"
              >
                🗑️ Descartar Factura Rechazada
              </button>
            </div>
          </div>
        </div>
      )}

      {posibleDuplicada && !editingId && (
        <div
          role="alert"
          className="rounded-xl border border-red-300 bg-red-50 p-3.5 text-xs text-red-900"
        >
          <strong>Alerta de Factura Duplicada:</strong> Ya existe un comprobante registrado con este
          mismo RIF y Número de Factura.
        </div>
      )}

      {saveError && (
        <div
          role="alert"
          className="rounded-xl border border-red-300 bg-red-50 p-3.5 text-sm text-red-900"
        >
          {saveError}
        </div>
      )}

      <div className="grid gap-5 lg:grid-cols-12">
        {/* Panel Izquierdo: Visor del Comprobante */}
        <aside className="lg:col-span-5">
          <div className="sticky top-20 rounded-2xl border border-slate-200 bg-slate-900 p-3 text-white shadow-xs">
            <div className="mb-2 flex flex-wrap items-center justify-between gap-1.5">
              <span className="inline-flex flex-wrap items-center gap-1.5 text-xs font-semibold text-slate-300">
                <span>Soporte ({mimeType || 'comprobante'})</span>
                {previewImageUrl && mimeType !== 'application/pdf' && (
                  <span className="rounded-md bg-emerald-500/20 px-1.5 py-0.5 text-[10px] font-bold text-emerald-300 border border-emerald-400/30">
                    ✨ Escaneo nítido
                  </span>
                )}
              </span>
              {previewImageUrl && mimeType !== 'application/pdf' && (
                <div className="flex items-center gap-1.5">
                  <button
                    type="button"
                    onClick={() => setRotationDeg((deg) => (deg + 90) % 360)}
                    className="rounded-lg bg-slate-800 px-2.5 py-1 text-xs font-semibold text-slate-200 hover:bg-slate-700"
                  >
                    ↻ Rotar 90°
                  </button>
                  <button
                    type="button"
                    onClick={() => setZoomed((z) => !z)}
                    className="rounded-lg bg-slate-800 px-2.5 py-1 text-xs font-semibold text-emerald-300 hover:bg-slate-700"
                  >
                    {zoomed ? 'Ajustar vista' : 'Ampliar lupa'}
                  </button>
                </div>
              )}
            </div>

            <div className="max-h-96 overflow-auto rounded-xl bg-slate-950 p-2 flex items-center justify-center">
              {previewImageUrl ? (
                mimeType === 'application/pdf' ? (
                  <iframe
                    src={previewImageUrl}
                    title="Vista previa PDF de la factura"
                    className="h-80 w-full rounded-lg bg-white"
                  />
                ) : (
                  <img
                    src={previewImageUrl}
                    alt="Imagen del comprobante fiscal subido"
                    style={{
                      transform: `rotate(${rotationDeg}deg) scale(${zoomed ? 1.5 : 1})`
                    }}
                    className={`rounded-lg transition-transform ${
                      zoomed ? 'origin-top-left cursor-zoom-out' : 'max-h-80 w-auto'
                    }`}
                  />
                )
              ) : (
                <div className="py-12 text-center text-xs text-slate-400">
                  Vista rápida de ejemplo fiscal ({draft.razon_social_emisor})
                </div>
              )}
            </div>

            <div className="mt-3 grid grid-cols-2 gap-2 rounded-xl bg-slate-800/90 p-2.5 text-xs">
              <div>
                <span className="block text-slate-400">Equivalente Total BCV</span>
                <strong className="text-sm text-white">USD {equivalentesUsd.totalUsd}</strong>
              </div>
              <div>
                <span className="block text-slate-400">IVA Deducible BCV</span>
                <strong className="text-sm text-emerald-400">USD {equivalentesUsd.ivaUsd}</strong>
              </div>
            </div>
          </div>
        </aside>

        {/* Panel Derecho: Formulario Fiscal Editable */}
        <form
          onSubmit={handleFormSubmit}
          aria-labelledby={formHeadingId}
          className="space-y-4 rounded-2xl border border-slate-200 bg-white p-4 sm:p-5 shadow-xs lg:col-span-7"
        >
          <fieldset
            className={`space-y-3 rounded-xl border p-3.5 ${
              titularidad.esValida
                ? 'border-emerald-200 bg-emerald-50/40'
                : 'border-red-300 bg-red-50/50'
            }`}
          >
            <legend className="px-1 text-sm font-bold text-slate-900">
              0. Datos del Comprador en la Factura (Titularidad IVA)
            </legend>
            <p id={titularidadHintId} className="text-[11px] text-slate-600">
              Deben coincidir con el usuario activo{' '}
              {activeUser ? (
                <strong>
                  ({activeUser.nombre_completo} • {activeUser.tipo_documento}-
                  {activeUser.cedula_base} / {activeUser.rif_fiscal})
                </strong>
              ) : (
                <strong>(ningún perfil seleccionado)</strong>
              )}{' '}
              para aceptar la factura.
            </p>

            <div className="grid gap-3 sm:grid-cols-2">
              <div className="flex flex-col gap-1">
                <label htmlFor="cliente_nombre" className="text-xs font-semibold text-slate-800">
                  Nombre / Razón Social del Comprador *
                </label>
                <input
                  id="cliente_nombre"
                  name="cliente_nombre"
                  type="text"
                  required
                  aria-invalid={!titularidad.esValida}
                  aria-describedby={titularidadHintId}
                  value={draft.cliente_nombre ?? ''}
                  onChange={(e) => updateField('cliente_nombre', e.target.value || null)}
                  placeholder="Tal como aparece en Cliente: / Razón Social:"
                  className="rounded-xl border border-slate-300 bg-white px-3 py-2.5 text-slate-900"
                />
              </div>

              <div className="flex flex-col gap-1">
                <label htmlFor="cliente_documento" className="text-xs font-semibold text-slate-800">
                  Cédula o RIF del Comprador *
                </label>
                <input
                  id="cliente_documento"
                  name="cliente_documento"
                  type="text"
                  required
                  aria-invalid={!titularidad.esValida}
                  aria-describedby={titularidadHintId}
                  value={draft.cliente_documento ?? ''}
                  onChange={(e) => updateField('cliente_documento', e.target.value || null)}
                  autoCorrect="off"
                  autoCapitalize="characters"
                  spellCheck={false}
                  placeholder="Ej: V14580230 o V-14580230-4"
                  className="rounded-xl border border-slate-300 bg-white px-3 py-2.5 font-mono text-slate-900"
                />
              </div>
            </div>
          </fieldset>

          <fieldset className="space-y-3">
            <legend className="text-sm font-bold text-slate-900 border-b border-slate-100 pb-1.5 w-full">
              1. Identificación Fiscal SENIAT
            </legend>

            <div className="grid gap-3 sm:grid-cols-2">
              <div className="flex flex-col gap-1">
                <label htmlFor="rif_emisor" className="text-xs font-semibold text-slate-700">
                  RIF del Emisor * <span className="font-normal text-slate-500">(J-12345678-9)</span>
                </label>
                <input
                  id="rif_emisor"
                  name="rif_emisor"
                  type="text"
                  required
                  value={draft.rif_emisor}
                  onChange={(e) => updateField('rif_emisor', e.target.value)}
                  onBlur={(e) => updateField('rif_emisor', normalizeRifClient(e.target.value))}
                  autoCorrect="off"
                  autoCapitalize="characters"
                  spellCheck={false}
                  enterKeyHint="next"
                  className="rounded-xl border border-slate-300 px-3 py-2.5 font-mono text-slate-900"
                />
                {evaluacion.advertenciaModulo11 && (
                  <span className="text-[11px] font-medium text-amber-700">
                    {evaluacion.advertenciaModulo11}
                  </span>
                )}
              </div>

              <div className="flex flex-col gap-1">
                <label htmlFor="fecha_emision" className="text-xs font-semibold text-slate-700">
                  Fecha de Emisión *
                </label>
                <input
                  id="fecha_emision"
                  name="fecha_emision"
                  type="date"
                  required
                  value={draft.fecha_emision}
                  onChange={(e) => updateField('fecha_emision', e.target.value)}
                  className="rounded-xl border border-slate-300 px-3 py-2.5 text-slate-900"
                />
              </div>
            </div>

            <div className="flex flex-col gap-1">
              <label htmlFor="razon_social" className="text-xs font-semibold text-slate-700">
                Razón Social / Comercio *
              </label>
              <input
                id="razon_social"
                name="razon_social_emisor"
                type="text"
                required
                value={draft.razon_social_emisor}
                onChange={(e) => updateField('razon_social_emisor', e.target.value)}
                enterKeyHint="next"
                className="rounded-xl border border-slate-300 px-3 py-2.5 text-slate-900"
              />
            </div>

            <div className="grid gap-3 sm:grid-cols-3">
              <div className="flex flex-col gap-1">
                <label htmlFor="numero_factura" className="text-xs font-semibold text-slate-700">
                  Nro. de Factura *
                </label>
                <input
                  id="numero_factura"
                  name="numero_factura"
                  type="text"
                  required
                  value={draft.numero_factura}
                  onChange={(e) => updateField('numero_factura', e.target.value)}
                  autoCorrect="off"
                  spellCheck={false}
                  className="rounded-xl border border-slate-300 px-3 py-2.5 font-mono text-slate-900"
                />
              </div>

              <div className="flex flex-col gap-1">
                <label htmlFor="serial_mh" className="text-xs font-semibold text-slate-700">
                  Serial Máquina Fiscal
                </label>
                <input
                  id="serial_mh"
                  name="serial_maquina_fiscal"
                  type="text"
                  value={draft.serial_maquina_fiscal ?? ''}
                  onChange={(e) => updateField('serial_maquina_fiscal', e.target.value || null)}
                  autoCorrect="off"
                  autoCapitalize="characters"
                  spellCheck={false}
                  placeholder="Ej: Z1B9045120"
                  className="rounded-xl border border-slate-300 px-3 py-2.5 font-mono text-slate-900"
                />
              </div>

              <div className="flex flex-col gap-1">
                <label htmlFor="numero_control" className="text-xs font-semibold text-slate-700">
                  Nro. de Control
                </label>
                <input
                  id="numero_control"
                  name="numero_control"
                  type="text"
                  value={draft.numero_control ?? ''}
                  onChange={(e) => updateField('numero_control', e.target.value || null)}
                  autoCorrect="off"
                  spellCheck={false}
                  placeholder="Ej: 00-00891234"
                  className="rounded-xl border border-slate-300 px-3 py-2.5 font-mono text-slate-900"
                />
              </div>
            </div>

            <div className="grid gap-3 sm:grid-cols-3">
              <div className="flex flex-col gap-1">
                <label htmlFor="categoria_slug" className="text-xs font-semibold text-slate-700">
                  Categoría del Gasto *
                </label>
                <select
                  id="categoria_slug"
                  name="categoria_slug"
                  value={draft.categoria_slug}
                  onChange={(e) => updateField('categoria_slug', e.target.value as RubroGasto)}
                  className="rounded-xl border border-slate-300 bg-white px-3 py-2.5 text-slate-900"
                >
                  {(Object.keys(RUBRO_LABELS) as RubroGasto[]).map((slug) => (
                    <option key={slug} value={slug}>
                      {RUBRO_LABELS[slug]}
                    </option>
                  ))}
                </select>
              </div>

              <div className="flex flex-col gap-1">
                <label htmlFor="tipo_documento" className="text-xs font-semibold text-slate-700">
                  Tipo de Soporte
                </label>
                <select
                  id="tipo_documento"
                  name="tipo_documento"
                  value={draft.tipo_documento}
                  onChange={(e) =>
                    updateField('tipo_documento', e.target.value as TipoDocumentoFiscal)
                  }
                  className="rounded-xl border border-slate-300 bg-white px-3 py-2.5 text-slate-900"
                >
                  <option value="ticket_maquina_fiscal">Ticket Máquina Fiscal</option>
                  <option value="factura_digital">Factura Digital / PDF</option>
                  <option value="forma_libre">Forma Libre</option>
                  <option value="nota_credito">Nota de Crédito (Devolución)</option>
                </select>
              </div>

              <div className="flex flex-col gap-1">
                <div className="flex items-center justify-between gap-2">
                  <label htmlFor="tasa_bcv" className="text-xs font-semibold text-slate-700">
                    Tasa BCV (Bs./USD) *
                  </label>
                  {!tasaBcvDisponible && (
                    <button
                      type="button"
                      disabled={isRefreshingTasa}
                      onClick={() => onRefreshTasaBcv(draft.fecha_emision)}
                      className="inline-flex min-h-7 items-center gap-1 rounded-lg bg-emerald-600 px-2.5 py-1 text-[11px] font-bold text-white hover:bg-emerald-700 disabled:opacity-60"
                    >
                      {isRefreshingTasa ? 'Consultando...' : '🔄 Actualizar Tasa'}
                    </button>
                  )}
                </div>
                <input
                  id="tasa_bcv"
                  name="tasa_bcv"
                  type="text"
                  inputMode="decimal"
                  required
                  value={tasaBcv}
                  onChange={(e) => onChangeTasaBcv(e.target.value)}
                  className="rounded-xl border border-slate-300 px-3 py-2.5 font-mono text-slate-900"
                />
                {tasaBcvMensaje && (
                  <span
                    className={`text-[11px] ${
                      tasaBcvDisponible ? 'text-emerald-700' : 'text-amber-700'
                    }`}
                  >
                    {tasaBcvMensaje}
                  </span>
                )}
              </div>
            </div>
            {draft.tipo_documento === 'nota_credito' && (
              <div className="flex flex-col gap-1 rounded-xl border border-amber-300 bg-amber-50/60 p-3">
                <label
                  htmlFor="numero_factura_afectada"
                  className="text-xs font-bold text-amber-950"
                >
                  Nro. de Factura Afectada por la Nota de Crédito * (SNAT/2011/00071)
                </label>
                <input
                  id="numero_factura_afectada"
                  name="numero_factura_afectada"
                  type="text"
                  required
                  value={draft.numero_factura_afectada ?? ''}
                  onChange={(e) =>
                    updateField('numero_factura_afectada', e.target.value || null)
                  }
                  autoCorrect="off"
                  spellCheck={false}
                  placeholder="Ej: 00100977"
                  className="rounded-xl border border-amber-400 bg-white px-3 py-2 font-mono text-slate-900"
                />
              </div>
            )}

            <div className="pt-1">
              <label
                htmlFor="chk_no_fiscal"
                className="inline-flex cursor-pointer items-center gap-2.5 rounded-xl border border-slate-200 bg-slate-50 px-3 py-2 text-xs font-semibold text-slate-700"
              >
                <input
                  id="chk_no_fiscal"
                  name="es_documento_no_fiscal"
                  type="checkbox"
                  checked={Boolean(draft.es_documento_no_fiscal)}
                  onChange={(e) => updateField('es_documento_no_fiscal', e.target.checked)}
                  className="h-4 w-4 accent-amber-600"
                />
                <span>
                  Es Nota de Entrega / Pre-cuenta / Documento NO FISCAL (bloquea confirmación IVA)
                </span>
              </label>
            </div>
          </fieldset>

          <fieldset className="space-y-3 pt-2">
            <legend className="text-sm font-bold text-slate-900 border-b border-slate-100 pb-1.5 w-full">
              2. Desglose Tributario en Bolívares (Bs.)
            </legend>

            <div className="grid gap-3 sm:grid-cols-3">
              <div className="flex flex-col gap-1">
                <label htmlFor="monto_exento" className="text-xs font-semibold text-slate-700">
                  Monto Exento (E 0%)
                </label>
                <input
                  id="monto_exento"
                  name="monto_exento"
                  type="text"
                  inputMode="decimal"
                  value={draft.monto_exento}
                  onChange={(e) => updateField('monto_exento', e.target.value)}
                  className="rounded-xl border border-slate-300 px-3 py-2.5 font-mono text-slate-900"
                />
              </div>

              <div className="flex flex-col gap-1">
                <label htmlFor="base_16" className="text-xs font-semibold text-slate-700">
                  Base Imponible 16%
                </label>
                <input
                  id="base_16"
                  name="base_imponible_16"
                  type="text"
                  inputMode="decimal"
                  value={draft.base_imponible_16}
                  onChange={(e) => updateField('base_imponible_16', e.target.value)}
                  className="rounded-xl border border-slate-300 px-3 py-2.5 font-mono text-slate-900"
                />
              </div>

              <div className="flex flex-col gap-1">
                <label htmlFor="iva_16" className="text-xs font-semibold text-emerald-800">
                  IVA 16% (Deducible)
                </label>
                <input
                  id="iva_16"
                  name="iva_16"
                  type="text"
                  inputMode="decimal"
                  value={draft.iva_16}
                  onChange={(e) => updateField('iva_16', e.target.value)}
                  className="rounded-xl border border-emerald-400 bg-emerald-50/50 px-3 py-2.5 font-mono font-semibold text-slate-900"
                />
              </div>
            </div>

            <div className="grid gap-3 sm:grid-cols-3">
              <div className="flex flex-col gap-1">
                <label htmlFor="base_8" className="text-xs font-semibold text-slate-700">
                  Base Reducida 8%
                </label>
                <input
                  id="base_8"
                  name="base_imponible_8"
                  type="text"
                  inputMode="decimal"
                  value={draft.base_imponible_8}
                  onChange={(e) => updateField('base_imponible_8', e.target.value)}
                  className="rounded-xl border border-slate-300 px-3 py-2.5 font-mono text-slate-900"
                />
              </div>

              <div className="flex flex-col gap-1">
                <label htmlFor="iva_8" className="text-xs font-semibold text-slate-700">
                  IVA 8% (Deducible)
                </label>
                <input
                  id="iva_8"
                  name="iva_8"
                  type="text"
                  inputMode="decimal"
                  value={draft.iva_8}
                  onChange={(e) => updateField('iva_8', e.target.value)}
                  className="rounded-xl border border-slate-300 px-3 py-2.5 font-mono text-slate-900"
                />
              </div>

              <div className="flex flex-col gap-1">
                <label htmlFor="igtf_3" className="text-xs font-semibold text-slate-700">
                  IGTF 3% (No deducible)
                </label>
                <input
                  id="igtf_3"
                  name="igtf_3_bs"
                  type="text"
                  inputMode="decimal"
                  value={draft.igtf_3_bs}
                  onChange={(e) => updateField('igtf_3_bs', e.target.value)}
                  className="rounded-xl border border-slate-300 px-3 py-2.5 font-mono text-slate-900"
                />
              </div>
            </div>

            <div className="flex flex-col gap-1 pt-1">
              <label htmlFor="total_bs" className="text-sm font-bold text-slate-900">
                Total Factura (Bs. sin IGTF) *
              </label>
              <input
                id="total_bs"
                name="total_bs"
                type="text"
                inputMode="decimal"
                required
                aria-invalid={!evaluacion.esCuadreValido}
                value={draft.total_bs}
                onChange={(e) => updateField('total_bs', e.target.value)}
                className="rounded-xl border-2 border-slate-900 bg-slate-50 px-3.5 py-2.5 font-mono text-lg font-bold text-slate-900"
              />
            </div>
          </fieldset>

          <details
            open={draft.categoria_slug === 'mixto' && draft.items.length > 0}
            className="rounded-xl border border-slate-200 bg-slate-50 p-3"
          >
            <summary className="cursor-pointer text-xs font-bold text-slate-800">
              📦 Líneas de Productos y Prorrateo Mixto ({draft.items.length} ítems)
            </summary>

            {prorrateoItems && (
              <div className="mt-2.5 grid grid-cols-2 gap-2 rounded-xl border border-emerald-200 bg-emerald-50/70 p-2.5 text-[11px]">
                <div>
                  <span className="block font-semibold text-emerald-950">
                    Rubros Prioritarios (Alim/Ropa/Calz)
                  </span>
                  <span className="font-mono text-emerald-800">
                    Base: Bs. {prorrateoItems.subPrioritarioBs} •{' '}
                    <strong>IVA: Bs. {prorrateoItems.ivaPrioritarioBs}</strong>
                  </span>
                </div>
                <div>
                  <span className="block font-semibold text-slate-700">Otros Rubros en Ticket</span>
                  <span className="font-mono text-slate-600">
                    Base: Bs. {prorrateoItems.subOtrosBs} • IVA: Bs. {prorrateoItems.ivaOtrosBs}
                  </span>
                </div>
              </div>
            )}

            <ul className="mt-2.5 divide-y divide-slate-200 text-xs">
              {draft.items.map((item, idx) => (
                <li
                  key={`item-${idx}`}
                  className="flex flex-wrap items-center justify-between gap-2 py-2"
                >
                  <input
                    type="text"
                    aria-label={`Descripción ítem ${idx + 1}`}
                    value={item.descripcion}
                    onChange={(e) => updateItemRow(idx, { descripcion: e.target.value })}
                    className="min-w-40 flex-1 rounded-lg border border-slate-300 bg-white px-2.5 py-1 text-xs text-slate-900"
                  />
                  <div className="flex flex-wrap items-center gap-1.5">
                    <select
                      aria-label={`Rubro ítem ${idx + 1}`}
                      value={item.rubro_sugerido ?? 'alimentos'}
                      onChange={(e) =>
                        updateItemRow(idx, { rubro_sugerido: e.target.value as RubroGasto })
                      }
                      className="rounded-lg border border-slate-300 bg-white px-2 py-1 text-xs text-slate-800"
                    >
                      {(Object.keys(RUBRO_LABELS) as RubroGasto[]).map((slug) => (
                        <option key={slug} value={slug}>
                          {RUBRO_LABELS[slug]}
                        </option>
                      ))}
                    </select>

                    <select
                      aria-label={`Alícuota ítem ${idx + 1}`}
                      value={item.tipo_alicuota}
                      onChange={(e) =>
                        updateItemRow(idx, {
                          tipo_alicuota: e.target.value as TipoAlicuotaItem
                        })
                      }
                      className="rounded-lg border border-slate-300 bg-white px-2 py-1 text-xs font-semibold text-slate-800"
                    >
                      <option value="E">Exento 0%</option>
                      <option value="G16">IVA 16%</option>
                      <option value="R8">IVA 8%</option>
                    </select>

                    <input
                      type="text"
                      inputMode="decimal"
                      aria-label={`Subtotal Bs ítem ${idx + 1}`}
                      value={item.subtotal_bs}
                      onChange={(e) =>
                        updateItemRow(idx, {
                          subtotal_bs: e.target.value,
                          precio_unitario_bs: e.target.value
                        })
                      }
                      className="w-24 rounded-lg border border-slate-300 bg-white px-2 py-1 text-right font-mono text-xs text-slate-900"
                    />

                    <button
                      type="button"
                      onClick={() => removeItemRow(idx)}
                      aria-label={`Quitar ítem ${idx + 1}`}
                      className="rounded-lg px-2 py-1 text-xs font-bold text-red-700 hover:bg-red-50"
                    >
                      ✕
                    </button>
                  </div>
                </li>
              ))}
            </ul>

            <button
              type="button"
              onClick={addEmptyItemRow}
              className="mt-2 rounded-xl border border-slate-300 bg-white px-3 py-1.5 text-xs font-semibold text-slate-800 hover:bg-slate-100"
            >
              + Agregar línea de producto
            </button>
          </details>

          <div className="flex flex-col gap-2.5 pt-3 sm:flex-row">
            <button
              type="submit"
              disabled={isSaving || !titularidad.esValida}
              className={`flex-1 rounded-xl px-5 py-3.5 text-sm font-bold text-white shadow-xs transition disabled:cursor-not-allowed disabled:opacity-55 ${
                !titularidad.esValida
                  ? 'bg-slate-400'
                  : evaluacion.esCuadreValido
                    ? 'bg-emerald-600 hover:bg-emerald-700'
                    : 'bg-amber-600 hover:bg-amber-700'
              }`}
            >
              {isSaving
                ? 'Guardando...'
                : !titularidad.esValida
                  ? '🛑 No Aceptada: Titularidad no coincide'
                  : evaluacion.esCuadreValido
                    ? '✓ Confirmar Factura Verificada'
                    : 'Guardar en Estado "Revisar"'}
            </button>

            {!titularidad.esValida && (
              <button
                type="button"
                disabled={isSaving}
                onClick={() => void onDiscardDraft()}
                className="rounded-xl bg-red-700 px-4 py-3 text-xs font-bold text-white hover:bg-red-800"
              >
                🗑️ Descartar Factura
              </button>
            )}

            {titularidad.esValida && evaluacion.esCuadreValido && (
              <button
                type="button"
                disabled={isSaving}
                onClick={() => onSubmitFactura('revisar')}
                className="rounded-xl border border-slate-300 bg-white px-4 py-3 text-xs font-semibold text-slate-700 hover:bg-slate-100"
              >
                Guardar como Pendiente
              </button>
            )}
          </div>
        </form>
      </div>
    </section>
  );
}

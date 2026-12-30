import { useEffect, useId, useMemo, useRef, useState, type FormEvent } from 'react';
import {
  computePersonalRifClient,
  type ColorCajita,
  type ProyectoFiscal
} from '../types/factura';

interface HomeProyectosViewProps {
  proyectos: ProyectoFiscal[];
  activeProject: ProyectoFiscal | null;
  isBusy: boolean;
  errorMessage: string | null;
  onCreateProject: (params: {
    nombre_proyecto: string;
    nombre_contribuyente: string;
    tipo_documento: string;
    cedula_contribuyente: string;
    nombre_responsable: string;
    color_cajita: ColorCajita;
    pin?: string;
  }) => Promise<void>;
  onOpenProject: (
    project: ProyectoFiscal,
    destination: 'captura' | 'dashboard',
    pin?: string
  ) => Promise<void>;
  onDeleteEmptyProject: (projectId: string) => Promise<void>;
}

const COLOR_STYLES: Record<
  ColorCajita,
  {
    label: string;
    topBar: string;
    badgeBg: string;
    borderActive: string;
    swatch: string;
  }
> = {
  emerald: {
    label: 'Esmeralda',
    topBar: 'bg-emerald-500',
    badgeBg: 'bg-emerald-100 text-emerald-900',
    borderActive: 'border-emerald-500 ring-2 ring-emerald-500/20',
    swatch: 'bg-emerald-500'
  },
  sky: {
    label: 'Azul',
    topBar: 'bg-sky-500',
    badgeBg: 'bg-sky-100 text-sky-900',
    borderActive: 'border-sky-500 ring-2 ring-sky-500/20',
    swatch: 'bg-sky-500'
  },
  amber: {
    label: 'Ámbar',
    topBar: 'bg-amber-500',
    badgeBg: 'bg-amber-100 text-amber-950',
    borderActive: 'border-amber-500 ring-2 ring-amber-500/20',
    swatch: 'bg-amber-500'
  },
  violet: {
    label: 'Violeta',
    topBar: 'bg-violet-500',
    badgeBg: 'bg-violet-100 text-violet-900',
    borderActive: 'border-violet-500 ring-2 ring-violet-500/20',
    swatch: 'bg-violet-500'
  },
  rose: {
    label: 'Coral',
    topBar: 'bg-rose-500',
    badgeBg: 'bg-rose-100 text-rose-900',
    borderActive: 'border-rose-500 ring-2 ring-rose-500/20',
    swatch: 'bg-rose-500'
  },
  slate: {
    label: 'Pizarra',
    topBar: 'bg-slate-700',
    badgeBg: 'bg-slate-200 text-slate-900',
    borderActive: 'border-slate-700 ring-2 ring-slate-700/20',
    swatch: 'bg-slate-700'
  }
};

function previewFolderSlug(nombreProyecto: string): string {
  const clean = nombreProyecto
    .normalize('NFKD')
    .replace(/[\u0300-\u036f]/g, '')
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, '-')
    .replace(/^-+|-+$/g, '')
    .slice(0, 36);
  return clean || 'mi-proyecto';
}

export function HomeProyectosView({
  proyectos,
  activeProject,
  isBusy,
  errorMessage,
  onCreateProject,
  onOpenProject,
  onDeleteEmptyProject
}: HomeProyectosViewProps) {
  const headingId = useId();
  const dialogTitleId = useId();
  const proyInputId = useId();
  const contribInputId = useId();
  const tipoInputId = useId();
  const cedulaInputId = useId();
  const cedulaHintId = useId();
  const respInputId = useId();
  const pinInputId = useId();

  const dialogRef = useRef<HTMLDialogElement | null>(null);
  const [modalOpen, setModalOpen] = useState(false);

  // Campos del formulario de nueva cajita
  const [nombreProyecto, setNombreProyecto] = useState('');
  const [nombreContribuyente, setNombreContribuyente] = useState('');
  const [tipoDocumento, setTipoDocumento] = useState('V');
  const [cedulaContribuyente, setCedulaContribuyente] = useState('');
  const [nombreResponsable, setNombreResponsable] = useState('');
  const [colorCajita, setColorCajita] = useState<ColorCajita>('emerald');
  const [pin, setPin] = useState('');

  // Desbloqueo PIN al abrir una cajita protegida
  const [unlockTarget, setUnlockTarget] = useState<{
    project: ProyectoFiscal;
    destination: 'captura' | 'dashboard';
  } | null>(null);
  const [unlockPin, setUnlockPin] = useState('');

  useEffect(() => {
    const dialog = dialogRef.current;
    if (!dialog) return;
    if (modalOpen && !dialog.open) {
      dialog.showModal();
    } else if (!modalOpen && dialog.open) {
      dialog.close();
    }
  }, [modalOpen]);

  const rifPreview = useMemo(
    () => computePersonalRifClient(tipoDocumento, cedulaContribuyente),
    [tipoDocumento, cedulaContribuyente]
  );

  const folderSlugPreview = useMemo(
    () => previewFolderSlug(nombreProyecto),
    [nombreProyecto]
  );

  const resetForm = () => {
    setNombreProyecto('');
    setNombreContribuyente('');
    setTipoDocumento('V');
    setCedulaContribuyente('');
    setNombreResponsable('');
    setColorCajita('emerald');
    setPin('');
  };

  const handleCreateSubmit = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    if (
      !nombreProyecto.trim() ||
      !nombreContribuyente.trim() ||
      !cedulaContribuyente.trim() ||
      !nombreResponsable.trim()
    ) {
      return;
    }
    await onCreateProject({
      nombre_proyecto: nombreProyecto.trim(),
      nombre_contribuyente: nombreContribuyente.trim(),
      tipo_documento: tipoDocumento,
      cedula_contribuyente: cedulaContribuyente.trim(),
      nombre_responsable: nombreResponsable.trim(),
      color_cajita: colorCajita,
      pin: pin.trim() || undefined
    });
    resetForm();
    setModalOpen(false);
  };

  const handleCardAction = async (
    proj: ProyectoFiscal,
    destination: 'captura' | 'dashboard'
  ) => {
    if (proj.tiene_pin && proj.id !== activeProject?.id) {
      setUnlockTarget({ project: proj, destination });
      setUnlockPin('');
      return;
    }
    await onOpenProject(proj, destination);
  };

  const handleUnlockSubmit = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    if (!unlockTarget || !unlockPin.trim()) return;
    await onOpenProject(unlockTarget.project, unlockTarget.destination, unlockPin.trim());
    setUnlockTarget(null);
    setUnlockPin('');
  };

  const renderCreationFormFields = (isModalContext: boolean) => (
    <form onSubmit={handleCreateSubmit} className="space-y-4">
      <div className="grid gap-3 sm:grid-cols-2">
        <div className="flex flex-col gap-1 sm:col-span-2">
          <label htmlFor={proyInputId} className="text-xs font-bold text-slate-800">
            1. Nombre del Proyecto (Cajita) *
          </label>
          <input
            id={proyInputId}
            name="nombre_proyecto"
            type="text"
            required
            autoFocus
            value={nombreProyecto}
            onChange={(e) => setNombreProyecto(e.target.value)}
            placeholder="Ej: Declaración IVA 2026 Hogar / Gastos Consultorio"
            className="rounded-xl border border-slate-300 bg-white px-3.5 py-2.5 text-slate-900"
          />
          <span className="font-mono text-[11px] text-emerald-800">
            📁 Carpeta física exclusiva: comprobantes/{folderSlugPreview}_########/
          </span>
        </div>

        <div className="flex flex-col gap-1 sm:col-span-2">
          <label htmlFor={contribInputId} className="text-xs font-bold text-slate-800">
            2. Nombre o Razón Social del Contribuyente *
          </label>
          <input
            id={contribInputId}
            name="nombre_contribuyente"
            type="text"
            autoComplete="name"
            required
            value={nombreContribuyente}
            onChange={(e) => setNombreContribuyente(e.target.value)}
            placeholder="Nombre que debe aparecer impreso en las facturas de esta cajita"
            className="rounded-xl border border-slate-300 bg-white px-3.5 py-2.5 text-slate-900"
          />
        </div>

        <div className="flex flex-col gap-1">
          <label htmlFor={tipoInputId} className="text-xs font-bold text-slate-800">
            Tipo de Documento *
          </label>
          <select
            id={tipoInputId}
            name="tipo_documento"
            value={tipoDocumento}
            onChange={(e) => setTipoDocumento(e.target.value)}
            className="rounded-xl border border-slate-300 bg-white px-3 py-2.5 font-mono text-slate-900"
          >
            <option value="V">V - Venezolano</option>
            <option value="E">E - Extranjero</option>
            <option value="J">J - Jurídico (Empresa)</option>
            <option value="P">P - Pasaporte</option>
            <option value="G">G - Gobierno</option>
          </select>
        </div>

        <div className="flex flex-col gap-1">
          <label htmlFor={cedulaInputId} className="text-xs font-bold text-slate-800">
            Cédula / Base RIF del Contribuyente *
          </label>
          <span id={cedulaHintId} className="text-[11px] text-slate-500">
            Solo números (5 a 8 dígitos).
          </span>
          <input
            id={cedulaInputId}
            name="cedula_contribuyente"
            type="text"
            inputMode="numeric"
            required
            aria-describedby={cedulaHintId}
            value={cedulaContribuyente}
            onChange={(e) => setCedulaContribuyente(e.target.value)}
            placeholder="Ej: 14580230"
            className="rounded-xl border border-slate-300 bg-white px-3.5 py-2.5 font-mono text-slate-900"
          />
        </div>
      </div>

      {rifPreview && (
        <div className="rounded-xl border border-emerald-200 bg-emerald-50/80 px-3.5 py-2.5 text-xs text-emerald-950">
          🛡️ <strong>Validación de Titularidad SENIAT activa:</strong> esta cajita solo aceptará
          facturas emitidas a <strong>{nombreContribuyente || 'este contribuyente'}</strong> con
          Cédula <strong className="font-mono">{tipoDocumento}-{rifPreview.cedulaBase}</strong> o
          RIF <strong className="font-mono">{rifPreview.rifFiscal}</strong>.
        </div>
      )}

      <div className="grid gap-3 sm:grid-cols-2">
        <div className="flex flex-col gap-1">
          <div className="flex items-center justify-between gap-2">
            <label htmlFor={respInputId} className="text-xs font-bold text-slate-800">
              3. Responsable del Proyecto *
            </label>
            {nombreContribuyente.trim().length >= 3 &&
              nombreResponsable !== nombreContribuyente.trim() && (
                <button
                  type="button"
                  onClick={() => setNombreResponsable(nombreContribuyente.trim())}
                  className="min-h-6 rounded-md px-1.5 py-0.5 text-[11px] font-bold text-emerald-700 hover:bg-emerald-50"
                >
                  Usar contribuyente
                </button>
              )}
          </div>
          <input
            id={respInputId}
            name="nombre_responsable"
            type="text"
            required
            value={nombreResponsable}
            onChange={(e) => setNombreResponsable(e.target.value)}
            placeholder="Persona o contador que gestiona los soportes"
            className="rounded-xl border border-slate-300 bg-white px-3.5 py-2.5 text-slate-900"
          />
        </div>

        <div className="flex flex-col gap-1">
          <label htmlFor={pinInputId} className="text-xs font-bold text-slate-800">
            PIN Opcional <span className="font-normal text-slate-500">(mín. 4 dígitos)</span>
          </label>
          <input
            id={pinInputId}
            name="pin"
            type="password"
            inputMode="numeric"
            autoComplete="new-password"
            minLength={4}
            value={pin}
            onChange={(e) => setPin(e.target.value)}
            placeholder="Vacío = acceso directo"
            className="rounded-xl border border-slate-300 bg-white px-3.5 py-2.5 font-mono text-slate-900"
          />
        </div>
      </div>

      <fieldset className="space-y-1.5">
        <legend className="text-xs font-bold text-slate-800">
          Color identificador de la cajita
        </legend>
        <div className="flex flex-wrap gap-2">
          {(Object.keys(COLOR_STYLES) as ColorCajita[]).map((c) => {
            const selected = colorCajita === c;
            return (
              <button
                key={c}
                type="button"
                aria-pressed={selected}
                onClick={() => setColorCajita(c)}
                className={`inline-flex min-h-9 items-center gap-2 rounded-xl border px-3 py-1.5 text-xs font-semibold transition ${
                  selected
                    ? 'border-slate-900 bg-slate-900 text-white'
                    : 'border-slate-200 bg-white text-slate-700 hover:bg-slate-50'
                }`}
              >
                <span
                  aria-hidden="true"
                  className={`h-3 w-3 rounded-full ${COLOR_STYLES[c].swatch}`}
                />
                <span>{COLOR_STYLES[c].label}</span>
              </button>
            );
          })}
        </div>
      </fieldset>

      <div className="flex flex-wrap justify-end gap-2 pt-2">
        {isModalContext && (
          <button
            type="button"
            onClick={() => setModalOpen(false)}
            className="rounded-xl border border-slate-300 bg-white px-4 py-2.5 text-xs font-bold text-slate-700 hover:bg-slate-100"
          >
            Cancelar
          </button>
        )}
        <button
          type="submit"
          disabled={
            isBusy ||
            !rifPreview ||
            nombreProyecto.trim().length < 2 ||
            nombreContribuyente.trim().length < 3 ||
            nombreResponsable.trim().length < 2
          }
          className="rounded-xl bg-emerald-600 px-5 py-3 text-sm font-bold text-white shadow-xs hover:bg-emerald-700 disabled:opacity-60"
        >
          {isBusy ? 'Creando cajita y carpeta...' : '📦 Crear Cajita de Proyecto'}
        </button>
      </div>
    </form>
  );

  return (
    <section aria-labelledby={headingId} className="space-y-5">
      <div className="flex flex-wrap items-start justify-between gap-3 rounded-2xl border border-slate-200 bg-white p-5 shadow-xs">
        <div className="max-w-2xl">
          <h2 id={headingId} className="text-xl font-extrabold tracking-tight text-slate-900">
            Mis Proyectos Fiscales
          </h2>
          <p className="mt-1 text-sm text-slate-600">
            Organiza tus facturas por cajitas independientes. Cada proyecto valida el{' '}
            <strong>Nombre y Cédula/RIF de su Contribuyente</strong>, registra a su{' '}
            <strong>Responsable</strong> y resguarda sus fotos en una{' '}
            <strong>carpeta exclusiva</strong> para que nunca se mezclen los comprobantes.
          </p>
        </div>

        {proyectos.length > 0 && (
          <button
            type="button"
            onClick={() => setModalOpen(true)}
            className="inline-flex items-center gap-2 rounded-xl bg-emerald-600 px-4 py-2.5 text-xs font-bold text-white shadow-xs hover:bg-emerald-700"
          >
            <span aria-hidden="true" className="text-base leading-none">
              +
            </span>
            <span>Nuevo Proyecto (Cajita)</span>
          </button>
        )}
      </div>

      {errorMessage && (
        <div
          role="alert"
          className="rounded-xl border border-red-300 bg-red-50 p-3.5 text-xs font-semibold text-red-900"
        >
          {errorMessage}
        </div>
      )}

      {proyectos.length === 0 ? (
        <div className="rounded-2xl border-2 border-emerald-500/40 bg-white p-5 sm:p-6 shadow-sm">
          <div className="mb-4 border-b border-slate-100 pb-3">
            <span className="inline-block rounded-full bg-emerald-100 px-3 py-1 text-[11px] font-bold text-emerald-900">
              Paso Inicial Requerido
            </span>
            <h3 className="mt-2 text-base font-bold text-slate-900">
              Crea tu primera Cajita de Proyecto Fiscal
            </h3>
            <p className="mt-0.5 text-xs text-slate-600">
              Ingresa el nombre del proyecto, los datos del contribuyente titular de las facturas y
              el responsable encargado.
            </p>
          </div>
          {renderCreationFormFields(false)}
        </div>
      ) : (
        <div
          className="grid gap-4"
          style={{ gridTemplateColumns: 'repeat(auto-fill, minmax(285px, 1fr))' }}
        >
          {proyectos.map((proj) => {
            const palette = COLOR_STYLES[proj.color_cajita] ?? COLOR_STYLES.emerald;
            const isActive = proj.id === activeProject?.id;
            const isUnlocking = unlockTarget?.project.id === proj.id;

            return (
              <article
                key={proj.id}
                className={`flex flex-col justify-between overflow-clip rounded-2xl border bg-white shadow-xs transition ${
                  isActive ? palette.borderActive : 'border-slate-200 hover:border-slate-300'
                }`}
              >
                <div>
                  <div className={`h-2 w-full ${palette.topBar}`} />
                  <div className="p-4 space-y-3">
                    <div className="flex items-start justify-between gap-2">
                      <div className="min-w-0">
                        <div className="flex items-center gap-2">
                          <span aria-hidden="true" className="text-lg">
                            📦
                          </span>
                          <h3 className="truncate text-base font-extrabold text-slate-900">
                            {proj.nombre_proyecto}
                          </h3>
                        </div>
                        {proj.tiene_pin && (
                          <span className="mt-0.5 inline-block text-[11px] font-semibold text-slate-500">
                            🔒 Cajita protegida con PIN
                          </span>
                        )}
                      </div>

                      <div className="flex items-center gap-1.5 shrink-0">
                        {isActive && (
                          <span
                            className={`rounded-full px-2.5 py-0.5 text-[11px] font-bold ${palette.badgeBg}`}
                          >
                            ✓ Activa
                          </span>
                        )}
                        {proj.cantidad_facturas === 0 && (
                          <button
                            type="button"
                            disabled={isBusy}
                            onClick={() => void onDeleteEmptyProject(proj.id)}
                            aria-label={`Eliminar cajita vacía ${proj.nombre_proyecto}`}
                            className="min-h-8 rounded-lg px-2 py-1 text-xs text-slate-400 hover:bg-red-50 hover:text-red-700"
                          >
                            🗑️
                          </button>
                        )}
                      </div>
                    </div>

                    <dl className="space-y-1.5 rounded-xl bg-slate-50 p-3 text-xs">
                      <div className="flex flex-col">
                        <dt className="text-[11px] font-semibold text-slate-500">
                          👤 Contribuyente Titular
                        </dt>
                        <dd className="font-bold text-slate-900">
                          {proj.nombre_contribuyente}
                          <span className="mt-0.5 block font-mono text-[11px] font-normal text-slate-600">
                            C.I. {proj.tipo_documento}-{proj.cedula_base} • RIF {proj.rif_fiscal}
                          </span>
                        </dd>
                      </div>

                      <div className="flex items-center justify-between gap-2 border-t border-slate-200/80 pt-1.5">
                        <dt className="text-[11px] font-semibold text-slate-500">
                          🗂️ Responsable
                        </dt>
                        <dd className="truncate font-semibold text-slate-800">
                          {proj.nombre_responsable}
                        </dd>
                      </div>

                      <div className="min-w-0 border-t border-slate-200/80 pt-1.5">
                        <dt className="text-[11px] font-semibold text-slate-500">
                          📁 Carpeta aislada de comprobantes
                        </dt>
                        <dd className="truncate font-mono text-[11px] text-emerald-800">
                          comprobantes/{proj.carpeta_comprobantes}/
                        </dd>
                      </div>
                    </dl>

                    <div className="grid grid-cols-2 gap-2 rounded-xl border border-slate-100 bg-white px-3 py-2 text-xs">
                      <div>
                        <span className="block text-[11px] text-slate-500">Comprobantes</span>
                        <strong className="text-sm text-slate-900">
                          {proj.cantidad_confirmadas} conf.
                        </strong>
                        {proj.cantidad_por_revisar > 0 && (
                          <span className="ml-1.5 rounded-full bg-amber-100 px-1.5 py-0.5 text-[10px] font-bold text-amber-900">
                            +{proj.cantidad_por_revisar} rev.
                          </span>
                        )}
                      </div>
                      <div className="text-right">
                        <span className="block text-[11px] text-slate-500">IVA Deducible</span>
                        <strong className="font-mono text-sm text-emerald-700">
                          Bs. {proj.iva_deducible_bs}
                        </strong>
                      </div>
                    </div>

                    {isUnlocking && (
                      <form
                        onSubmit={handleUnlockSubmit}
                        className="flex items-end gap-2 rounded-xl border border-amber-300 bg-amber-50 p-2.5"
                      >
                        <div className="flex-1 min-w-0">
                          <label
                            htmlFor={`pin-${proj.id}`}
                            className="block text-[11px] font-bold text-amber-950"
                          >
                            PIN de la cajita:
                          </label>
                          <input
                            id={`pin-${proj.id}`}
                            type="password"
                            inputMode="numeric"
                            required
                            autoFocus
                            value={unlockPin}
                            onChange={(e) => setUnlockPin(e.target.value)}
                            className="mt-1 w-full rounded-lg border border-amber-400 bg-white px-2.5 py-1.5 font-mono text-xs text-slate-900"
                          />
                        </div>
                        <button
                          type="submit"
                          disabled={isBusy || !unlockPin.trim()}
                          className="rounded-lg bg-slate-900 px-3 py-2 text-xs font-bold text-white"
                        >
                          Abrir
                        </button>
                      </form>
                    )}
                  </div>
                </div>

                <div className="grid grid-cols-2 gap-2 border-t border-slate-100 bg-slate-50/70 p-3">
                  <button
                    type="button"
                    disabled={isBusy}
                    onClick={() => void handleCardAction(proj, 'captura')}
                    className="rounded-xl bg-slate-900 px-3 py-2.5 text-xs font-bold text-white hover:bg-slate-800"
                  >
                    📷 Capturar Factura
                  </button>
                  <button
                    type="button"
                    disabled={isBusy}
                    onClick={() => void handleCardAction(proj, 'dashboard')}
                    className="rounded-xl border border-slate-300 bg-white px-3 py-2.5 text-xs font-bold text-slate-800 hover:bg-slate-100"
                  >
                    📊 Ver Libro / IVA
                  </button>
                </div>
              </article>
            );
          })}

          <button
            type="button"
            onClick={() => setModalOpen(true)}
            className="flex min-h-64 flex-col items-center justify-center gap-2 rounded-2xl border-2 border-dashed border-slate-300 bg-white/60 p-6 text-center text-slate-600 transition hover:border-emerald-500 hover:bg-emerald-50/40 hover:text-emerald-900"
          >
            <span
              aria-hidden="true"
              className="inline-flex h-12 w-12 items-center justify-center rounded-2xl bg-emerald-100 text-2xl font-bold text-emerald-800"
            >
              +
            </span>
            <span className="text-sm font-extrabold">Crear otra Cajita de Proyecto</span>
            <span className="max-w-56 text-xs text-slate-500">
              Agrega otro proyecto con su propio contribuyente, responsable y carpeta separada de
              comprobantes.
            </span>
          </button>
        </div>
      )}

      <dialog
        ref={dialogRef}
        aria-labelledby={dialogTitleId}
        onClose={() => setModalOpen(false)}
        className="m-auto w-full max-w-xl rounded-2xl border border-slate-200 bg-white p-5 text-slate-900 shadow-xl"
      >
        <div className="mb-3 flex items-start justify-between gap-3 border-b border-slate-100 pb-3">
          <div>
            <h1 id={dialogTitleId} className="text-base font-bold text-slate-900">
              Crear Nueva Cajita de Proyecto Fiscal
            </h1>
            <p className="mt-0.5 text-xs text-slate-600">
              Los comprobantes de esta cajita se guardarán en su propia carpeta física aislada.
            </p>
          </div>
          <button
            type="button"
            onClick={() => setModalOpen(false)}
            aria-label="Cerrar creación de proyecto"
            className="rounded-lg px-2.5 py-1 text-sm font-bold text-slate-500 hover:bg-slate-100"
          >
            ✕
          </button>
        </div>

        {errorMessage && modalOpen && (
          <div
            role="alert"
            className="mb-3 rounded-xl border border-red-300 bg-red-50 p-3 text-xs font-semibold text-red-900"
          >
            {errorMessage}
          </div>
        )}

        {renderCreationFormFields(true)}
      </dialog>
    </section>
  );
}

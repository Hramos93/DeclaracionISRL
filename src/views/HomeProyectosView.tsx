import { useEffect, useId, useMemo, useRef, useState, type FormEvent } from 'react';
import {
  computePersonalRifClient,
  type ColorCajita,
  type ProyectoFiscal,
  type RegimenIvaEmpresa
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
    regimen_iva: RegimenIvaEmpresa;
    color_cajita: ColorCajita;
    pin?: string;
  }) => Promise<void>;
  onSelectProject: (project: ProyectoFiscal, pin?: string) => Promise<void>;
}

const COLOR_STYLES: Record<
  ColorCajita,
  {
    label: string;
    topBar: string;
    iconBg: string;
    hoverBorder: string;
    swatch: string;
  }
> = {
  emerald: {
    label: 'Esmeralda',
    topBar: 'bg-emerald-500',
    iconBg: 'bg-emerald-50 text-emerald-700',
    hoverBorder: 'hover:border-emerald-400',
    swatch: 'bg-emerald-500'
  },
  sky: {
    label: 'Azul',
    topBar: 'bg-sky-500',
    iconBg: 'bg-sky-50 text-sky-700',
    hoverBorder: 'hover:border-sky-400',
    swatch: 'bg-sky-500'
  },
  amber: {
    label: 'Ámbar',
    topBar: 'bg-amber-500',
    iconBg: 'bg-amber-50 text-amber-700',
    hoverBorder: 'hover:border-amber-400',
    swatch: 'bg-amber-500'
  },
  violet: {
    label: 'Violeta',
    topBar: 'bg-violet-500',
    iconBg: 'bg-violet-50 text-violet-700',
    hoverBorder: 'hover:border-violet-400',
    swatch: 'bg-violet-500'
  },
  rose: {
    label: 'Coral',
    topBar: 'bg-rose-500',
    iconBg: 'bg-rose-50 text-rose-700',
    hoverBorder: 'hover:border-rose-400',
    swatch: 'bg-rose-500'
  },
  slate: {
    label: 'Pizarra',
    topBar: 'bg-slate-700',
    iconBg: 'bg-slate-100 text-slate-700',
    hoverBorder: 'hover:border-slate-400',
    swatch: 'bg-slate-700'
  }
};

export function HomeProyectosView({
  proyectos,
  activeProject,
  isBusy,
  errorMessage,
  onCreateProject,
  onSelectProject
}: HomeProyectosViewProps) {
  const headingId = useId();
  const createDialogTitleId = useId();
  const pinDialogTitleId = useId();
  const proyInputId = useId();
  const contribInputId = useId();
  const tipoInputId = useId();
  const cedulaInputId = useId();
  const cedulaHintId = useId();
  const respInputId = useId();
  const pinInputId = useId();
  const unlockPinInputId = useId();

  const createDialogRef = useRef<HTMLDialogElement | null>(null);
  const pinDialogRef = useRef<HTMLDialogElement | null>(null);

  const [createModalOpen, setCreateModalOpen] = useState(false);
  const [unlockProject, setUnlockProject] = useState<ProyectoFiscal | null>(null);
  const [unlockPin, setUnlockPin] = useState('');

  // Campos del formulario de nueva cajita
  const [nombreProyecto, setNombreProyecto] = useState('');
  const [nombreContribuyente, setNombreContribuyente] = useState('');
  const [tipoDocumento, setTipoDocumento] = useState('V');
  const [cedulaContribuyente, setCedulaContribuyente] = useState('');
  const [nombreResponsable, setNombreResponsable] = useState('');
  const [regimenIva, setRegimenIva] = useState<RegimenIvaEmpresa>('ordinario_mensual');
  const [colorCajita, setColorCajita] = useState<ColorCajita>('emerald');
  const [pin, setPin] = useState('');

  useEffect(() => {
    const dialog = createDialogRef.current;
    if (!dialog) return;
    if (createModalOpen && !dialog.open) {
      dialog.showModal();
    } else if (!createModalOpen && dialog.open) {
      dialog.close();
    }
  }, [createModalOpen]);

  useEffect(() => {
    const dialog = pinDialogRef.current;
    if (!dialog) return;
    if (unlockProject && !dialog.open) {
      dialog.showModal();
    } else if (!unlockProject && dialog.open) {
      dialog.close();
    }
  }, [unlockProject]);

  const rifPreview = useMemo(
    () => computePersonalRifClient(tipoDocumento, cedulaContribuyente),
    [tipoDocumento, cedulaContribuyente]
  );

  const resetForm = () => {
    setNombreProyecto('');
    setNombreContribuyente('');
    setTipoDocumento('V');
    setCedulaContribuyente('');
    setNombreResponsable('');
    setRegimenIva('ordinario_mensual');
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
      regimen_iva:
        tipoDocumento === 'J' || tipoDocumento === 'G' ? regimenIva : 'ordinario_mensual',
      color_cajita: colorCajita,
      pin: pin.trim() || undefined
    });
    resetForm();
    setCreateModalOpen(false);
  };

  const handleBoxClick = async (proj: ProyectoFiscal) => {
    if (proj.tiene_pin && proj.id !== activeProject?.id) {
      setUnlockProject(proj);
      setUnlockPin('');
      return;
    }
    await onSelectProject(proj);
  };

  const handleUnlockSubmit = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    if (!unlockProject || !unlockPin.trim()) return;
    await onSelectProject(unlockProject, unlockPin.trim());
    setUnlockProject(null);
    setUnlockPin('');
  };

  const renderCreationFormFields = (isModalContext: boolean) => (
    <form onSubmit={handleCreateSubmit} className="space-y-4">
      <div className="grid gap-3 sm:grid-cols-2">
        <div className="flex flex-col gap-1 sm:col-span-2">
          <label htmlFor={proyInputId} className="text-xs font-bold text-slate-800">
            Nombre del Proyecto *
          </label>
          <input
            id={proyInputId}
            name="nombre_proyecto"
            type="text"
            required
            autoFocus
            value={nombreProyecto}
            onChange={(e) => setNombreProyecto(e.target.value)}
            placeholder="Ej: Impuestos 2026 / Energy Box ISLR"
            className="rounded-xl border border-slate-300 bg-white px-3.5 py-2.5 text-slate-900"
          />
        </div>

        <div className="flex flex-col gap-1 sm:col-span-2">
          <label htmlFor={contribInputId} className="text-xs font-bold text-slate-800">
            Contribuyente Titular *
          </label>
          <input
            id={contribInputId}
            name="nombre_contribuyente"
            type="text"
            autoComplete="name"
            required
            value={nombreContribuyente}
            onChange={(e) => setNombreContribuyente(e.target.value)}
            placeholder="Nombre o Razón Social en las facturas"
            className="rounded-xl border border-slate-300 bg-white px-3.5 py-2.5 text-slate-900"
          />
        </div>

        <div className="flex flex-col gap-1">
          <label htmlFor={tipoInputId} className="text-xs font-bold text-slate-800">
            Tipo *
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
            <option value="J">J - Jurídico</option>
            <option value="P">P - Pasaporte</option>
            <option value="G">G - Gobierno</option>
          </select>
        </div>

        <div className="flex flex-col gap-1">
          <label htmlFor={cedulaInputId} className="text-xs font-bold text-slate-800">
            Cédula o Base RIF *
          </label>
          <span id={cedulaHintId} className="text-[11px] text-slate-500">
            5 a 8 dígitos numéricos.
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
        <div className="rounded-xl border border-emerald-200 bg-emerald-50/80 px-3 py-2 text-xs text-emerald-950">
          RIF Fiscal calculado: <strong className="font-mono">{rifPreview.rifFiscal}</strong> (con
          carpeta exclusiva de comprobantes).
        </div>
      )}

      {(tipoDocumento === 'J' || tipoDocumento === 'G') && (
        <fieldset className="space-y-1.5 rounded-xl border border-slate-200 bg-slate-50 p-3">
          <legend className="px-1 text-xs font-bold text-slate-800">
            Periodicidad de Declaración IVA / Anticipos (Empresas)
          </legend>
          <div className="grid gap-2 sm:grid-cols-2">
            <button
              type="button"
              aria-pressed={regimenIva === 'ordinario_mensual'}
              onClick={() => setRegimenIva('ordinario_mensual')}
              className={`rounded-xl border px-3 py-2 text-left text-xs font-semibold transition ${
                regimenIva === 'ordinario_mensual'
                  ? 'border-slate-900 bg-slate-900 text-white'
                  : 'border-slate-300 bg-white text-slate-700 hover:bg-slate-100'
              }`}
            >
              📅 Contribuyente Ordinario (Mensual)
            </button>
            <button
              type="button"
              aria-pressed={regimenIva === 'especial_quincenal'}
              onClick={() => setRegimenIva('especial_quincenal')}
              className={`rounded-xl border px-3 py-2 text-left text-xs font-semibold transition ${
                regimenIva === 'especial_quincenal'
                  ? 'border-slate-900 bg-slate-900 text-white'
                  : 'border-slate-300 bg-white text-slate-700 hover:bg-slate-100'
              }`}
            >
              ⚡ Sujeto Pasivo Especial (Quincenal Q1/Q2)
            </button>
          </div>
        </fieldset>
      )}

      <div className="grid gap-3 sm:grid-cols-2">
        <div className="flex flex-col gap-1">
          <div className="flex items-center justify-between gap-2">
            <label htmlFor={respInputId} className="text-xs font-bold text-slate-800">
              Responsable *
            </label>
            {nombreContribuyente.trim().length >= 3 &&
              nombreResponsable !== nombreContribuyente.trim() && (
                <button
                  type="button"
                  onClick={() => setNombreResponsable(nombreContribuyente.trim())}
                  className="min-h-6 rounded-md px-1.5 py-0.5 text-[11px] font-bold text-emerald-700 hover:bg-emerald-50"
                >
                  Mismo titular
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
            placeholder="Encargado de cargar facturas"
            className="rounded-xl border border-slate-300 bg-white px-3.5 py-2.5 text-slate-900"
          />
        </div>

        <div className="flex flex-col gap-1">
          <label htmlFor={pinInputId} className="text-xs font-bold text-slate-800">
            PIN <span className="font-normal text-slate-500">(Opcional)</span>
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
            placeholder="Sin PIN"
            className="rounded-xl border border-slate-300 bg-white px-3.5 py-2.5 font-mono text-slate-900"
          />
        </div>
      </div>

      <fieldset className="space-y-1.5">
        <legend className="text-xs font-bold text-slate-800">Color de la cajita</legend>
        <div className="flex flex-wrap gap-2">
          {(Object.keys(COLOR_STYLES) as ColorCajita[]).map((c) => {
            const selected = colorCajita === c;
            return (
              <button
                key={c}
                type="button"
                aria-pressed={selected}
                onClick={() => setColorCajita(c)}
                className={`inline-flex min-h-8 items-center gap-1.5 rounded-lg border px-2.5 py-1 text-xs font-semibold transition ${
                  selected
                    ? 'border-slate-900 bg-slate-900 text-white'
                    : 'border-slate-200 bg-white text-slate-700 hover:bg-slate-50'
                }`}
              >
                <span
                  aria-hidden="true"
                  className={`h-2.5 w-2.5 rounded-full ${COLOR_STYLES[c].swatch}`}
                />
                <span>{COLOR_STYLES[c].label}</span>
              </button>
            );
          })}
        </div>
      </fieldset>

      <div className="flex flex-wrap justify-end gap-2 pt-1">
        {isModalContext && (
          <button
            type="button"
            onClick={() => setCreateModalOpen(false)}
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
          className="rounded-xl bg-emerald-600 px-5 py-2.5 text-sm font-bold text-white shadow-xs hover:bg-emerald-700 disabled:opacity-60"
        >
          {isBusy ? 'Creando...' : 'Crear Cajita'}
        </button>
      </div>
    </form>
  );

  return (
    <section aria-labelledby={headingId} className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 id={headingId} className="text-lg font-extrabold tracking-tight text-slate-900">
            Mis Proyectos
          </h2>
          <p className="text-xs text-slate-500">
            Haz clic en una cajita para entrar a capturar y gestionar sus facturas.
          </p>
        </div>

        {proyectos.length > 0 && (
          <button
            type="button"
            onClick={() => setCreateModalOpen(true)}
            className="inline-flex min-h-10 items-center gap-1.5 rounded-xl bg-emerald-600 px-3.5 py-2 text-xs font-bold text-white shadow-xs hover:bg-emerald-700"
          >
            <span aria-hidden="true" className="text-sm leading-none">
              +
            </span>
            <span>Nueva Cajita</span>
          </button>
        )}
      </div>

      {errorMessage && !createModalOpen && !unlockProject && (
        <div
          role="alert"
          className="rounded-xl border border-red-300 bg-red-50 p-3 text-xs font-semibold text-red-900"
        >
          {errorMessage}
        </div>
      )}

      {proyectos.length === 0 ? (
        <div className="mx-auto max-w-xl rounded-2xl border border-slate-200 bg-white p-5 shadow-xs">
          <h3 className="text-base font-bold text-slate-900">Crea tu primer proyecto</h3>
          <p className="mb-4 mt-0.5 text-xs text-slate-500">
            Cada proyecto crea una cajita con su contribuyente, responsable y carpeta propia de
            comprobantes.
          </p>
          {renderCreationFormFields(false)}
        </div>
      ) : (
        <div
          className="grid gap-3"
          style={{ gridTemplateColumns: 'repeat(auto-fill, minmax(220px, 1fr))' }}
        >
          {proyectos.map((proj) => {
            const palette = COLOR_STYLES[proj.color_cajita] ?? COLOR_STYLES.emerald;
            return (
              <button
                key={proj.id}
                type="button"
                disabled={isBusy}
                onClick={() => void handleBoxClick(proj)}
                className={`group flex flex-col justify-between overflow-clip rounded-2xl border border-slate-200 bg-white text-left shadow-xs transition hover:-translate-y-0.5 hover:shadow-md ${palette.hoverBorder} disabled:opacity-60`}
              >
                <div className="w-full">
                  <div className={`h-1.5 w-full ${palette.topBar}`} />
                  <div className="p-3.5 pb-2.5">
                    <div className="flex items-start justify-between gap-2">
                      <div className="flex items-center gap-2 min-w-0">
                        <span
                          aria-hidden="true"
                          className={`inline-flex h-7 w-7 shrink-0 items-center justify-center rounded-lg text-sm ${palette.iconBg}`}
                        >
                          📦
                        </span>
                        <h3 className="truncate text-sm font-extrabold text-slate-900 group-hover:text-emerald-700">
                          {proj.nombre_proyecto}
                        </h3>
                      </div>
                      {proj.tiene_pin && (
                        <span
                          aria-label="Protegida con PIN"
                          className="shrink-0 text-xs text-slate-400"
                        >
                          🔒
                        </span>
                      )}
                    </div>

                    <div className="mt-2.5 space-y-0.5 min-w-0">
                      <p className="truncate text-xs font-bold text-slate-800">
                        {proj.nombre_contribuyente}
                      </p>
                      <p className="truncate font-mono text-[11px] text-slate-500">
                        {proj.rif_fiscal}
                        {proj.regimen_iva === 'especial_quincenal' && (
                          <span className="ml-1.5 rounded bg-amber-100 px-1.5 py-0.5 font-sans text-[10px] font-bold text-amber-950">
                            Especial Q1/Q2
                          </span>
                        )}
                      </p>
                      <p className="truncate pt-0.5 text-[11px] text-slate-500">
                        Resp: <span className="font-medium text-slate-700">{proj.nombre_responsable}</span>
                      </p>
                    </div>
                  </div>
                </div>

                <div className="flex w-full items-center justify-between gap-2 border-t border-slate-100 bg-slate-50/80 px-3.5 py-2 text-[11px]">
                  <span className="font-semibold text-slate-600">
                    {proj.cantidad_confirmadas}{' '}
                    {proj.cantidad_confirmadas === 1 ? 'factura' : 'facturas'}
                    {proj.cantidad_por_revisar > 0 && (
                      <span className="ml-1 inline-block h-1.5 w-1.5 rounded-full bg-amber-500 align-middle" />
                    )}
                  </span>
                  <span className="font-mono font-bold text-emerald-700">
                    Bs. {proj.iva_deducible_bs} →
                  </span>
                </div>
              </button>
            );
          })}

          <button
            type="button"
            onClick={() => setCreateModalOpen(true)}
            className="flex min-h-36 flex-col items-center justify-center gap-1.5 rounded-2xl border-2 border-dashed border-slate-200 bg-white/50 p-4 text-center text-slate-500 transition hover:border-emerald-400 hover:bg-emerald-50/30 hover:text-emerald-800"
          >
            <span
              aria-hidden="true"
              className="inline-flex h-8 w-8 items-center justify-center rounded-xl bg-slate-100 text-lg font-bold text-slate-600"
            >
              +
            </span>
            <span className="text-xs font-bold">Nueva Cajita</span>
          </button>
        </div>
      )}

      {/* Guía amigable de utilidad fiscal ISLR + IVA en el Home */}
      <section
        aria-label="Guía rápida para tu declaración de ISLR e IVA"
        className="rounded-2xl border border-slate-200 bg-white p-4 sm:p-5 shadow-xs"
      >
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-100 pb-3">
          <div>
            <h3 className="text-sm font-extrabold text-slate-900">
              🧭 ¿Cómo te ayuda cada Cajita a preparar tu Declaración de ISLR e IVA?
            </h3>
            <p className="text-xs text-slate-500">
              Todo lo que guardas aquí queda validado, legible y separado para cuando toque
              declarar ante el SENIAT.
            </p>
          </div>
          <span className="rounded-full bg-emerald-50 px-2.5 py-1 text-[11px] font-bold text-emerald-800 border border-emerald-200">
            Persona Natural (V/E) y Empresas (J/G)
          </span>
        </div>

        <div className="mt-3.5 grid gap-3 sm:grid-cols-2 lg:grid-cols-4 text-xs">
          <div className="rounded-xl bg-slate-50 p-3">
            <p className="font-bold text-slate-900">🛡️ 1. Solo facturas válidas</p>
            <p className="mt-1 text-slate-600">
              Verifica que tu <strong>Nombre y Cédula/RIF</strong> estén impresos y rechaza tickets
              de &ldquo;Consumidor Final&rdquo; o terceros que el SENIAT objetaría.
            </p>
          </div>

          <div className="rounded-xl bg-slate-50 p-3">
            <p className="font-bold text-slate-900">✨ 2. Tinta que no se borra</p>
            <p className="mt-1 text-slate-600">
              Oscurece la tinta térmica tipo escáner sin subir el peso de la foto y la guarda en la{' '}
              <strong>carpeta exclusiva</strong> de su cajita.
            </p>
          </div>

          <div className="rounded-xl bg-slate-50 p-3">
            <p className="font-bold text-slate-900">⚖️ 3. Planilla AR-I y 774 UT</p>
            <p className="mt-1 text-slate-600">
              Para asalariados (<strong>V/E</strong>): compara <strong>774 UT vs. Facturas</strong>,
              calcula tu <strong>% AR-I</strong> (Enero y variaciones trimestrales) y exporta el
              Excel para RRHH.
            </p>
          </div>

          <div className="rounded-xl bg-slate-50 p-3">
            <p className="font-bold text-slate-900">🏢 4. Cierre Mensual y Anual</p>
            <p className="mt-1 text-slate-600">
              Para empresas (<strong>J/G</strong>): corte <strong>Mensual o Quincenal</strong>,
              pre-liquidación <strong>Forma 30 IVA + Anticipo ISLR 1%</strong> y cierre anual por{' '}
              <strong>Tarifa N° 2</strong>.
            </p>
          </div>
        </div>
      </section>

      {/* Modal para crear nueva cajita */}
      <dialog
        ref={createDialogRef}
        aria-labelledby={createDialogTitleId}
        onClose={() => setCreateModalOpen(false)}
        className="m-auto w-full max-w-lg rounded-2xl border border-slate-200 bg-white p-5 text-slate-900 shadow-xl"
      >
        <div className="mb-3 flex items-start justify-between gap-3 border-b border-slate-100 pb-2.5">
          <div>
            <h1 id={createDialogTitleId} className="text-base font-bold text-slate-900">
              Nueva Cajita de Proyecto
            </h1>
            <p className="text-xs text-slate-500">
              Crea un espacio aislado para los comprobantes de este contribuyente.
            </p>
          </div>
          <button
            type="button"
            onClick={() => setCreateModalOpen(false)}
            aria-label="Cerrar ventana"
            className="rounded-lg px-2 py-1 text-sm font-bold text-slate-400 hover:bg-slate-100"
          >
            ✕
          </button>
        </div>

        {errorMessage && createModalOpen && (
          <div
            role="alert"
            className="mb-3 rounded-xl border border-red-300 bg-red-50 p-3 text-xs font-semibold text-red-900"
          >
            {errorMessage}
          </div>
        )}

        {renderCreationFormFields(true)}
      </dialog>

      {/* Modal compacto de PIN al hacer clic en una cajita protegida */}
      <dialog
        ref={pinDialogRef}
        aria-labelledby={pinDialogTitleId}
        onClose={() => {
          setUnlockProject(null);
          setUnlockPin('');
        }}
        className="m-auto w-full max-w-sm rounded-2xl border border-slate-200 bg-white p-5 text-slate-900 shadow-xl"
      >
        <div className="flex items-start justify-between gap-2">
          <div>
            <h1 id={pinDialogTitleId} className="text-sm font-bold text-slate-900">
              🔒 Abrir "{unlockProject?.nombre_proyecto}"
            </h1>
            <p className="mt-0.5 text-xs text-slate-500">
              Ingresa el PIN configurado para esta cajita.
            </p>
          </div>
          <button
            type="button"
            onClick={() => setUnlockProject(null)}
            aria-label="Cancelar desbloqueo"
            className="rounded-lg px-2 py-1 text-xs font-bold text-slate-400 hover:bg-slate-100"
          >
            ✕
          </button>
        </div>

        {errorMessage && unlockProject && (
          <div
            role="alert"
            className="mt-3 rounded-xl border border-red-300 bg-red-50 p-2.5 text-xs font-semibold text-red-900"
          >
            {errorMessage}
          </div>
        )}

        <form onSubmit={handleUnlockSubmit} className="mt-3 space-y-3">
          <div>
            <label htmlFor={unlockPinInputId} className="block text-xs font-semibold text-slate-700">
              PIN de acceso
            </label>
            <input
              id={unlockPinInputId}
              type="password"
              inputMode="numeric"
              required
              autoFocus
              value={unlockPin}
              onChange={(e) => setUnlockPin(e.target.value)}
              className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 font-mono text-sm text-slate-900"
            />
          </div>
          <div className="flex justify-end gap-2">
            <button
              type="button"
              onClick={() => setUnlockProject(null)}
              className="rounded-xl border border-slate-300 bg-white px-3.5 py-2 text-xs font-bold text-slate-700"
            >
              Cancelar
            </button>
            <button
              type="submit"
              disabled={isBusy || !unlockPin.trim()}
              className="rounded-xl bg-slate-900 px-4 py-2 text-xs font-bold text-white hover:bg-slate-800"
            >
              {isBusy ? 'Abriendo...' : 'Entrar a la Cajita'}
            </button>
          </div>
        </form>
      </dialog>
    </section>
  );
}

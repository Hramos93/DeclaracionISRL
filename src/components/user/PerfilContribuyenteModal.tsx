import { useEffect, useId, useMemo, useRef, useState, type FormEvent } from 'react';
import { computePersonalRifClient, type UsuarioPerfil } from '../../types/factura';

interface PerfilContribuyenteModalProps {
  isOpen: boolean;
  usuarios: UsuarioPerfil[];
  activeUser: UsuarioPerfil | null;
  isBusy: boolean;
  errorMessage: string | null;
  onClose: () => void;
  onCreateUser: (params: {
    nombre_completo: string;
    tipo_documento: string;
    cedula: string;
    pin?: string;
  }) => Promise<void>;
  onSwitchUser: (userId: string, pin?: string) => Promise<void>;
}

export function PerfilContribuyenteModal({
  isOpen,
  usuarios,
  activeUser,
  isBusy,
  errorMessage,
  onClose,
  onCreateUser,
  onSwitchUser
}: PerfilContribuyenteModalProps) {
  const titleId = useId();
  const nombreId = useId();
  const tipoId = useId();
  const cedulaId = useId();
  const cedulaHintId = useId();
  const pinId = useId();
  const switchPinId = useId();
  const requiredNoticeId = useId();

  const dialogRef = useRef<HTMLDialogElement | null>(null);
  const requiresInitialProfile = usuarios.length === 0;

  const [showCreateForm, setShowCreateForm] = useState(requiresInitialProfile);
  const [nombreCompleto, setNombreCompleto] = useState('');
  const [tipoDocumento, setTipoDocumento] = useState('V');
  const [cedula, setCedula] = useState('');
  const [pin, setPin] = useState('');
  const [pendingPinUserId, setPendingPinUserId] = useState<string | null>(null);
  const [switchPin, setSwitchPin] = useState('');
  const [dismissBlockedNotice, setDismissBlockedNotice] = useState(false);

  useEffect(() => {
    if (usuarios.length === 0) {
      setShowCreateForm(true);
    }
  }, [usuarios.length]);

  useEffect(() => {
    const dialog = dialogRef.current;
    if (!dialog) return;
    if (isOpen && !dialog.open) {
      setDismissBlockedNotice(false);
      dialog.showModal();
    } else if (!isOpen && dialog.open) {
      dialog.close();
    }
  }, [isOpen]);

  const rifPreview = useMemo(
    () => computePersonalRifClient(tipoDocumento, cedula),
    [tipoDocumento, cedula]
  );

  const handleCreateSubmit = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    if (!nombreCompleto.trim() || !cedula.trim()) return;
    await onCreateUser({
      nombre_completo: nombreCompleto.trim(),
      tipo_documento: tipoDocumento,
      cedula: cedula.trim(),
      pin: pin.trim() || undefined
    });
    setNombreCompleto('');
    setCedula('');
    setPin('');
    setShowCreateForm(false);
  };

  const handleSelectProfile = async (u: UsuarioPerfil) => {
    if (u.id === activeUser?.id) {
      if (!requiresInitialProfile) {
        dialogRef.current?.close();
      }
      return;
    }
    if (u.tiene_pin) {
      setPendingPinUserId(u.id);
      setSwitchPin('');
      return;
    }
    await onSwitchUser(u.id);
  };

  const handlePinUnlockSubmit = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    if (!pendingPinUserId || !switchPin.trim()) return;
    await onSwitchUser(pendingPinUserId, switchPin.trim());
    setPendingPinUserId(null);
    setSwitchPin('');
  };

  return (
    <dialog
      ref={dialogRef}
      aria-labelledby={titleId}
      onCancel={(e) => {
        if (requiresInitialProfile) {
          e.preventDefault();
          setDismissBlockedNotice(true);
        }
      }}
      onClose={() => {
        if (!requiresInitialProfile) {
          onClose();
        }
      }}
      className="m-auto w-full max-w-lg rounded-2xl border border-slate-200 bg-white p-5 text-slate-900 shadow-xl"
    >
      <div className="flex items-start justify-between gap-3">
        <div>
          <h1 id={titleId} className="text-base font-bold text-slate-900">
            {requiresInitialProfile
              ? 'Registrar Contribuyente Titular (SENIAT)'
              : 'Perfil del Contribuyente Activo'}
          </h1>
          <p className="mt-0.5 text-xs text-slate-600">
            FactuVE asocia el IVA deducible a tu usuario y solo acepta facturas donde coincidan tu{' '}
            <strong>Nombre</strong> y tu <strong>Cédula / RIF</strong>.
          </p>
        </div>

        {!requiresInitialProfile && (
          <button
            type="button"
            onClick={() => dialogRef.current?.close()}
            aria-label="Cerrar gestión de contribuyente"
            className="rounded-lg px-2.5 py-1 text-sm font-bold text-slate-500 hover:bg-slate-100"
          >
            ✕
          </button>
        )}
      </div>

      {dismissBlockedNotice && requiresInitialProfile && (
        <p
          id={requiredNoticeId}
          role="alert"
          className="mt-3 rounded-xl border border-amber-300 bg-amber-50 p-3 text-xs font-semibold text-amber-950"
        >
          Registra primero tu Nombre y Cédula para poder validar la titularidad fiscal de las
          facturas que captures.
        </p>
      )}

      {errorMessage && (
        <div
          role="alert"
          className="mt-3 rounded-xl border border-red-300 bg-red-50 p-3 text-xs font-semibold text-red-900"
        >
          {errorMessage}
        </div>
      )}

      {usuarios.length > 0 && (
        <div className="mt-4 space-y-2">
          <h2 className="text-xs font-bold uppercase tracking-wide text-slate-500">
            Contribuyentes Registrados
          </h2>
          <ul className="space-y-2">
            {usuarios.map((u) => {
              const isCurrent = u.id === activeUser?.id;
              return (
                <li
                  key={u.id}
                  className={`rounded-xl border p-3 ${
                    isCurrent
                      ? 'border-emerald-400 bg-emerald-50/70'
                      : 'border-slate-200 bg-slate-50'
                  }`}
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div>
                      <p className="text-sm font-bold text-slate-900">
                        {u.nombre_completo}{' '}
                        {u.tiene_pin && (
                          <span aria-label="Protegido con PIN" className="text-xs">
                            🔒
                          </span>
                        )}
                      </p>
                      <p className="font-mono text-xs text-slate-600">
                        C.I.: {u.tipo_documento}-{u.cedula_base} • RIF: {u.rif_fiscal}
                      </p>
                    </div>

                    {isCurrent ? (
                      <span className="rounded-full bg-emerald-600 px-3 py-1 text-xs font-bold text-white">
                        ✓ Activo
                      </span>
                    ) : (
                      <button
                        type="button"
                        disabled={isBusy}
                        onClick={() => void handleSelectProfile(u)}
                        className="rounded-xl border border-slate-300 bg-white px-3 py-1.5 text-xs font-bold text-slate-800 hover:bg-slate-100"
                      >
                        Usar este perfil
                      </button>
                    )}
                  </div>

                  {pendingPinUserId === u.id && (
                    <form
                      onSubmit={handlePinUnlockSubmit}
                      className="mt-2.5 flex flex-wrap items-end gap-2 border-t border-slate-200 pt-2.5"
                    >
                      <div className="flex-1 min-w-40">
                        <label
                          htmlFor={switchPinId}
                          className="block text-[11px] font-semibold text-slate-700"
                        >
                          Ingresa el PIN de {u.nombre_completo}:
                        </label>
                        <input
                          id={switchPinId}
                          name="switch_pin"
                          type="password"
                          inputMode="numeric"
                          autoComplete="current-password"
                          required
                          autoFocus
                          value={switchPin}
                          onChange={(e) => setSwitchPin(e.target.value)}
                          className="mt-1 w-full rounded-xl border border-slate-300 bg-white px-3 py-2 font-mono text-sm text-slate-900"
                        />
                      </div>
                      <button
                        type="submit"
                        disabled={isBusy || !switchPin.trim()}
                        className="rounded-xl bg-slate-900 px-3.5 py-2 text-xs font-bold text-white hover:bg-slate-800"
                      >
                        Activar
                      </button>
                    </form>
                  )}
                </li>
              );
            })}
          </ul>

          {!showCreateForm && (
            <button
              type="button"
              onClick={() => setShowCreateForm(true)}
              className="mt-2 w-full rounded-xl border border-dashed border-slate-300 bg-white py-2.5 text-xs font-bold text-slate-700 hover:bg-slate-50"
            >
              + Agregar otro contribuyente (familiar o empresa)
            </button>
          )}
        </div>
      )}

      {showCreateForm && (
        <form onSubmit={handleCreateSubmit} className="mt-4 space-y-3 border-t border-slate-100 pt-3">
          <div className="flex flex-col gap-1">
            <label htmlFor={nombreId} className="text-xs font-semibold text-slate-700">
              Nombre y Apellido Completo *
            </label>
            <input
              id={nombreId}
              name="nombre_completo"
              type="text"
              autoComplete="name"
              required
              autoFocus
              aria-describedby={dismissBlockedNotice ? requiredNoticeId : undefined}
              value={nombreCompleto}
              onChange={(e) => setNombreCompleto(e.target.value)}
              placeholder="Ej: Juan Carlos Pérez"
              className="rounded-xl border border-slate-300 px-3 py-2.5 text-slate-900"
            />
          </div>

          <div className="grid grid-cols-12 gap-2.5">
            <div className="col-span-4 flex flex-col gap-1">
              <label htmlFor={tipoId} className="text-xs font-semibold text-slate-700">
                Tipo *
              </label>
              <select
                id={tipoId}
                name="tipo_documento"
                value={tipoDocumento}
                onChange={(e) => setTipoDocumento(e.target.value)}
                className="rounded-xl border border-slate-300 bg-white px-2.5 py-2.5 font-mono text-slate-900"
              >
                <option value="V">V - Venezolano</option>
                <option value="E">E - Extranjero</option>
                <option value="J">J - Jurídico</option>
                <option value="P">P - Pasaporte</option>
                <option value="G">G - Gobierno</option>
              </select>
            </div>

            <div className="col-span-8 flex flex-col gap-1">
              <label htmlFor={cedulaId} className="text-xs font-semibold text-slate-700">
                Número de Cédula / Base RIF *
              </label>
              <span id={cedulaHintId} className="text-[11px] text-slate-500">
                Solo números (5 a 8 dígitos); el RIF SENIAT se calcula solo.
              </span>
              <input
                id={cedulaId}
                name="cedula"
                type="text"
                inputMode="numeric"
                required
                aria-describedby={cedulaHintId}
                value={cedula}
                onChange={(e) => setCedula(e.target.value)}
                placeholder="Ej: 14580230"
                className="rounded-xl border border-slate-300 px-3 py-2.5 font-mono text-slate-900"
              />
            </div>
          </div>

          {rifPreview && (
            <div className="rounded-xl border border-emerald-200 bg-emerald-50/70 px-3 py-2 text-xs text-emerald-950">
              Equivalencia SENIAT Módulo 11 activa: aceptará tickets con Cédula{' '}
              <strong className="font-mono">
                {tipoDocumento}-{rifPreview.cedulaBase}
              </strong>{' '}
              o RIF completo <strong className="font-mono">{rifPreview.rifFiscal}</strong>.
            </div>
          )}

          <div className="flex flex-col gap-1">
            <label htmlFor={pinId} className="text-xs font-semibold text-slate-700">
              PIN de Protección del Perfil <span className="font-normal text-slate-500">(Opcional, mín. 4 dígitos)</span>
            </label>
            <input
              id={pinId}
              name="pin"
              type="password"
              inputMode="numeric"
              autoComplete="new-password"
              minLength={4}
              value={pin}
              onChange={(e) => setPin(e.target.value)}
              placeholder="Déjalo vacío si el teléfono es de uso personal"
              className="rounded-xl border border-slate-300 px-3 py-2.5 font-mono text-slate-900"
            />
          </div>

          <div className="flex justify-end gap-2 pt-1">
            {!requiresInitialProfile && (
              <button
                type="button"
                onClick={() => setShowCreateForm(false)}
                className="rounded-xl border border-slate-300 bg-white px-4 py-2.5 text-xs font-bold text-slate-700 hover:bg-slate-100"
              >
                Cancelar
              </button>
            )}
            <button
              type="submit"
              disabled={isBusy || !rifPreview || nombreCompleto.trim().length < 3}
              className="rounded-xl bg-emerald-600 px-5 py-2.5 text-xs font-bold text-white hover:bg-emerald-700 disabled:opacity-60"
            >
              {isBusy ? 'Guardando perfil...' : '✓ Guardar y Activar Contribuyente'}
            </button>
          </div>
        </form>
      )}
    </dialog>
  );
}

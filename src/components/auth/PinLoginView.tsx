import { useId, useState, type FormEvent } from 'react';

interface PinLoginViewProps {
  isSubmitting: boolean;
  errorMessage: string | null;
  onLogin: (pin: string) => Promise<void>;
}

export function PinLoginView({ isSubmitting, errorMessage, onLogin }: PinLoginViewProps) {
  const pinId = useId();
  const headingId = useId();
  const [pin, setPin] = useState('');
  const [showPin, setShowPin] = useState(false);

  const handleSubmit = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    if (!pin.trim()) return;
    await onLogin(pin.trim());
  };

  return (
    <div className="min-h-dvh flex items-center justify-center bg-slate-900 px-4 py-10">
      <form
        method="POST"
        onSubmit={handleSubmit}
        aria-labelledby={headingId}
        className="w-full max-w-sm space-y-4 rounded-2xl border border-slate-700 bg-white p-6 text-slate-900 shadow-xl"
      >
        <div className="flex items-center gap-3">
          <span
            aria-hidden="true"
            className="inline-flex h-10 w-10 items-center justify-center rounded-xl bg-emerald-500 text-slate-950 font-extrabold text-sm"
          >
            FV
          </span>
          <div>
            <h1 id={headingId} className="text-lg font-bold text-slate-900">
              Acceso Protegido FactuVE
            </h1>
            <p className="text-xs text-slate-600">
              Sesión cifrada con cookie HttpOnly (sin tokens en localStorage)
            </p>
          </div>
        </div>

        {errorMessage && (
          <div
            role="alert"
            className="rounded-xl border border-red-300 bg-red-50 p-3 text-xs font-semibold text-red-900"
          >
            {errorMessage}
          </div>
        )}

        <div className="flex flex-col gap-1.5">
          <div className="flex items-center justify-between">
            <label htmlFor={pinId} className="text-xs font-bold text-slate-700">
              PIN o Clave Maestra *
            </label>
            <button
              type="button"
              aria-pressed={showPin}
              onClick={() => setShowPin((s) => !s)}
              className="rounded-lg px-2 py-1 text-xs font-semibold text-emerald-700 hover:bg-emerald-50"
            >
              {showPin ? 'Ocultar' : 'Mostrar'}
            </button>
          </div>
          <input
            id={pinId}
            name="pin"
            type={showPin ? 'text' : 'password'}
            autoComplete="current-password"
            required
            minLength={4}
            value={pin}
            onChange={(e) => setPin(e.target.value)}
            className="rounded-xl border border-slate-300 px-3.5 py-2.5 font-mono text-slate-900"
          />
        </div>

        <button
          type="submit"
          disabled={isSubmitting}
          className="w-full rounded-xl bg-emerald-600 px-5 py-3 text-sm font-bold text-white shadow-xs hover:bg-emerald-700 disabled:opacity-60"
        >
          {isSubmitting ? 'Verificando...' : 'Desbloquear FactuVE'}
        </button>
      </form>
    </div>
  );
}

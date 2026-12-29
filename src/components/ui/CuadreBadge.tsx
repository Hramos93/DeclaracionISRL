import type { ResultadoCuadreLocal } from '../../types/factura';

interface CuadreBadgeProps {
  evaluacion: ResultadoCuadreLocal;
}

export function CuadreBadge({ evaluacion }: CuadreBadgeProps) {
  if (evaluacion.esCuadreValido) {
    return (
      <div
        role="status"
        aria-live="polite"
        className="rounded-xl border border-emerald-300 bg-emerald-50 p-3.5 text-emerald-950"
      >
        <div className="flex items-center justify-between gap-2">
          <span className="inline-flex items-center gap-2 font-semibold text-sm">
            <span
              aria-hidden="true"
              className="inline-flex h-6 w-6 items-center justify-center rounded-full bg-emerald-600 text-white text-xs font-bold"
            >
              ✓
            </span>
            Cuadre Fiscal Verificado (Δ {evaluacion.diferenciaBs} Bs. ≤ 0.05 Bs.)
          </span>
          <span className="rounded-lg bg-emerald-700 px-2.5 py-1 text-xs font-bold text-white">
            Lista para Confirmar
          </span>
        </div>
        <p className="mt-1.5 text-xs text-emerald-800">
          Suma de componentes ({evaluacion.sumaCalculadaBs} Bs.) coincide con el Total. IVA
          deducible: <strong>{evaluacion.ivaDeducibleBs} Bs.</strong>
        </p>
      </div>
    );
  }

  return (
    <div
      role="status"
      aria-live="polite"
      className="rounded-xl border border-amber-400 bg-amber-50 p-3.5 text-amber-950"
    >
      <div className="flex items-center justify-between gap-2">
        <span className="inline-flex items-center gap-2 font-semibold text-sm">
          <span
            aria-hidden="true"
            className="inline-flex h-6 w-6 items-center justify-center rounded-full bg-amber-600 text-white text-xs font-bold"
          >
            !
          </span>
          Requiere Revisión Manual (Δ {evaluacion.diferenciaBs} Bs.)
        </span>
        <span className="rounded-lg bg-amber-700 px-2.5 py-1 text-xs font-bold text-white">
          Estado: Revisar
        </span>
      </div>
      <ul className="mt-2 list-disc space-y-1 pl-5 text-xs text-amber-900">
        {evaluacion.motivos.map((motivo) => (
          <li key={motivo}>{motivo}</li>
        ))}
      </ul>
    </div>
  );
}

import type { ReactNode } from 'react';
import type { ProyectoFiscal } from '../../types/factura';

export type ActiveTab = 'home' | 'captura' | 'revision' | 'dashboard';

interface MobileShellProps {
  activeTab: ActiveTab;
  onSelectTab: (tab: ActiveTab) => void;
  onOpenPendingReview?: () => void;
  pendingReviewCount: number;
  hasActiveDraft: boolean;
  isOnline?: boolean;
  authRequired?: boolean;
  onLogout?: () => void;
  activeProject?: ProyectoFiscal | null;
  projectsCount?: number;
  children: ReactNode;
}

export function MobileShell({
  activeTab,
  onSelectTab,
  onOpenPendingReview,
  pendingReviewCount,
  hasActiveDraft,
  isOnline = true,
  authRequired = false,
  onLogout,
  activeProject = null,
  projectsCount = 0,
  children
}: MobileShellProps) {
  const shortContrib = activeProject
    ? activeProject.nombre_contribuyente.trim().split(/\s+/)[0]
    : null;

  return (
    <div className="min-h-dvh flex flex-col bg-slate-50 text-slate-900">
      <header className="sticky top-0 z-30 border-b border-slate-800 bg-slate-900 text-white shadow-sm">
        <div className="mx-auto flex max-w-5xl items-center justify-between gap-3 px-4 py-3">
          <div className="flex items-center gap-2.5 min-w-0">
            <button
              type="button"
              onClick={() => onSelectTab('home')}
              aria-label="Ir al inicio de Proyectos"
              className="inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-emerald-500 text-slate-950 font-extrabold text-sm hover:bg-emerald-400"
            >
              FV
            </button>
            <div className="min-w-0">
              <h1 className="truncate text-base font-bold leading-tight tracking-tight">
                FactuVE — IVA Deducible
              </h1>
              <p className="truncate text-xs text-slate-300">
                {activeProject
                  ? `📦 ${activeProject.nombre_proyecto} • Resp: ${activeProject.nombre_responsable}`
                  : 'Proyectos Fiscales por Cajitas • SENIAT & USD BCV'}
              </p>
            </div>
          </div>

          <div className="flex flex-wrap items-center justify-end gap-2">
            <button
              type="button"
              onClick={() => onSelectTab('home')}
              className={`inline-flex items-center gap-1.5 rounded-full px-3 py-1.5 text-xs font-semibold border transition ${
                activeProject
                  ? 'border-emerald-400/50 bg-emerald-500/15 text-emerald-200 hover:bg-emerald-500/25'
                  : 'border-amber-400/60 bg-amber-400/20 text-amber-100 hover:bg-amber-400/30'
              }`}
            >
              <span aria-hidden="true">📦</span>
              {activeProject ? (
                <span className="max-w-44 truncate">
                  {activeProject.nombre_proyecto} ({shortContrib} • {activeProject.tipo_documento}-
                  {activeProject.cedula_base})
                </span>
              ) : (
                <span>Crear Proyecto</span>
              )}
            </button>

            {!isOnline && (
              <span className="rounded-full bg-rose-500/20 px-2.5 py-1 text-[11px] font-bold text-rose-200 border border-rose-400/40">
                📴 Sin señal
              </span>
            )}
            {activeProject && pendingReviewCount > 0 && (
              <button
                type="button"
                onClick={() =>
                  onOpenPendingReview ? onOpenPendingReview() : onSelectTab('dashboard')
                }
                className="inline-flex items-center gap-1.5 rounded-full bg-amber-400/20 px-3 py-1.5 text-xs font-semibold text-amber-200 border border-amber-400/40"
              >
                <span aria-hidden="true">●</span>
                {pendingReviewCount} por revisar
              </button>
            )}
            {authRequired && onLogout && (
              <button
                type="button"
                onClick={onLogout}
                className="rounded-xl border border-slate-700 bg-slate-800 px-2.5 py-1.5 text-xs font-semibold text-slate-200 hover:bg-slate-700"
              >
                Salir
              </button>
            )}
          </div>
        </div>
      </header>

      <main className="mx-auto w-full max-w-5xl flex-1 px-4 pt-4 pb-28">{children}</main>

      <nav
        aria-label="Navegación principal"
        className="safe-bottom-nav fixed inset-x-0 bottom-0 z-30 border-t border-slate-200 bg-white/95 backdrop-blur"
      >
        <div className="mx-auto grid max-w-xl grid-cols-4 gap-1.5 pt-2">
          <button
            type="button"
            onClick={() => onSelectTab('home')}
            aria-current={activeTab === 'home' ? 'page' : undefined}
            className={`relative flex flex-col items-center justify-center rounded-xl px-2 py-2 text-xs font-semibold transition-colors ${
              activeTab === 'home'
                ? 'bg-slate-900 text-white'
                : 'text-slate-600 hover:bg-slate-100'
            }`}
          >
            <span aria-hidden="true" className="text-base leading-none mb-1">
              🏠
            </span>
            <span>Proyectos{projectsCount > 0 ? ` (${projectsCount})` : ''}</span>
          </button>

          <button
            type="button"
            onClick={() => onSelectTab('captura')}
            aria-current={activeTab === 'captura' ? 'page' : undefined}
            className={`flex flex-col items-center justify-center rounded-xl px-2 py-2 text-xs font-semibold transition-colors ${
              activeTab === 'captura'
                ? 'bg-slate-900 text-white'
                : 'text-slate-600 hover:bg-slate-100'
            }`}
          >
            <span aria-hidden="true" className="text-base leading-none mb-1">
              📷
            </span>
            <span>Capturar</span>
          </button>

          <button
            type="button"
            onClick={() => onSelectTab('revision')}
            aria-current={activeTab === 'revision' ? 'page' : undefined}
            className={`relative flex flex-col items-center justify-center rounded-xl px-2 py-2 text-xs font-semibold transition-colors ${
              activeTab === 'revision'
                ? 'bg-slate-900 text-white'
                : 'text-slate-600 hover:bg-slate-100'
            }`}
          >
            <span aria-hidden="true" className="text-base leading-none mb-1">
              🧾
            </span>
            <span>Revisión</span>
            {hasActiveDraft && (
              <span
                aria-label="Factura en edición activa"
                className="absolute top-1.5 right-3 h-2.5 w-2.5 rounded-full bg-emerald-500"
              />
            )}
          </button>

          <button
            type="button"
            onClick={() => onSelectTab('dashboard')}
            aria-current={activeTab === 'dashboard' ? 'page' : undefined}
            className={`flex flex-col items-center justify-center rounded-xl px-2 py-2 text-xs font-semibold transition-colors ${
              activeTab === 'dashboard'
                ? 'bg-slate-900 text-white'
                : 'text-slate-600 hover:bg-slate-100'
            }`}
          >
            <span aria-hidden="true" className="text-base leading-none mb-1">
              📊
            </span>
            <span>Mes / IVA</span>
          </button>
        </div>
      </nav>
    </div>
  );
}

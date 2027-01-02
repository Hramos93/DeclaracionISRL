import {
  useCallback,
  useEffect,
  useId,
  useRef,
  useState,
  type FormEvent,
  type KeyboardEvent
} from 'react';
import { PlanillaAriPanel } from '../components/islr/PlanillaAriPanel';
import {
  fetchSimulacionIslrAnual,
  updatePerfilIslrAnual
} from '../services/apiClient';
import type { SimulacionIslrAnualResponse } from '../types/factura';

interface IslrAnualViewProps {
  anio: number;
  onChangeAnio: (anio: number) => void;
}

export function IslrAnualView({ anio, onChangeAnio }: IslrAnualViewProps) {
  const headingId = useId();
  const anioId = useId();
  const ingresosId = useId();
  const arcId = useId();
  const utId = useId();
  const cargasId = useId();
  const chkIvaId = useId();
  const tabDefinitivaId = useId();
  const tabAriId = useId();
  const tabDefRef = useRef<HTMLButtonElement>(null);
  const tabAriRef = useRef<HTMLButtonElement>(null);

  const [islrSubTab, setIslrSubTab] = useState<'definitiva' | 'ari'>('definitiva');
  const [sim, setSim] = useState<SimulacionIslrAnualResponse | null>(null);
  const [isLoading, setIsLoading] = useState(false);
  const [isSaving, setIsSaving] = useState(false);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [savedNotice, setSavedNotice] = useState<string | null>(null);

  // Campos editables del perfil anual ISLR
  const [ingresosBs, setIngresosBs] = useState('0.00');
  const [retencionesArcBs, setRetencionesArcBs] = useState('0.00');
  const [valorUtBs, setValorUtBs] = useState('9.00');
  const [cargasFamiliares, setCargasFamiliares] = useState(0);
  const [incluirIva, setIncluirIva] = useState(true);

  const loadSimulacion = useCallback(async () => {
    setIsLoading(true);
    setErrorMessage(null);
    try {
      const data = await fetchSimulacionIslrAnual(anio);
      setSim(data);
      setIngresosBs(data.ingresos_brutos_bs);
      setRetencionesArcBs(data.retenciones_arc_bs);
      setValorUtBs(Number(data.valor_ut_bs).toFixed(2));
      setCargasFamiliares(data.cargas_familiares);
      setIncluirIva(data.incluir_iva_en_desgravamen);
    } catch (err) {
      setErrorMessage(
        err instanceof Error
          ? err.message
          : 'No se pudo cargar la simulación anual de ISLR.'
      );
    } finally {
      setIsLoading(false);
    }
  }, [anio]);

  useEffect(() => {
    void loadSimulacion();
  }, [loadSimulacion]);

  const handleSaveSubmit = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    setIsSaving(true);
    setErrorMessage(null);
    setSavedNotice(null);
    try {
      const updated = await updatePerfilIslrAnual(anio, {
        ingresos_brutos_bs: ingresosBs.replace(',', '.').trim() || '0.00',
        retenciones_arc_bs: retencionesArcBs.replace(',', '.').trim() || '0.00',
        cargas_familiares: Number.isFinite(cargasFamiliares) ? cargasFamiliares : 0,
        valor_ut_bs: valorUtBs.replace(',', '.').trim() || '9.00',
        incluir_iva_en_desgravamen: incluirIva
      });
      setSim(updated);
      setSavedNotice('✓ Cálculo anual de ISLR actualizado y guardado en esta cajita.');
    } catch (err) {
      setErrorMessage(
        err instanceof Error ? err.message : 'No se pudieron guardar los datos de ISLR.'
      );
    } finally {
      setIsSaving(false);
    }
  };

  const isJuridica = sim?.tipo_contribuyente === 'persona_juridica';
  const sem = sim?.semaforo_desgravamen;

  const handleTabKeyDown = (e: KeyboardEvent<HTMLDivElement>) => {
    if (e.key === 'ArrowRight' || e.key === 'End') {
      e.preventDefault();
      setIslrSubTab('ari');
      tabAriRef.current?.focus();
    } else if (e.key === 'ArrowLeft' || e.key === 'Home') {
      e.preventDefault();
      setIslrSubTab('definitiva');
      tabDefRef.current?.focus();
    }
  };

  const progress774Pct = (() => {
    if (!sem || !sem.aplica_a_contribuyente) return 0;
    const unico = Number.parseFloat(sem.desgravamen_unico_bs);
    const det = Number.parseFloat(sem.desgravamen_detallado_total_bs);
    if (!Number.isFinite(unico) || unico <= 0) return 0;
    return Math.min(100, Math.round((det / unico) * 100));
  })();

  return (
    <section aria-labelledby={headingId} className="space-y-5">
      {/* Encabezado y selector de ejercicio fiscal */}
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-slate-200 bg-white p-4 sm:p-5 shadow-xs">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <h2 id={headingId} className="text-lg font-extrabold text-slate-900">
              Preparación y Simulador Anual de ISLR
            </h2>
            {sim && (
              <span className="rounded-full bg-slate-900 px-2.5 py-0.5 text-[11px] font-bold text-emerald-300">
                {isJuridica ? '🏢 Persona Jurídica (J/G)' : '👤 Persona Natural (V/E)'}
              </span>
            )}
          </div>
          <p className="mt-0.5 text-xs text-slate-500">
            {sim
              ? `${sim.nombre_contribuyente} (${sim.rif_contribuyente}) • ${sim.tarifa_aplicada} • ${sim.cantidad_facturas_confirmadas_anio} facturas confirmadas en ${anio}`
              : 'Cargando datos fiscales de la cajita...'}
          </p>
        </div>

        <div className="flex items-center gap-2">
          <label htmlFor={anioId} className="text-xs font-bold text-slate-700">
            Ejercicio Fiscal:
          </label>
          <select
            id={anioId}
            value={anio}
            onChange={(e) => onChangeAnio(Number(e.target.value))}
            className="rounded-xl border border-slate-300 bg-white px-3 py-2 text-xs font-bold text-slate-900"
          >
            {[anio - 1, anio, anio + 1].map((y) => (
              <option key={y} value={y}>
                Año {y}
              </option>
            ))}
          </select>
        </div>
      </div>

      {errorMessage && (
        <div
          role="alert"
          className="rounded-xl border border-red-300 bg-red-50 p-3.5 text-xs font-semibold text-red-900"
        >
          {errorMessage}
        </div>
      )}

      {savedNotice && (
        <div
          role="status"
          aria-live="polite"
          className="rounded-xl border border-emerald-300 bg-emerald-50 p-3 text-xs font-semibold text-emerald-950"
        >
          {savedNotice}
        </div>
      )}

      {/* Selector de modo para Persona Natural: Declaración Definitiva Anual vs. Planilla AR-I */}
      {sim && !isJuridica && (
        <div
          role="tablist"
          aria-label="Modalidades de Impuesto Sobre la Renta"
          onKeyDown={handleTabKeyDown}
          className="flex overflow-x-auto rounded-2xl border border-slate-200 bg-white px-2 shadow-xs"
        >
          <button
            ref={tabDefRef}
            id={tabDefinitivaId}
            type="button"
            role="tab"
            tabIndex={islrSubTab === 'definitiva' ? 0 : -1}
            aria-selected={islrSubTab === 'definitiva'}
            onClick={() => setIslrSubTab('definitiva')}
            className="relative flex-none px-4 py-3 text-xs font-bold text-slate-600 transition hover:text-slate-900 aria-selected:text-emerald-800 aria-selected:after:absolute aria-selected:after:inset-x-2 aria-selected:after:bottom-0 aria-selected:after:border-b-[3px] aria-selected:after:border-emerald-600"
          >
            📋 Declaración Definitiva Anual ({anio})
          </button>
          <button
            ref={tabAriRef}
            id={tabAriId}
            type="button"
            role="tab"
            tabIndex={islrSubTab === 'ari' ? 0 : -1}
            aria-selected={islrSubTab === 'ari'}
            onClick={() => setIslrSubTab('ari')}
            className="relative flex-none px-4 py-3 text-xs font-bold text-slate-600 transition hover:text-slate-900 aria-selected:text-emerald-800 aria-selected:after:absolute aria-selected:after:inset-x-2 aria-selected:after:bottom-0 aria-selected:after:border-b-[3px] aria-selected:after:border-emerald-600"
          >
            📑 Planilla AR-I (Nómina / RRHH Decreto 1.808)
          </button>
        </div>
      )}

      {!isJuridica && islrSubTab === 'ari' ? (
        <div role="tabpanel" aria-labelledby={tabAriId}>
          <PlanillaAriPanel anio={anio} />
        </div>
      ) : (
        <div
          role={!isJuridica ? 'tabpanel' : undefined}
          aria-labelledby={!isJuridica ? tabDefinitivaId : undefined}
          className="space-y-5"
        >
      {/* PASO 3: Semáforo 774 UT vs. Desgravamen Detallado (Personas Naturales) */}
      {sem && sem.aplica_a_contribuyente && (
        <div
          className={`rounded-2xl border-2 p-4 sm:p-5 shadow-xs ${
            sem.opcion_recomendada === 'detallado_facturas'
              ? 'border-emerald-400 bg-emerald-50/60'
              : 'border-sky-300 bg-sky-50/50'
          }`}
        >
          <div className="flex flex-wrap items-start justify-between gap-2">
            <div>
              <span
                className={`inline-block rounded-full px-2.5 py-0.5 text-[11px] font-bold ${
                  sem.opcion_recomendada === 'detallado_facturas'
                    ? 'bg-emerald-700 text-white'
                    : 'bg-sky-700 text-white'
                }`}
              >
                {sem.opcion_recomendada === 'detallado_facturas'
                  ? '✅ Recomendado: Desgravámenes Detallados (Tus Facturas)'
                  : '💡 Recomendado hoy: Desgravamen Único (774 UT)'}
              </span>
              <h3 className="mt-1.5 text-sm font-extrabold text-slate-900">
                Semáforo Art. 59 y 60 Ley de ISLR: 774 UT vs. Tus Facturas Confirmadas
              </h3>
              <p className="mt-1 text-xs text-slate-700">{sem.mensaje}</p>
            </div>

            <div className="rounded-xl bg-white/90 px-3 py-2 text-right border border-slate-200">
              <span className="block text-[11px] text-slate-500">Desgravamen aplicado</span>
              <strong className="font-mono text-base font-extrabold text-slate-900">
                Bs. {sem.desgravamen_aplicado_bs}
              </strong>
            </div>
          </div>

          {/* Barra visual de progreso hacia o sobre 774 UT */}
          <div className="mt-3.5">
            <div className="mb-1 flex justify-between text-[11px] font-semibold text-slate-600">
              <span>
                Tus facturas Art. 60: Bs. {sem.desgravamen_detallado_total_bs} (
                {sem.desgravamen_detallado_ut} UT)
              </span>
              <span>Meta 774 UT: Bs. {sem.desgravamen_unico_bs}</span>
            </div>
            <div className="h-2.5 w-full overflow-clip rounded-full bg-white border border-slate-200">
              <div
                style={{ width: `${progress774Pct}%` }}
                className={`h-full transition-all ${
                  sem.opcion_recomendada === 'detallado_facturas'
                    ? 'bg-emerald-600'
                    : 'bg-sky-500'
                }`}
              />
            </div>
          </div>

          <div className="mt-3.5 grid gap-2.5 sm:grid-cols-3 text-xs">
            <div className="rounded-xl border border-slate-200/80 bg-white p-3">
              <span className="block text-[11px] font-semibold text-slate-500">
                🏥 Salud, HCM y Odontología
              </span>
              <strong className="mt-0.5 block font-mono text-sm text-slate-900">
                Bs. {sem.salud_hcm_bs}
              </strong>
            </div>
            <div className="rounded-xl border border-slate-200/80 bg-white p-3">
              <span className="block text-[11px] font-semibold text-slate-500">
                🎓 Educación e Institutos
              </span>
              <strong className="mt-0.5 block font-mono text-sm text-slate-900">
                Bs. {sem.educacion_bs}
              </strong>
            </div>
            <div className="rounded-xl border border-slate-200/80 bg-white p-3">
              <span className="block text-[11px] font-semibold text-slate-500">
                🏠 Vivienda Principal
              </span>
              <strong className="mt-0.5 block font-mono text-sm text-slate-900">
                Bs. {sem.vivienda_bs}
              </strong>
            </div>
          </div>
        </div>
      )}

      {sem && !sem.aplica_a_contribuyente && (
        <div className="rounded-2xl border border-slate-200 bg-slate-900 p-4 text-xs text-slate-200">
          <strong className="text-emerald-400">🏢 Régimen Persona Jurídica (Art. 27 y 52):</strong>{' '}
          {sem.mensaje}
        </div>
      )}

      {/* PASO 4: Ingresos, Retenciones ARC y Hoja de Liquidación Estimada */}
      <div className="grid gap-5 lg:grid-cols-12">
        <form
          onSubmit={handleSaveSubmit}
          className="space-y-3.5 rounded-2xl border border-slate-200 bg-white p-4 sm:p-5 shadow-xs lg:col-span-5"
        >
          <fieldset className="space-y-3">
            <legend className="w-full border-b border-slate-100 pb-2 text-sm font-extrabold text-slate-900">
              1. Ingresos, Retenciones ARC y UT ({anio})
            </legend>

            <div className="flex flex-col gap-1">
              <label htmlFor={ingresosId} className="text-xs font-bold text-slate-800">
                {isJuridica
                  ? 'Ingresos Brutos Facturados en el Año (Bs.) *'
                  : 'Ingresos Anuales: Sueldos + Honorarios (Bs.) *'}
              </label>
              <input
                id={ingresosId}
                type="text"
                inputMode="decimal"
                required
                value={ingresosBs}
                onChange={(e) => setIngresosBs(e.target.value)}
                className="rounded-xl border border-slate-300 px-3 py-2.5 font-mono text-slate-900"
              />
            </div>

            <div className="flex flex-col gap-1">
              <label htmlFor={arcId} className="text-xs font-bold text-slate-800">
                Retenciones de ISLR del Año — Planilla ARC (Bs.)
              </label>
              <input
                id={arcId}
                type="text"
                inputMode="decimal"
                value={retencionesArcBs}
                onChange={(e) => setRetencionesArcBs(e.target.value)}
                className="rounded-xl border border-slate-300 px-3 py-2.5 font-mono text-slate-900"
              />
            </div>

            <div className="grid grid-cols-2 gap-2.5">
              <div className="flex flex-col gap-1">
                <label htmlFor={utId} className="text-xs font-bold text-slate-800">
                  Valor UT SENIAT (Bs.) *
                </label>
                <input
                  id={utId}
                  type="text"
                  inputMode="decimal"
                  required
                  value={valorUtBs}
                  onChange={(e) => setValorUtBs(e.target.value)}
                  className="rounded-xl border border-slate-300 px-3 py-2.5 font-mono text-slate-900"
                />
              </div>

              {!isJuridica && (
                <div className="flex flex-col gap-1">
                  <label htmlFor={cargasId} className="text-xs font-bold text-slate-800">
                    Cargas Familiares
                  </label>
                  <input
                    id={cargasId}
                    type="number"
                    min={0}
                    max={20}
                    value={cargasFamiliares}
                    onChange={(e) =>
                      setCargasFamiliares(Math.max(0, Number.parseInt(e.target.value || '0', 10)))
                    }
                    className="rounded-xl border border-slate-300 px-3 py-2.5 font-mono text-slate-900"
                  />
                </div>
              )}
            </div>

            {!isJuridica && (
              <label
                htmlFor={chkIvaId}
                className="flex cursor-pointer items-start gap-2.5 rounded-xl border border-slate-200 bg-slate-50 p-3 text-xs text-slate-700"
              >
                <input
                  id={chkIvaId}
                  type="checkbox"
                  checked={incluirIva}
                  onChange={(e) => setIncluirIva(e.target.checked)}
                  className="mt-0.5 h-4 w-4 accent-emerald-600"
                />
                <span>
                  <strong>No soy contribuyente ordinario de IVA:</strong> incluir el IVA pagado
                  dentro de mis desgravámenes/gastos (excluyendo siempre IGTF 3%).
                </span>
              </label>
            )}
          </fieldset>

          <button
            type="submit"
            disabled={isSaving || isLoading}
            className="w-full rounded-xl bg-emerald-600 px-4 py-3 text-sm font-bold text-white shadow-xs hover:bg-emerald-700 disabled:opacity-60"
          >
            {isSaving ? 'Calculando...' : '🧮 Guardar y Recalcular ISLR'}
          </button>
        </form>

        {/* Hoja de Liquidación Estimada */}
        <div className="rounded-2xl border border-slate-200 bg-white p-4 sm:p-5 shadow-xs lg:col-span-7">
          {sim ? (
            <div className="space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-100 pb-2.5">
                <h3 className="text-sm font-extrabold text-slate-900">
                  2. Hoja de Trabajo Estimada — {sim.tarifa_aplicada}
                </h3>
                {Number(sim.igtf_no_deducible_excluido_bs) > 0 && (
                  <span className="rounded-full bg-amber-100 px-2.5 py-0.5 text-[11px] font-bold text-amber-950">
                    IGTF 3% excluido: Bs. {sim.igtf_no_deducible_excluido_bs}
                  </span>
                )}
              </div>

              <table className="w-full text-xs">
                <caption className="visually-hidden">
                  Cascada de determinación del Impuesto Sobre la Renta {sim.anio}
                </caption>
                <tbody className="divide-y divide-slate-100">
                  <tr>
                    <th scope="row" className="py-2 text-left font-medium text-slate-600">
                      (+) Ingresos Brutos Anuales
                    </th>
                    <td className="py-2 text-right font-mono font-semibold text-slate-900">
                      Bs. {sim.ingresos_brutos_bs}
                    </td>
                  </tr>
                  <tr>
                    <th scope="row" className="py-2 text-left font-medium text-slate-600">
                      (-) Costos y Gastos Operativos Facturados (Art. 27, sin IGTF)
                    </th>
                    <td className="py-2 text-right font-mono font-semibold text-emerald-700">
                      - Bs. {sim.costos_gastos_operativos_bs}
                    </td>
                  </tr>
                  <tr className="bg-slate-50/70">
                    <th scope="row" className="px-2 py-2 text-left font-bold text-slate-800">
                      (=) Enriquecimiento Neto
                    </th>
                    <td className="px-2 py-2 text-right font-mono font-bold text-slate-900">
                      Bs. {sim.enriquecimiento_neto_bs}
                    </td>
                  </tr>

                  {!isJuridica && (
                    <tr>
                      <th scope="row" className="py-2 text-left font-medium text-slate-600">
                        (-) Desgravamen Aplicado (
                        {sim.semaforo_desgravamen.opcion_recomendada === 'detallado_facturas'
                          ? 'Facturas Detalladas Art. 60'
                          : 'Único 774 UT'}
                        )
                      </th>
                      <td className="py-2 text-right font-mono font-semibold text-emerald-700">
                        - Bs. {sim.semaforo_desgravamen.desgravamen_aplicado_bs}
                      </td>
                    </tr>
                  )}

                  <tr className="bg-slate-50">
                    <th scope="row" className="px-2 py-2.5 text-left font-extrabold text-slate-900">
                      (=) Renta Neta Gravable
                    </th>
                    <td className="px-2 py-2.5 text-right font-mono font-extrabold text-slate-900">
                      Bs. {sim.renta_neta_gravable_bs}{' '}
                      <span className="block text-[11px] font-semibold text-slate-500">
                        ({sim.renta_neta_gravable_ut} UT)
                      </span>
                    </td>
                  </tr>

                  <tr>
                    <th scope="row" className="py-2 text-left font-medium text-slate-600">
                      Impuesto según Tramo ({sim.tramo_porcentaje}% − Sustraendo{' '}
                      {sim.sustraendo_ut} UT)
                    </th>
                    <td className="py-2 text-right font-mono font-semibold text-slate-800">
                      {sim.impuesto_tarifa_ut} UT
                    </td>
                  </tr>

                  {!isJuridica && (
                    <tr>
                      <th scope="row" className="py-2 text-left font-medium text-slate-600">
                        (-) Rebaja Personal (10 UT) + {sim.cargas_familiares} Carga(s) (
                        {sim.cargas_familiares * 10} UT)
                      </th>
                      <td className="py-2 text-right font-mono font-semibold text-emerald-700">
                        - {sim.rebaja_personal_y_cargas_ut} UT
                      </td>
                    </tr>
                  )}

                  <tr>
                    <th scope="row" className="py-2 text-left font-bold text-slate-800">
                      (=) Impuesto Determinado del Ejercicio ({sim.impuesto_determinado_ut} UT)
                    </th>
                    <td className="py-2 text-right font-mono font-bold text-slate-900">
                      Bs. {sim.impuesto_determinado_bs}
                    </td>
                  </tr>

                  <tr>
                    <th scope="row" className="py-2 text-left font-medium text-slate-600">
                      (-) Retenciones de ISLR Soportadas (ARC)
                    </th>
                    <td className="py-2 text-right font-mono font-semibold text-emerald-700">
                      - Bs. {sim.retenciones_arc_bs}
                    </td>
                  </tr>

                  {isJuridica && Number(sim.anticipos_islr_pagados_bs ?? '0') > 0 && (
                    <tr>
                      <th scope="row" className="py-2 text-left font-medium text-slate-600">
                        (-) Anticipos de ISLR Pagados en Cierres Mensuales/Quincenales
                      </th>
                      <td className="py-2 text-right font-mono font-semibold text-emerald-700">
                        - Bs. {sim.anticipos_islr_pagados_bs}
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>

              {Number(sim.credito_fiscal_a_favor_bs) > 0 ? (
                <div className="flex flex-wrap items-center justify-between gap-2 rounded-2xl border border-emerald-300 bg-emerald-50 p-4">
                  <div>
                    <span className="block text-xs font-bold text-emerald-950">
                      🎉 Excedente de Retenciones / Crédito Fiscal ISLR a tu Favor
                    </span>
                    <span className="text-[11px] text-emerald-800">
                      Tus retenciones ARC y anticipos cubren la totalidad del impuesto determinado.
                    </span>
                  </div>
                  <strong className="font-mono text-lg font-extrabold text-emerald-800">
                    + Bs. {sim.credito_fiscal_a_favor_bs}
                  </strong>
                </div>
              ) : (
                <div className="flex flex-wrap items-center justify-between gap-2 rounded-2xl bg-slate-900 p-4 text-white">
                  <div>
                    <span className="block text-xs font-bold text-slate-200">
                      ISLR Neto Estimado a Pagar ({sim.anio})
                    </span>
                    <span className="text-[11px] text-slate-400">
                      Estimación orientativa basada en tus facturas confirmadas en esta cajita.
                    </span>
                  </div>
                  <strong className="font-mono text-lg font-extrabold text-emerald-400">
                    Bs. {sim.islr_neto_a_pagar_bs}
                  </strong>
                </div>
              )}
            </div>
          ) : (
            <p className="py-10 text-center text-xs text-slate-500">
              Calculando hoja de trabajo ISLR...
            </p>
          )}
        </div>
      </div>
        </div>
      )}
    </section>
  );
}

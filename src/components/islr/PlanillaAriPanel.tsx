import { useCallback, useEffect, useId, useState, type FormEvent } from 'react';
import {
  fetchCalculoAri,
  getPlanillaAriExportUrl,
  updateCalculoAri
} from '../../services/apiClient';
import type { CalculoAriResponse } from '../../types/factura';

interface PlanillaAriPanelProps {
  anio: number;
}

const OPCIONES_MES_ARI = [
  { value: 1, label: 'Enero (Inicial)' },
  { value: 3, label: 'Marzo (Var. 1)' },
  { value: 6, label: 'Junio (Var. 2)' },
  { value: 9, label: 'Septiembre (Var. 3)' },
  { value: 12, label: 'Diciembre (Var. 4)' }
];

export function PlanillaAriPanel({ anio }: PlanillaAriPanelProps) {
  const empresaId = useId();
  const rifAgenteId = useId();
  const remEstId = useId();
  const utId = useId();
  const cargasId = useId();
  const excesoId = useId();
  const eduId = useId();
  const hcmId = useId();
  const medId = useId();
  const vivId = useId();
  const remPercId = useId();
  const impRetId = useId();

  const [ari, setAri] = useState<CalculoAriResponse | null>(null);
  const [isLoading, setIsLoading] = useState(false);
  const [isSaving, setIsSaving] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [savedNotice, setSavedNotice] = useState<string | null>(null);

  const [mesVariacion, setMesVariacion] = useState(1);
  const [empresaAgente, setEmpresaAgente] = useState('');
  const [rifAgente, setRifAgente] = useState('');
  const [remuneracionesEstBs, setRemuneracionesEstBs] = useState('0.00');
  const [usarDetallado, setUsarDetallado] = useState(false);
  const [estEducacionBs, setEstEducacionBs] = useState('0.00');
  const [estHcmBs, setEstHcmBs] = useState('0.00');
  const [estMedicosBs, setEstMedicosBs] = useState('0.00');
  const [estViviendaBs, setEstViviendaBs] = useState('0.00');
  const [cargasFamiliares, setCargasFamiliares] = useState(0);
  const [excesoAntBs, setExcesoAntBs] = useState('0.00');
  const [remPercibidasBs, setRemPercibidasBs] = useState('0.00');
  const [impRetenidoBs, setImpRetenidoBs] = useState('0.00');
  const [valorUtBs, setValorUtBs] = useState('9.00');

  const loadAri = useCallback(async () => {
    setIsLoading(true);
    setErrorMsg(null);
    try {
      const data = await fetchCalculoAri(anio);
      setAri(data);
      setMesVariacion(data.mes_variacion);
      setEmpresaAgente(data.empresa_agente_retencion);
      setRifAgente(data.rif_agente_retencion);
      setRemuneracionesEstBs(data.remuneraciones_estimadas_bs);
      setUsarDetallado(data.usar_desgravamen_detallado);
      setEstEducacionBs(data.est_educacion_bs);
      setEstHcmBs(data.est_hcm_seguros_bs);
      setEstMedicosBs(data.est_servicios_medicos_bs);
      setEstViviendaBs(data.est_vivienda_bs);
      setCargasFamiliares(data.cargas_familiares);
      setExcesoAntBs(data.impuestos_retenidos_exceso_ant_bs);
      setRemPercibidasBs(data.remuneraciones_percibidas_hasta_fecha_bs);
      setImpRetenidoBs(data.impuesto_retenido_hasta_fecha_bs);
      setValorUtBs(Number(data.valor_ut_bs).toFixed(2));
    } catch (err) {
      setErrorMsg(
        err instanceof Error ? err.message : 'No se pudo cargar la planilla AR-I.'
      );
    } finally {
      setIsLoading(false);
    }
  }, [anio]);

  useEffect(() => {
    void loadAri();
  }, [loadAri]);

  const handleCopyRealInvoicesToAri = () => {
    if (!ari) return;
    const t = ari.termometro_facturas;
    setUsarDetallado(true);
    setEstEducacionBs(t.educacion_real_bs);
    setEstHcmBs('0.00');
    setEstMedicosBs(t.salud_real_bs);
    setEstViviendaBs(t.vivienda_real_bs);
    setSavedNotice(
      '⚡ Montos rellenados con tus facturas reales confirmadas. Pulsa "Guardar y Calcular % AR-I" para aplicar.'
    );
  };

  const handleSubmit = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    setIsSaving(true);
    setErrorMsg(null);
    setSavedNotice(null);
    const cleanNum = (v: string) => v.replace(',', '.').trim() || '0.00';
    try {
      const updated = await updateCalculoAri(anio, {
        mes_variacion: mesVariacion,
        empresa_agente_retencion: empresaAgente.trim(),
        rif_agente_retencion: rifAgente.trim().toUpperCase(),
        remuneraciones_estimadas_bs: cleanNum(remuneracionesEstBs),
        usar_desgravamen_detallado: usarDetallado,
        est_educacion_bs: cleanNum(estEducacionBs),
        est_hcm_seguros_bs: cleanNum(estHcmBs),
        est_servicios_medicos_bs: cleanNum(estMedicosBs),
        est_vivienda_bs: cleanNum(estViviendaBs),
        cargas_familiares: Number.isFinite(cargasFamiliares) ? cargasFamiliares : 0,
        impuestos_retenidos_exceso_ant_bs: cleanNum(excesoAntBs),
        remuneraciones_percibidas_hasta_fecha_bs: cleanNum(remPercibidasBs),
        impuesto_retenido_hasta_fecha_bs: cleanNum(impRetenidoBs),
        valor_ut_bs: cleanNum(valorUtBs)
      });
      setAri(updated);
      setSavedNotice(
        `✓ Planilla AR-I (${updated.etiqueta_presentacion}) guardada: ${updated.porcentaje_retencion_ari}% de retención.`
      );
    } catch (err) {
      setErrorMsg(
        err instanceof Error ? err.message : 'No se pudo calcular la planilla AR-I.'
      );
    } finally {
      setIsSaving(false);
    }
  };

  const term = ari?.termometro_facturas;
  const isVariationSelected = mesVariacion !== 1;

  return (
    <div className="space-y-4">
      {/* Termómetro en Vivo: Estimación AR-I vs Facturas Reales Confirmadas */}
      {term && (
        <div
          className={`rounded-2xl border-2 p-4 shadow-xs ${
            term.estado === 'superavit_facturas'
              ? 'border-emerald-400 bg-emerald-50/70'
              : term.estado === 'deficit_facturas'
                ? 'border-amber-400 bg-amber-50/70'
                : 'border-sky-300 bg-sky-50/50'
          }`}
        >
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div className="max-w-2xl">
              <span
                className={`inline-block rounded-full px-2.5 py-0.5 text-[11px] font-bold text-white ${
                  term.estado === 'superavit_facturas'
                    ? 'bg-emerald-700'
                    : term.estado === 'deficit_facturas'
                      ? 'bg-amber-700'
                      : 'bg-sky-700'
                }`}
              >
                {term.estado === 'superavit_facturas'
                  ? '🟢 Superávit de Facturas Reales (Puedes bajar tu % AR-I)'
                  : term.estado === 'deficit_facturas'
                    ? '⚠️ Déficit Preventivo de Facturas frente a tu AR-I'
                    : '🔵 AR-I protegido con Desgravamen Único (774 UT)'}
              </span>
              <h3 className="mt-1.5 text-sm font-extrabold text-slate-900">
                Termómetro AR-I vs. Facturas Reales en tu Cajita
              </h3>
              <p className="mt-1 text-xs text-slate-700">{term.mensaje}</p>
            </div>

            <div className="flex flex-wrap items-center gap-2">
              {Number(term.facturas_reales_confirmadas_bs) > 0 && (
                <button
                  type="button"
                  onClick={handleCopyRealInvoicesToAri}
                  className="rounded-xl border border-slate-300 bg-white px-3 py-2 text-xs font-bold text-slate-800 hover:bg-slate-100"
                >
                  ⚡ Usar mis facturas reales (Bs. {term.facturas_reales_confirmadas_bs})
                </button>
              )}
              <a
                href={getPlanillaAriExportUrl(anio)}
                download
                className="inline-flex min-h-10 items-center gap-1.5 rounded-xl bg-emerald-600 px-3.5 py-2 text-xs font-bold text-white shadow-xs hover:bg-emerald-700"
              >
                📗 Descargar Planilla AR-I (.xlsx RRHH)
              </a>
            </div>
          </div>
        </div>
      )}

      {errorMsg && (
        <div
          role="alert"
          className="rounded-xl border border-red-300 bg-red-50 p-3 text-xs font-semibold text-red-900"
        >
          {errorMsg}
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

      <div className="grid gap-5 lg:grid-cols-12">
        <form
          onSubmit={handleSubmit}
          className="space-y-3.5 rounded-2xl border border-slate-200 bg-white p-4 sm:p-5 shadow-xs lg:col-span-6"
        >
          <fieldset className="space-y-2.5">
            <legend className="w-full border-b border-slate-100 pb-1.5 text-sm font-extrabold text-slate-900">
              1. Corte de Presentación y Patrono (Decreto 1.808)
            </legend>

            <div className="flex flex-wrap gap-1.5">
              {OPCIONES_MES_ARI.map((opt) => (
                <button
                  key={opt.value}
                  type="button"
                  aria-pressed={mesVariacion === opt.value}
                  onClick={() => setMesVariacion(opt.value)}
                  className={`min-h-8 rounded-lg border px-2.5 py-1 text-xs font-bold transition ${
                    mesVariacion === opt.value
                      ? 'border-slate-900 bg-slate-900 text-white'
                      : 'border-slate-300 bg-white text-slate-700 hover:bg-slate-50'
                  }`}
                >
                  {opt.label}
                </button>
              ))}
            </div>

            <div className="grid gap-2.5 sm:grid-cols-12">
              <div className="sm:col-span-7 flex flex-col gap-1">
                <label htmlFor={empresaId} className="text-xs font-bold text-slate-800">
                  Empresa / Patrono (Agente de Retención)
                </label>
                <input
                  id={empresaId}
                  type="text"
                  value={empresaAgente}
                  onChange={(e) => setEmpresaAgente(e.target.value)}
                  placeholder="Nombre de la empresa empleadora"
                  className="rounded-xl border border-slate-300 px-3 py-2 text-sm text-slate-900"
                />
              </div>
              <div className="sm:col-span-5 flex flex-col gap-1">
                <label htmlFor={rifAgenteId} className="text-xs font-bold text-slate-800">
                  RIF Patrono
                </label>
                <input
                  id={rifAgenteId}
                  type="text"
                  value={rifAgente}
                  onChange={(e) => setRifAgente(e.target.value)}
                  placeholder="Ej: J-00000000-0"
                  className="rounded-xl border border-slate-300 px-3 py-2 font-mono text-sm text-slate-900"
                />
              </div>
            </div>

            <div className="grid gap-2.5 sm:grid-cols-12">
              <div className="sm:col-span-6 flex flex-col gap-1">
                <label htmlFor={remEstId} className="text-xs font-bold text-slate-800">
                  Remuneraciones Anuales Est. (Bs.) *
                </label>
                <input
                  id={remEstId}
                  type="text"
                  inputMode="decimal"
                  required
                  value={remuneracionesEstBs}
                  onChange={(e) => setRemuneracionesEstBs(e.target.value)}
                  className="rounded-xl border border-slate-300 px-3 py-2 font-mono text-sm text-slate-900"
                />
              </div>
              <div className="sm:col-span-3 flex flex-col gap-1">
                <label htmlFor={utId} className="text-xs font-bold text-slate-800">
                  UT (Bs.) *
                </label>
                <input
                  id={utId}
                  type="text"
                  inputMode="decimal"
                  required
                  value={valorUtBs}
                  onChange={(e) => setValorUtBs(e.target.value)}
                  className="rounded-xl border border-slate-300 px-2.5 py-2 font-mono text-sm text-slate-900"
                />
              </div>
              <div className="sm:col-span-3 flex flex-col gap-1">
                <label htmlFor={cargasId} className="text-xs font-bold text-slate-800">
                  Cargas Fam.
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
                  className="rounded-xl border border-slate-300 px-2.5 py-2 font-mono text-sm text-slate-900"
                />
              </div>
            </div>
          </fieldset>

          <fieldset className="space-y-2.5 rounded-xl border border-slate-200 bg-slate-50 p-3">
            <legend className="px-1 text-xs font-bold text-slate-800">
              2. Tipo de Desgravamen Estimado en el AR-I
            </legend>
            <div className="grid grid-cols-2 gap-2">
              <button
                type="button"
                aria-pressed={!usarDetallado}
                onClick={() => setUsarDetallado(false)}
                className={`rounded-xl border px-3 py-2 text-xs font-bold transition ${
                  !usarDetallado
                    ? 'border-slate-900 bg-slate-900 text-white'
                    : 'border-slate-300 bg-white text-slate-700'
                }`}
              >
                Desgravamen Único (774 UT)
              </button>
              <button
                type="button"
                aria-pressed={usarDetallado}
                onClick={() => setUsarDetallado(true)}
                className={`rounded-xl border px-3 py-2 text-xs font-bold transition ${
                  usarDetallado
                    ? 'border-slate-900 bg-slate-900 text-white'
                    : 'border-slate-300 bg-white text-slate-700'
                }`}
              >
                Detallado (Art. 60)
              </button>
            </div>

            {usarDetallado && (
              <div className="grid gap-2 sm:grid-cols-2 pt-1">
                <div className="flex flex-col gap-1">
                  <label htmlFor={eduId} className="text-[11px] font-bold text-slate-700">
                    🎓 Educación / Institutos (Bs.)
                  </label>
                  <input
                    id={eduId}
                    type="text"
                    inputMode="decimal"
                    value={estEducacionBs}
                    onChange={(e) => setEstEducacionBs(e.target.value)}
                    className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 font-mono text-xs text-slate-900"
                  />
                </div>
                <div className="flex flex-col gap-1">
                  <label htmlFor={hcmId} className="text-[11px] font-bold text-slate-700">
                    🛡️ Primas Seguros HCM (Bs.)
                  </label>
                  <input
                    id={hcmId}
                    type="text"
                    inputMode="decimal"
                    value={estHcmBs}
                    onChange={(e) => setEstHcmBs(e.target.value)}
                    className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 font-mono text-xs text-slate-900"
                  />
                </div>
                <div className="flex flex-col gap-1">
                  <label htmlFor={medId} className="text-[11px] font-bold text-slate-700">
                    🏥 Médicos / Odontología (Bs.)
                  </label>
                  <input
                    id={medId}
                    type="text"
                    inputMode="decimal"
                    value={estMedicosBs}
                    onChange={(e) => setEstMedicosBs(e.target.value)}
                    className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 font-mono text-xs text-slate-900"
                  />
                </div>
                <div className="flex flex-col gap-1">
                  <label htmlFor={vivId} className="text-[11px] font-bold text-slate-700">
                    🏠 Vivienda Principal (Bs.)
                  </label>
                  <input
                    id={vivId}
                    type="text"
                    inputMode="decimal"
                    value={estViviendaBs}
                    onChange={(e) => setEstViviendaBs(e.target.value)}
                    className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 font-mono text-xs text-slate-900"
                  />
                </div>
              </div>
            )}
          </fieldset>

          {isVariationSelected && (
            <fieldset className="space-y-2 rounded-xl border border-amber-300 bg-amber-50/60 p-3">
              <legend className="px-1 text-xs font-bold text-amber-950">
                3. Acumulado Retenido antes de la Variación (Art. 7 Decreto 1.808)
              </legend>
              <div className="grid gap-2 sm:grid-cols-2">
                <div className="flex flex-col gap-1">
                  <label htmlFor={remPercId} className="text-[11px] font-bold text-amber-950">
                    Sueldos ya percibidos en el año (Bs.)
                  </label>
                  <input
                    id={remPercId}
                    type="text"
                    inputMode="decimal"
                    value={remPercibidasBs}
                    onChange={(e) => setRemPercibidasBs(e.target.value)}
                    className="rounded-lg border border-amber-400 bg-white px-2.5 py-1.5 font-mono text-xs text-slate-900"
                  />
                </div>
                <div className="flex flex-col gap-1">
                  <label htmlFor={impRetId} className="text-[11px] font-bold text-amber-950">
                    ISLR ya retenido hasta hoy (Bs.)
                  </label>
                  <input
                    id={impRetId}
                    type="text"
                    inputMode="decimal"
                    value={impRetenidoBs}
                    onChange={(e) => setImpRetenidoBs(e.target.value)}
                    className="rounded-lg border border-amber-400 bg-white px-2.5 py-1.5 font-mono text-xs text-slate-900"
                  />
                </div>
              </div>
            </fieldset>
          )}

          <div className="flex flex-col gap-1">
            <label htmlFor={excesoId} className="text-xs font-semibold text-slate-700">
              Retenciones en Exceso de Años Anteriores (Bs., opcional)
            </label>
            <input
              id={excesoId}
              type="text"
              inputMode="decimal"
              value={excesoAntBs}
              onChange={(e) => setExcesoAntBs(e.target.value)}
              className="rounded-xl border border-slate-300 px-3 py-2 font-mono text-sm text-slate-900"
            />
          </div>

          <button
            type="submit"
            disabled={isSaving || isLoading}
            className="w-full rounded-xl bg-emerald-600 px-4 py-3 text-sm font-bold text-white shadow-xs hover:bg-emerald-700 disabled:opacity-60"
          >
            {isSaving ? 'Calculando AR-I...' : '📑 Guardar y Calcular % Retención AR-I'}
          </button>
        </form>

        <div className="rounded-2xl border border-slate-200 bg-white p-4 sm:p-5 shadow-xs lg:col-span-6">
          {ari ? (
            <div className="space-y-4">
              <div className="rounded-2xl bg-slate-900 p-4 text-white">
                <span className="text-[11px] font-semibold uppercase tracking-wide text-emerald-400">
                  {ari.etiqueta_presentacion}
                </span>
                <div className="mt-1 flex flex-wrap items-baseline justify-between gap-2">
                  <span className="text-sm font-bold text-slate-200">
                    Porcentaje Oficial de Retención AR-I:
                  </span>
                  <strong className="font-mono text-3xl font-extrabold text-emerald-400">
                    {ari.porcentaje_retencion_ari}%
                  </strong>
                </div>
                <p className="mt-1 text-xs text-slate-300">
                  {ari.supera_1000_ut
                    ? `Retención mensual referencial en nómina: Bs. ${ari.retencion_mensual_estimada_bs}`
                    : 'Remuneración estimada menor o igual a 1.000 UT: 0.00% (no sujeto a retención Decreto 1.808).'}
                </p>
              </div>

              <table className="w-full text-xs">
                <caption className="visually-hidden">
                  Resumen de casillas oficiales del formulario AR-I {ari.anio}
                </caption>
                <tbody className="divide-y divide-slate-100">
                  <tr>
                    <th scope="row" className="py-2 text-left font-medium text-slate-600">
                      A. Remuneraciones Anuales Estimadas
                    </th>
                    <td className="py-2 text-right font-mono font-semibold text-slate-900">
                      Bs. {ari.remuneraciones_estimadas_bs} ({ari.remuneraciones_estimadas_ut} UT)
                    </td>
                  </tr>
                  <tr>
                    <th scope="row" className="py-2 text-left font-medium text-slate-600">
                      B. Desgravamen Estimado ({ari.usar_desgravamen_detallado ? 'Detallado' : 'Único 774 UT'})
                    </th>
                    <td className="py-2 text-right font-mono font-semibold text-emerald-700">
                      - Bs. {ari.desgravamen_estimado_bs} ({ari.desgravamen_estimado_ut} UT)
                    </td>
                  </tr>
                  <tr className="bg-slate-50">
                    <th scope="row" className="px-2 py-2 text-left font-bold text-slate-800">
                      C. Enriquecimiento Gravable Estimado
                    </th>
                    <td className="px-2 py-2 text-right font-mono font-bold text-slate-900">
                      {ari.enriquecimiento_gravable_ut} UT
                    </td>
                  </tr>
                  <tr>
                    <th scope="row" className="py-2 text-left font-medium text-slate-600">
                      D. Impuesto Tarifa N° 1 ({ari.tramo_porcentaje}% − {ari.sustraendo_ut} UT)
                    </th>
                    <td className="py-2 text-right font-mono text-slate-800">
                      {ari.impuesto_segun_tarifa_ut} UT
                    </td>
                  </tr>
                  <tr>
                    <th scope="row" className="py-2 text-left font-medium text-slate-600">
                      E. Rebaja Personal + {ari.cargas_familiares} Carga(s) + Exceso Ant.
                    </th>
                    <td className="py-2 text-right font-mono font-semibold text-emerald-700">
                      - {(
                        Number(ari.rebaja_personal_y_cargas_ut) +
                        Number(ari.rebaja_exceso_anos_ant_ut)
                      ).toFixed(2)}{' '}
                      UT
                    </td>
                  </tr>
                  <tr className="bg-slate-50">
                    <th scope="row" className="px-2 py-2.5 text-left font-extrabold text-slate-900">
                      G. Impuesto Estimado del Año a Retener
                    </th>
                    <td className="px-2 py-2.5 text-right font-mono font-extrabold text-slate-900">
                      Bs. {ari.impuesto_estimado_anual_bs} ({ari.impuesto_estimado_anual_ut} UT)
                    </td>
                  </tr>
                </tbody>
              </table>
            </div>
          ) : (
            <p className="py-10 text-center text-xs text-slate-500">
              Cargando calculadora AR-I...
            </p>
          )}
        </div>
      </div>
    </div>
  );
}

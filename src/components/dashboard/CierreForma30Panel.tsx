import { useCallback, useEffect, useId, useState, type FormEvent } from 'react';
import {
  fetchCierreIvaPeriodo,
  getCierreIvaExportUrl,
  updateCierreIvaPeriodo
} from '../../services/apiClient';
import type { CierreIvaPeriodoResponse } from '../../types/factura';

interface CierreForma30PanelProps {
  anio: number;
  mes: number;
  quincena: number;
  onChangeQuincena: (q: number) => void;
}

export function CierreForma30Panel({
  anio,
  mes,
  quincena,
  onChangeQuincena
}: CierreForma30PanelProps) {
  const debitoId = useId();
  const excedenteId = useId();
  const retIvaId = useId();
  const ingresosId = useId();
  const pctAntId = useId();
  const retIslrId = useId();

  const [cierre, setCierre] = useState<CierreIvaPeriodoResponse | null>(null);
  const [isLoading, setIsLoading] = useState(false);
  const [isSaving, setIsSaving] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [savedNotice, setSavedNotice] = useState<string | null>(null);

  const [debitoVentasBs, setDebitoVentasBs] = useState('0.00');
  const [excedenteAntBs, setExcedenteAntBs] = useState('0.00');
  const [retencionesIvaBs, setRetencionesIvaBs] = useState('0.00');
  const [ingresosPeriodoBs, setIngresosPeriodoBs] = useState('0.00');
  const [pctAnticipoIslr, setPctAnticipoIslr] = useState('1.00');
  const [retencionesIslrTercerosBs, setRetencionesIslrTercerosBs] = useState('0.00');

  const loadCierre = useCallback(async () => {
    setIsLoading(true);
    setErrorMsg(null);
    try {
      const data = await fetchCierreIvaPeriodo({ anio, mes, quincena });
      setCierre(data);
      setDebitoVentasBs(data.debito_fiscal_ventas_bs);
      setExcedenteAntBs(data.excedente_periodo_ant_bs);
      setRetencionesIvaBs(data.retenciones_iva_recibidas_bs);
      setIngresosPeriodoBs(data.ingresos_brutos_periodo_bs);
      setPctAnticipoIslr(data.porcentaje_anticipo_islr);
      setRetencionesIslrTercerosBs(data.retenciones_islr_terceros_bs);
    } catch (err) {
      setErrorMsg(
        err instanceof Error ? err.message : 'No se pudo cargar el cierre fiscal del período.'
      );
    } finally {
      setIsLoading(false);
    }
  }, [anio, mes, quincena]);

  useEffect(() => {
    void loadCierre();
  }, [loadCierre]);

  const handleSubmit = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    setIsSaving(true);
    setErrorMsg(null);
    setSavedNotice(null);
    try {
      const updated = await updateCierreIvaPeriodo(anio, mes, {
        quincena,
        debito_fiscal_ventas_bs: debitoVentasBs.replace(',', '.').trim() || '0.00',
        excedente_periodo_ant_bs: excedenteAntBs.replace(',', '.').trim() || '0.00',
        retenciones_iva_recibidas_bs: retencionesIvaBs.replace(',', '.').trim() || '0.00',
        ingresos_brutos_periodo_bs: ingresosPeriodoBs.replace(',', '.').trim() || '0.00',
        porcentaje_anticipo_islr: pctAnticipoIslr.replace(',', '.').trim() || '1.00',
        retenciones_islr_terceros_bs: retencionesIslrTercerosBs.replace(',', '.').trim() || '0.00'
      });
      setCierre(updated);
      setSavedNotice(
        '✓ Cierre Forma 30 guardado. Los anticipos de ISLR del período ya se reflejan en tu pestaña 4. ISLR anual.'
      );
    } catch (err) {
      setErrorMsg(
        err instanceof Error ? err.message : 'No se pudo guardar el cierre del período.'
      );
    } finally {
      setIsSaving(false);
    }
  };

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-slate-200 bg-white p-4 shadow-xs">
        <div>
          <h3 className="text-base font-extrabold text-slate-900">
            🏢 Pre-liquidación Forma 30 IVA + Anticipos y Retenciones
          </h3>
          <p className="text-xs text-slate-500">
            {cierre
              ? `${cierre.etiqueta_periodo} • ${cierre.cantidad_facturas_confirmadas} compras confirmadas`
              : 'Cargando período...'}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <div className="inline-flex rounded-xl border border-slate-200 bg-slate-50 p-1">
            {[
              { q: 0, label: 'Mes Completo' },
              { q: 1, label: '1ra Quincena (1-15)' },
              { q: 2, label: '2da Quincena (16-Fin)' }
            ].map((opt) => (
              <button
                key={opt.q}
                type="button"
                aria-pressed={quincena === opt.q}
                onClick={() => onChangeQuincena(opt.q)}
                className={`min-h-8 rounded-lg px-2.5 py-1 text-xs font-bold transition ${
                  quincena === opt.q
                    ? 'bg-slate-900 text-white'
                    : 'text-slate-600 hover:bg-slate-200/60'
                }`}
              >
                {opt.label}
              </button>
            ))}
          </div>

          <a
            href={getCierreIvaExportUrl({ anio, mes, quincena })}
            download
            className="inline-flex min-h-10 items-center gap-1.5 rounded-xl bg-emerald-600 px-3.5 py-2 text-xs font-bold text-white shadow-xs hover:bg-emerald-700"
          >
            📗 Exportar Cierre Forma 30 (.xlsx)
          </a>
        </div>
      </div>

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
          className="space-y-3 rounded-2xl border border-slate-200 bg-white p-4 sm:p-5 shadow-xs lg:col-span-5"
        >
          <fieldset className="space-y-2.5">
            <legend className="w-full border-b border-slate-100 pb-1.5 text-sm font-extrabold text-slate-900">
              Datos de Ventas, Retenciones y Anticipo
            </legend>

            <div className="flex flex-col gap-1">
              <label htmlFor={debitoId} className="text-xs font-bold text-slate-800">
                (+) Débito Fiscal IVA de Ventas del Período (Bs.)
              </label>
              <input
                id={debitoId}
                type="text"
                inputMode="decimal"
                value={debitoVentasBs}
                onChange={(e) => setDebitoVentasBs(e.target.value)}
                className="rounded-xl border border-slate-300 px-3 py-2 font-mono text-sm text-slate-900"
              />
            </div>

            <div className="flex flex-col gap-1">
              <label htmlFor={excedenteId} className="text-xs font-bold text-slate-800">
                (-) Excedente Crédito Fiscal Período Anterior (Bs.)
              </label>
              <input
                id={excedenteId}
                type="text"
                inputMode="decimal"
                value={excedenteAntBs}
                onChange={(e) => setExcedenteAntBs(e.target.value)}
                className="rounded-xl border border-slate-300 px-3 py-2 font-mono text-sm text-slate-900"
              />
            </div>

            <div className="flex flex-col gap-1">
              <label htmlFor={retIvaId} className="text-xs font-bold text-slate-800">
                (-) Retenciones de IVA Recibidas de Clientes (75%/100% Bs.)
              </label>
              <input
                id={retIvaId}
                type="text"
                inputMode="decimal"
                value={retencionesIvaBs}
                onChange={(e) => setRetencionesIvaBs(e.target.value)}
                className="rounded-xl border border-slate-300 px-3 py-2 font-mono text-sm text-slate-900"
              />
            </div>

            <div className="grid grid-cols-12 gap-2 pt-1">
              <div className="col-span-8 flex flex-col gap-1">
                <label htmlFor={ingresosId} className="text-xs font-bold text-slate-800">
                  Ingresos Brutos Período (Bs.)
                </label>
                <input
                  id={ingresosId}
                  type="text"
                  inputMode="decimal"
                  value={ingresosPeriodoBs}
                  onChange={(e) => setIngresosPeriodoBs(e.target.value)}
                  className="rounded-xl border border-slate-300 px-3 py-2 font-mono text-sm text-slate-900"
                />
              </div>

              <div className="col-span-4 flex flex-col gap-1">
                <label htmlFor={pctAntId} className="text-xs font-bold text-slate-800">
                  % Antic. ISLR
                </label>
                <input
                  id={pctAntId}
                  type="text"
                  inputMode="decimal"
                  value={pctAnticipoIslr}
                  onChange={(e) => setPctAnticipoIslr(e.target.value)}
                  className="rounded-xl border border-slate-300 px-2.5 py-2 font-mono text-sm text-slate-900"
                />
              </div>
            </div>

            <div className="flex flex-col gap-1">
              <label htmlFor={retIslrId} className="text-xs font-bold text-slate-800">
                Retenciones ISLR Practicadas a Proveedores (Decreto 1.808 Bs.)
              </label>
              <input
                id={retIslrId}
                type="text"
                inputMode="decimal"
                value={retencionesIslrTercerosBs}
                onChange={(e) => setRetencionesIslrTercerosBs(e.target.value)}
                className="rounded-xl border border-slate-300 px-3 py-2 font-mono text-sm text-slate-900"
              />
            </div>
          </fieldset>

          <button
            type="submit"
            disabled={isSaving || isLoading}
            className="w-full rounded-xl bg-slate-900 px-4 py-2.5 text-xs font-bold text-white hover:bg-slate-800 disabled:opacity-60"
          >
            {isSaving ? 'Guardando cierre...' : '💾 Guardar y Recalcular Cierre del Período'}
          </button>
        </form>

        <div className="rounded-2xl border border-slate-200 bg-white p-4 sm:p-5 shadow-xs lg:col-span-7">
          {cierre ? (
            <div className="space-y-3.5">
              <h4 className="border-b border-slate-100 pb-2 text-sm font-extrabold text-slate-900">
                Borrador Conciliado — {cierre.etiqueta_periodo}
              </h4>

              <table className="w-full text-xs">
                <caption className="visually-hidden">
                  Pre-liquidación Forma 30 y flujo de caja tributario del período
                </caption>
                <tbody className="divide-y divide-slate-100">
                  <tr>
                    <th scope="row" className="py-2 text-left font-medium text-slate-600">
                      Compras Exentas / Base Imponible Confirmada
                    </th>
                    <td className="py-2 text-right font-mono text-slate-700">
                      Exento: Bs. {cierre.compras_exentas_bs} • Base: Bs.{' '}
                      {cierre.compras_base_imponible_bs}
                    </td>
                  </tr>
                  <tr>
                    <th scope="row" className="py-2 text-left font-medium text-slate-600">
                      (+) Débito Fiscal de Ventas
                    </th>
                    <td className="py-2 text-right font-mono font-semibold text-slate-900">
                      Bs. {cierre.debito_fiscal_ventas_bs}
                    </td>
                  </tr>
                  <tr>
                    <th scope="row" className="py-2 text-left font-medium text-slate-600">
                      (-) Crédito Fiscal Libro de Compras Confirmado
                    </th>
                    <td className="py-2 text-right font-mono font-semibold text-emerald-700">
                      - Bs. {cierre.credito_fiscal_compras_bs}
                    </td>
                  </tr>
                  <tr>
                    <th scope="row" className="py-2 text-left font-medium text-slate-600">
                      (-) Excedente Crédito Fiscal Anterior
                    </th>
                    <td className="py-2 text-right font-mono font-semibold text-emerald-700">
                      - Bs. {cierre.excedente_periodo_ant_bs}
                    </td>
                  </tr>
                  <tr>
                    <th scope="row" className="py-2 text-left font-medium text-slate-600">
                      (-) Retenciones de IVA Soportadas
                    </th>
                    <td className="py-2 text-right font-mono font-semibold text-emerald-700">
                      - Bs. {cierre.retenciones_iva_recibidas_bs}
                    </td>
                  </tr>
                  <tr className="bg-slate-50">
                    <th scope="row" className="px-2 py-2.5 text-left font-extrabold text-slate-900">
                      (=) Cuota de IVA Neto a Pagar (Forma 30)
                    </th>
                    <td className="px-2 py-2.5 text-right font-mono text-sm font-extrabold text-slate-900">
                      Bs. {cierre.cuota_iva_a_pagar_bs}
                    </td>
                  </tr>
                  {(Number(cierre.excedente_credito_siguiente_bs) > 0 ||
                    Number(cierre.excedente_retenciones_siguiente_bs) > 0) && (
                    <tr>
                      <th scope="row" className="py-2 text-left font-medium text-emerald-800">
                        Excedentes Trasladables al Próximo Período
                      </th>
                      <td className="py-2 text-right font-mono font-semibold text-emerald-800">
                        Créd: Bs. {cierre.excedente_credito_siguiente_bs} • Ret: Bs.{' '}
                        {cierre.excedente_retenciones_siguiente_bs}
                      </td>
                    </tr>
                  )}
                  <tr>
                    <th scope="row" className="py-2 text-left font-medium text-slate-600">
                      (+) Anticipo de ISLR ({cierre.porcentaje_anticipo_islr}% sobre ingresos)
                    </th>
                    <td className="py-2 text-right font-mono font-semibold text-slate-900">
                      Bs. {cierre.anticipo_islr_estimado_bs}
                    </td>
                  </tr>
                  <tr>
                    <th scope="row" className="py-2 text-left font-medium text-slate-600">
                      (+) Retenciones ISLR a Proveedores a Enterar (Decreto 1.808)
                    </th>
                    <td className="py-2 text-right font-mono font-semibold text-slate-900">
                      Bs. {cierre.retenciones_islr_terceros_bs}
                    </td>
                  </tr>
                </tbody>
              </table>

              <div className="flex flex-wrap items-center justify-between gap-2 rounded-2xl bg-slate-900 p-4 text-white">
                <div>
                  <span className="block text-xs font-bold text-slate-200">
                    Total Desembolso Tributario Estimado del Período
                  </span>
                  <span className="text-[11px] text-slate-400">
                    IVA Neto + Anticipo ISLR + Enteramiento de Retenciones
                  </span>
                </div>
                <strong className="font-mono text-lg font-extrabold text-emerald-400">
                  Bs. {cierre.total_tesoreria_periodo_bs}
                </strong>
              </div>
            </div>
          ) : (
            <p className="py-8 text-center text-xs text-slate-500">
              Calculando conciliación Forma 30...
            </p>
          )}
        </div>
      </div>
    </div>
  );
}

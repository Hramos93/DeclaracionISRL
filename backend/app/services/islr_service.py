from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Optional

from app.db.repository import FactuVERepository
from app.schemas.factura import (
    EstadoFactura,
    FacturaGuardada,
    RubroGasto,
    SemaforoDesgravamenIslr,
    SimulacionIslrAnualResponse,
    TipoAlicuotaItem,
    TipoDocumentoFiscal,
    quantize_money,
)

DESGRAVAMEN_UNICO_UT = Decimal("774.00")

# Art. 50 Ley de ISLR — Tarifa N° 1 (Personas Naturales Residentes)
# (tope_ut_inclusive_o_None, porcentaje_decimal, sustraendo_ut)
TARIFA_1_TRAMOS: tuple[tuple[Optional[Decimal], Decimal, Decimal], ...] = (
    (Decimal("1000"), Decimal("0.06"), Decimal("0")),
    (Decimal("1500"), Decimal("0.09"), Decimal("30")),
    (Decimal("2000"), Decimal("0.12"), Decimal("75")),
    (Decimal("2500"), Decimal("0.16"), Decimal("155")),
    (Decimal("3000"), Decimal("0.20"), Decimal("255")),
    (Decimal("4000"), Decimal("0.24"), Decimal("375")),
    (Decimal("6000"), Decimal("0.29"), Decimal("575")),
    (None, Decimal("0.34"), Decimal("875")),
)

# Art. 52 Ley de ISLR — Tarifa N° 2 (Personas Jurídicas / Sociedades)
TARIFA_2_TRAMOS: tuple[tuple[Optional[Decimal], Decimal, Decimal], ...] = (
    (Decimal("2000"), Decimal("0.15"), Decimal("0")),
    (Decimal("3000"), Decimal("0.22"), Decimal("140")),
    (None, Decimal("0.34"), Decimal("500")),
)


def _quantize_ut(val: Decimal) -> Decimal:
    return val.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _doc_sign(f: FacturaGuardada) -> Decimal:
    return Decimal("-1") if f.tipo_documento == TipoDocumentoFiscal.NOTA_CREDITO else Decimal("1")


def _invoice_computable_amount(f: FacturaGuardada, *, include_iva: bool) -> Decimal:
    """
    Calcula el monto computable para ISLR de una factura confirmada,
    excluyendo SIEMPRE el IGTF 3% (no deducible por Ley de IGTF).
    """
    if include_iva:
        return f.total_bs
    return quantize_money(f.monto_exento + f.base_imponible_16 + f.base_imponible_8)


def _evaluate_tarifa(
    gravable_ut: Decimal,
    tramos: tuple[tuple[Optional[Decimal], Decimal, Decimal], ...],
) -> tuple[Decimal, Decimal, Decimal]:
    """Retorna (porcentaje_100, sustraendo_ut, impuesto_ut)."""
    if gravable_ut <= Decimal("0"):
        first_rate = tramos[0][1] * Decimal("100")
        return first_rate, Decimal("0.00"), Decimal("0.00")

    for max_ut, rate, sustraendo in tramos:
        if max_ut is None or gravable_ut <= max_ut:
            tax_ut = max(Decimal("0.00"), (gravable_ut * rate) - sustraendo)
            return (
                (rate * Decimal("100")).quantize(Decimal("0.01")),
                _quantize_ut(sustraendo),
                _quantize_ut(tax_ut),
            )

    last_rate, last_sust = tramos[-1][1], tramos[-1][2]
    tax_ut = max(Decimal("0.00"), (gravable_ut * last_rate) - last_sust)
    return (
        (last_rate * Decimal("100")).quantize(Decimal("0.01")),
        _quantize_ut(last_sust),
        _quantize_ut(tax_ut),
    )


def build_annual_islr_simulation(
    *,
    repo: FactuVERepository,
    owner_id: str,
    anio: int,
) -> SimulacionIslrAnualResponse:
    identity: Optional[dict[str, Any]] = repo.get_owner_identity(owner_id)
    tipo_doc = str(identity["tipo_documento"]).upper() if identity else "V"
    is_juridica = tipo_doc in ("J", "G")
    nombre_contrib = (
        str(identity["nombre_completo"]) if identity else "Contribuyente Local"
    )
    rif_contrib = str(identity["rif_fiscal"]) if identity else "V-00000000-0"

    perfil = repo.get_perfil_islr_anual(
        owner_id, anio, default_incluir_iva=(not is_juridica)
    )
    valor_ut = Decimal(str(perfil["valor_ut_bs"]))
    ingresos_bs = quantize_money(Decimal(str(perfil["ingresos_brutos_bs"])))
    retenciones_bs = quantize_money(Decimal(str(perfil["retenciones_arc_bs"])))
    cargas = int(perfil["cargas_familiares"])
    incluir_iva = False if is_juridica else bool(perfil["incluir_iva_en_desgravamen"])

    confirmadas = repo.list_facturas(
        owner_id=owner_id, anio=anio, estado=EstadoFactura.CONFIRMADA
    )

    salud_bs = Decimal("0.00")
    educacion_bs = Decimal("0.00")
    vivienda_bs = Decimal("0.00")
    operativo_bs = Decimal("0.00")
    iva_info_bs = Decimal("0.00")
    igtf_excluido_bs = Decimal("0.00")

    for f in confirmadas:
        sign = _doc_sign(f)
        iva_info_bs += f.iva_deducible_bs * sign
        igtf_excluido_bs += f.igtf_3_bs * sign

        if is_juridica:
            # En Persona Jurídica (J/G), los comprobantes confirmados a su RIF alimentan costos/gastos sin IVA ni IGTF
            operativo_bs += _invoice_computable_amount(f, include_iva=False) * sign
            continue

        # Persona Natural (V/E/P): clasifica Desgravámenes Art. 60 y Gastos de Actividad Independiente Art. 27
        comp_total = _invoice_computable_amount(f, include_iva=incluir_iva) * sign
        if f.categoria_slug == RubroGasto.SALUD_HCM:
            salud_bs += comp_total
        elif f.categoria_slug == RubroGasto.EDUCACION:
            educacion_bs += comp_total
        elif f.categoria_slug == RubroGasto.VIVIENDA:
            vivienda_bs += comp_total
        elif f.categoria_slug == RubroGasto.OPERATIVO_ACTIVIDAD:
            operativo_bs += comp_total
        elif f.categoria_slug == RubroGasto.MIXTO and f.items:
            for item in f.items:
                item_amt = item.subtotal_bs
                if incluir_iva:
                    if item.tipo_alicuota == TipoAlicuotaItem.GENERAL_16:
                        item_amt = quantize_money(item_amt * Decimal("1.16"))
                    elif item.tipo_alicuota == TipoAlicuotaItem.REDUCIDA_8:
                        item_amt = quantize_money(item_amt * Decimal("1.08"))
                if item.rubro_sugerido == RubroGasto.SALUD_HCM:
                    salud_bs += item_amt * sign
                elif item.rubro_sugerido == RubroGasto.EDUCACION:
                    educacion_bs += item_amt * sign
                elif item.rubro_sugerido == RubroGasto.VIVIENDA:
                    vivienda_bs += item_amt * sign
                elif item.rubro_sugerido == RubroGasto.OPERATIVO_ACTIVIDAD:
                    operativo_bs += item_amt * sign

    salud_bs = max(Decimal("0.00"), quantize_money(salud_bs))
    educacion_bs = max(Decimal("0.00"), quantize_money(educacion_bs))
    vivienda_bs = max(Decimal("0.00"), quantize_money(vivienda_bs))
    operativo_bs = max(Decimal("0.00"), quantize_money(operativo_bs))
    iva_info_bs = quantize_money(iva_info_bs)
    igtf_excluido_bs = max(Decimal("0.00"), quantize_money(igtf_excluido_bs))

    unico_bs = quantize_money(DESGRAVAMEN_UNICO_UT * valor_ut)
    detallado_bs = quantize_money(salud_bs + educacion_bs + vivienda_bs)
    detallado_ut = _quantize_ut(detallado_bs / valor_ut)

    if is_juridica:
        semaforo = SemaforoDesgravamenIslr(
            aplica_a_contribuyente=False,
            valor_ut_bs=valor_ut,
            desgravamen_unico_ut=DESGRAVAMEN_UNICO_UT,
            desgravamen_unico_bs=unico_bs,
            salud_hcm_bs=Decimal("0.00"),
            educacion_bs=Decimal("0.00"),
            vivienda_bs=Decimal("0.00"),
            desgravamen_detallado_total_bs=Decimal("0.00"),
            desgravamen_detallado_ut=Decimal("0.00"),
            opcion_recomendada="no_aplica_juridico",
            desgravamen_aplicado_bs=Decimal("0.00"),
            diferencia_bs=Decimal("0.00"),
            mensaje=(
                "Persona Jurídica (J/G): no aplica desgravamen de 774 UT; deduce directamente sus "
                "Costos y Gastos Operativos facturados (Art. 27, sin IVA crédito fiscal ni IGTF)."
            ),
        )
    elif detallado_bs > unico_bs:
        ventaja_bs = quantize_money(detallado_bs - unico_bs)
        semaforo = SemaforoDesgravamenIslr(
            aplica_a_contribuyente=True,
            valor_ut_bs=valor_ut,
            desgravamen_unico_ut=DESGRAVAMEN_UNICO_UT,
            desgravamen_unico_bs=unico_bs,
            salud_hcm_bs=salud_bs,
            educacion_bs=educacion_bs,
            vivienda_bs=vivienda_bs,
            desgravamen_detallado_total_bs=detallado_bs,
            desgravamen_detallado_ut=detallado_ut,
            opcion_recomendada="detallado_facturas",
            desgravamen_aplicado_bs=detallado_bs,
            diferencia_bs=ventaja_bs,
            mensaje=(
                f"¡Te conviene declarar Desgravámenes Detallados! Tus facturas confirmadas de Salud, "
                f"Educación y Vivienda ({detallado_bs} Bs. = {detallado_ut} UT) superan las 774 UT "
                f"({unico_bs} Bs.) por +{ventaja_bs} Bs. adicionales de deducción."
            ),
        )
    else:
        faltante_bs = quantize_money(unico_bs - detallado_bs)
        semaforo = SemaforoDesgravamenIslr(
            aplica_a_contribuyente=True,
            valor_ut_bs=valor_ut,
            desgravamen_unico_ut=DESGRAVAMEN_UNICO_UT,
            desgravamen_unico_bs=unico_bs,
            salud_hcm_bs=salud_bs,
            educacion_bs=educacion_bs,
            vivienda_bs=vivienda_bs,
            desgravamen_detallado_total_bs=detallado_bs,
            desgravamen_detallado_ut=detallado_ut,
            opcion_recomendada="unico_774_ut",
            desgravamen_aplicado_bs=unico_bs,
            diferencia_bs=faltante_bs,
            mensaje=(
                f"Hoy te conviene aplicar el Desgravamen Único de 774 UT ({unico_bs} Bs.). "
                f"Tus facturas detalladas suman {detallado_bs} Bs. ({detallado_ut} UT); te faltan "
                f"{faltante_bs} Bs. en soportes de Salud/Educación/Vivienda para superarlo."
            ),
        )

    enriquecimiento_neto_bs = max(Decimal("0.00"), quantize_money(ingresos_bs - operativo_bs))
    renta_gravable_bs = max(
        Decimal("0.00"),
        quantize_money(enriquecimiento_neto_bs - semaforo.desgravamen_aplicado_bs),
    )
    renta_gravable_ut = _quantize_ut(renta_gravable_bs / valor_ut)

    if is_juridica:
        pct, sust_ut, imp_tarifa_ut = _evaluate_tarifa(renta_gravable_ut, TARIFA_2_TRAMOS)
        rebajas_ut = Decimal("0.00")
        tarifa_label = "Tarifa N° 2 Personas Jurídicas (Art. 52)"
        tipo_contrib = "persona_juridica"
    else:
        pct, sust_ut, imp_tarifa_ut = _evaluate_tarifa(renta_gravable_ut, TARIFA_1_TRAMOS)
        rebajas_ut = (
            _quantize_ut(Decimal("10") + (Decimal("10") * Decimal(cargas)))
            if renta_gravable_ut > Decimal("0")
            else Decimal("0.00")
        )
        tarifa_label = "Tarifa N° 1 Personas Naturales (Art. 50)"
        tipo_contrib = "persona_natural"

    imp_determinado_ut = max(Decimal("0.00"), _quantize_ut(imp_tarifa_ut - rebajas_ut))
    imp_determinado_bs = quantize_money(imp_determinado_ut * valor_ut)

    neto_pagar_bs = max(Decimal("0.00"), quantize_money(imp_determinado_bs - retenciones_bs))
    credito_favor_bs = max(
        Decimal("0.00"), quantize_money(retenciones_bs - imp_determinado_bs)
    )

    return SimulacionIslrAnualResponse(
        anio=anio,
        tipo_contribuyente=tipo_contrib,
        tarifa_aplicada=tarifa_label,
        nombre_contribuyente=nombre_contrib,
        rif_contribuyente=rif_contrib,
        cantidad_facturas_confirmadas_anio=len(confirmadas),
        ingresos_brutos_bs=ingresos_bs,
        retenciones_arc_bs=retenciones_bs,
        cargas_familiares=0 if is_juridica else cargas,
        valor_ut_bs=valor_ut,
        incluir_iva_en_desgravamen=incluir_iva,
        costos_gastos_operativos_bs=operativo_bs,
        iva_soportado_informativo_bs=iva_info_bs,
        igtf_no_deducible_excluido_bs=igtf_excluido_bs,
        semaforo_desgravamen=semaforo,
        enriquecimiento_neto_bs=enriquecimiento_neto_bs,
        renta_neta_gravable_bs=renta_gravable_bs,
        renta_neta_gravable_ut=renta_gravable_ut,
        tramo_porcentaje=pct,
        sustraendo_ut=sust_ut,
        impuesto_tarifa_ut=imp_tarifa_ut,
        rebaja_personal_y_cargas_ut=rebajas_ut,
        impuesto_determinado_ut=imp_determinado_ut,
        impuesto_determinado_bs=imp_determinado_bs,
        islr_neto_a_pagar_bs=neto_pagar_bs,
        credito_fiscal_a_favor_bs=credito_favor_bs,
    )

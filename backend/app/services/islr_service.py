from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Optional

from app.db.repository import FactuVERepository
from app.schemas.factura import (
    CalculoAriResponse,
    CierreIvaPeriodoResponse,
    EstadoFactura,
    FacturaGuardada,
    RubroGasto,
    SemaforoDesgravamenIslr,
    SimulacionIslrAnualResponse,
    TermometroAriFacturas,
    TipoAlicuotaItem,
    TipoDocumentoFiscal,
    quantize_money,
)

DESGRAVAMEN_UNICO_UT = Decimal("774.00")
UMBRAL_ARI_SUELDOS_UT = Decimal("1000.00")

MESES_ES: dict[int, str] = {
    1: "Enero",
    2: "Febrero",
    3: "Marzo",
    4: "Abril",
    5: "Mayo",
    6: "Junio",
    7: "Julio",
    8: "Agosto",
    9: "Septiembre",
    10: "Octubre",
    11: "Noviembre",
    12: "Diciembre",
}

ETIQUETAS_VARIACION_ARI: dict[int, str] = {
    1: "Enero — Estimación Inicial del Año",
    3: "Marzo — 1ra Variación Trimestral",
    6: "Junio — 2da Variación Trimestral",
    9: "Septiembre — 3ra Variación Trimestral",
    12: "Diciembre — Ajuste de Cierre Anual",
}

# Art. 50 Ley de ISLR — Tarifa N° 1 (Personas Naturales Residentes)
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


def _aggregate_confirmed_art60_and_art27(
    confirmadas: list[FacturaGuardada],
    *,
    is_juridica: bool,
    incluir_iva: bool,
) -> tuple[Decimal, Decimal, Decimal, Decimal, Decimal, Decimal]:
    """
    Retorna (salud_bs, educacion_bs, vivienda_bs, operativo_bs, iva_info_bs, igtf_excluido_bs).
    """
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
            operativo_bs += _invoice_computable_amount(f, include_iva=False) * sign
            continue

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

    return (
        max(Decimal("0.00"), quantize_money(salud_bs)),
        max(Decimal("0.00"), quantize_money(educacion_bs)),
        max(Decimal("0.00"), quantize_money(vivienda_bs)),
        max(Decimal("0.00"), quantize_money(operativo_bs)),
        quantize_money(iva_info_bs),
        max(Decimal("0.00"), quantize_money(igtf_excluido_bs)),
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
    (
        salud_bs,
        educacion_bs,
        vivienda_bs,
        operativo_bs,
        iva_info_bs,
        igtf_excluido_bs,
    ) = _aggregate_confirmed_art60_and_art27(
        confirmadas, is_juridica=is_juridica, incluir_iva=incluir_iva
    )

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
        anticipos_bs = repo.sum_anticipos_islr_anio(owner_id, anio)
    else:
        pct, sust_ut, imp_tarifa_ut = _evaluate_tarifa(renta_gravable_ut, TARIFA_1_TRAMOS)
        rebajas_ut = (
            _quantize_ut(Decimal("10") + (Decimal("10") * Decimal(cargas)))
            if renta_gravable_ut > Decimal("0")
            else Decimal("0.00")
        )
        tarifa_label = "Tarifa N° 1 Personas Naturales (Art. 50)"
        tipo_contrib = "persona_natural"
        anticipos_bs = Decimal("0.00")

    imp_determinado_ut = max(Decimal("0.00"), _quantize_ut(imp_tarifa_ut - rebajas_ut))
    imp_determinado_bs = quantize_money(imp_determinado_ut * valor_ut)

    creditos_totales_bs = quantize_money(retenciones_bs + anticipos_bs)
    neto_pagar_bs = max(
        Decimal("0.00"), quantize_money(imp_determinado_bs - creditos_totales_bs)
    )
    credito_favor_bs = max(
        Decimal("0.00"), quantize_money(creditos_totales_bs - imp_determinado_bs)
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
        anticipos_islr_pagados_bs=anticipos_bs,
        islr_neto_a_pagar_bs=neto_pagar_bs,
        credito_fiscal_a_favor_bs=credito_favor_bs,
    )


def build_cierre_iva_periodo(
    *,
    repo: FactuVERepository,
    owner_id: str,
    anio: int,
    mes: int,
    quincena: int = 0,
) -> CierreIvaPeriodoResponse:
    """
    Pre-liquidación Mensual o Quincenal (Sujeto Pasivo Especial) de Forma 30 IVA + Anticipo ISLR.
    """
    q_norm = quincena if quincena in (1, 2) else 0
    identity = repo.get_owner_identity(owner_id)
    nombre_contrib = (
        str(identity["nombre_completo"]) if identity else "Empresa Contribuyente"
    )
    rif_contrib = str(identity["rif_fiscal"]) if identity else "J-00000000-0"
    regimen = (
        str(identity.get("regimen_iva") or "ordinario_mensual")
        if identity
        else "ordinario_mensual"
    )

    mes_nombre = MESES_ES.get(mes, f"Mes {mes:02d}")
    if q_norm == 1:
        etiqueta = f"{mes_nombre} {anio} — 1ra Quincena (días 1 al 15)"
    elif q_norm == 2:
        etiqueta = f"{mes_nombre} {anio} — 2da Quincena (días 16 a fin de mes)"
    else:
        etiqueta = f"{mes_nombre} {anio} — Mes Completo"

    confirmadas = repo.list_facturas(
        owner_id=owner_id,
        anio=anio,
        mes=mes,
        quincena=(q_norm if q_norm in (1, 2) else None),
        estado=EstadoFactura.CONFIRMADA,
    )

    compras_exentas = quantize_money(
        sum((f.monto_exento * _doc_sign(f) for f in confirmadas), Decimal("0.00"))
    )
    compras_base = quantize_money(
        sum(
            ((f.base_imponible_16 + f.base_imponible_8) * _doc_sign(f) for f in confirmadas),
            Decimal("0.00"),
        )
    )
    credito_fiscal = max(
        Decimal("0.00"),
        quantize_money(
            sum((f.iva_deducible_bs * _doc_sign(f) for f in confirmadas), Decimal("0.00"))
        ),
    )

    saved = repo.get_cierre_iva_periodo(owner_id, anio, mes, q_norm)
    debito_ventas = quantize_money(Decimal(str(saved["debito_fiscal_ventas_bs"])))
    excedente_ant = quantize_money(Decimal(str(saved["excedente_periodo_ant_bs"])))
    retenciones_iva = quantize_money(Decimal(str(saved["retenciones_iva_recibidas_bs"])))
    ingresos_brutos = quantize_money(Decimal(str(saved["ingresos_brutos_periodo_bs"])))
    pct_anticipo = quantize_money(Decimal(str(saved["porcentaje_anticipo_islr"])))
    ret_islr_terceros = quantize_money(Decimal(str(saved["retenciones_islr_terceros_bs"])))

    # Cascada Forma 30 SENIAT:
    # 1. Débito Fiscal Ventas vs (Crédito Fiscal Compras + Excedente Período Anterior)
    credito_disponible = quantize_money(credito_fiscal + excedente_ant)
    if debito_ventas >= credito_disponible:
        cuota_previa = quantize_money(debito_ventas - credito_disponible)
        excedente_credito_sig = Decimal("0.00")
    else:
        cuota_previa = Decimal("0.00")
        excedente_credito_sig = quantize_money(credito_disponible - debito_ventas)

    # 2. Aplicación de Retenciones de IVA Soportadas (75% / 100%)
    if cuota_previa >= retenciones_iva:
        cuota_iva_pagar = quantize_money(cuota_previa - retenciones_iva)
        excedente_ret_sig = Decimal("0.00")
    else:
        cuota_iva_pagar = Decimal("0.00")
        excedente_ret_sig = quantize_money(retenciones_iva - cuota_previa)

    # 3. Anticipo ISLR del período (típico 1% en Sujetos Pasivos Especiales) + Retenciones 1.808 a proveedores
    anticipo_islr = quantize_money(ingresos_brutos * (pct_anticipo / Decimal("100")))
    total_tesoreria = quantize_money(cuota_iva_pagar + anticipo_islr + ret_islr_terceros)

    return CierreIvaPeriodoResponse(
        anio=anio,
        mes=mes,
        quincena=q_norm,
        etiqueta_periodo=etiqueta,
        regimen_iva=regimen,
        nombre_contribuyente=nombre_contrib,
        rif_contribuyente=rif_contrib,
        cantidad_facturas_confirmadas=len(confirmadas),
        compras_exentas_bs=max(Decimal("0.00"), compras_exentas),
        compras_base_imponible_bs=max(Decimal("0.00"), compras_base),
        credito_fiscal_compras_bs=credito_fiscal,
        debito_fiscal_ventas_bs=debito_ventas,
        excedente_periodo_ant_bs=excedente_ant,
        retenciones_iva_recibidas_bs=retenciones_iva,
        cuota_iva_a_pagar_bs=cuota_iva_pagar,
        excedente_credito_siguiente_bs=excedente_credito_sig,
        excedente_retenciones_siguiente_bs=excedente_ret_sig,
        ingresos_brutos_periodo_bs=ingresos_brutos,
        porcentaje_anticipo_islr=pct_anticipo,
        anticipo_islr_estimado_bs=anticipo_islr,
        retenciones_islr_terceros_bs=ret_islr_terceros,
        total_tesoreria_periodo_bs=total_tesoreria,
    )


def build_calculo_ari_anual(
    *,
    repo: FactuVERepository,
    owner_id: str,
    anio: int,
) -> CalculoAriResponse:
    """
    Calcula el porcentaje oficial de retención AR-I (Decreto 1.808, Art. 2, 4, 5 y 7)
    tanto para la presentación inicial de Enero como para las variaciones de Marzo, Junio,
    Septiembre y Diciembre, y lo contrasta contra las facturas reales confirmadas en la cajita.
    """
    identity = repo.get_owner_identity(owner_id)
    nombre_contrib = (
        str(identity["nombre_completo"]) if identity else "Trabajador Contribuyente"
    )
    rif_contrib = str(identity["rif_fiscal"]) if identity else "V-00000000-0"

    saved = repo.get_perfil_ari_anual(owner_id, anio)
    mes_var = int(saved["mes_variacion"])
    es_variacion = mes_var in (3, 6, 9, 12)
    valor_ut = Decimal(str(saved["valor_ut_bs"]))

    rem_est_bs = quantize_money(Decimal(str(saved["remuneraciones_estimadas_bs"])))
    rem_est_ut = _quantize_ut(rem_est_bs / valor_ut)
    supera_1000_ut = rem_est_ut > UMBRAL_ARI_SUELDOS_UT

    usar_det = bool(saved["usar_desgravamen_detallado"])
    est_edu_bs = quantize_money(Decimal(str(saved["est_educacion_bs"])))
    est_hcm_bs = quantize_money(Decimal(str(saved["est_hcm_seguros_bs"])))
    est_med_bs = quantize_money(Decimal(str(saved["est_servicios_medicos_bs"])))
    est_viv_bs = quantize_money(Decimal(str(saved["est_vivienda_bs"])))

    unico_bs = quantize_money(DESGRAVAMEN_UNICO_UT * valor_ut)
    if usar_det:
        desg_est_bs = quantize_money(est_edu_bs + est_hcm_bs + est_med_bs + est_viv_bs)
        desg_est_ut = _quantize_ut(desg_est_bs / valor_ut)
    else:
        desg_est_bs = unico_bs
        desg_est_ut = DESGRAVAMEN_UNICO_UT

    gravable_ut = max(Decimal("0.00"), _quantize_ut(rem_est_ut - desg_est_ut))
    pct_tramo, sust_ut, imp_tarifa_ut = _evaluate_tarifa(gravable_ut, TARIFA_1_TRAMOS)

    cargas = int(saved["cargas_familiares"])
    rebaja_cargas_ut = (
        _quantize_ut(Decimal("10") + (Decimal("10") * Decimal(cargas)))
        if gravable_ut > Decimal("0")
        else Decimal("0.00")
    )
    exceso_ant_bs = quantize_money(Decimal(str(saved["impuestos_retenidos_exceso_ant_bs"])))
    rebaja_exceso_ut = _quantize_ut(exceso_ant_bs / valor_ut)

    if not supera_1000_ut:
        imp_anual_ut = Decimal("0.00")
    else:
        imp_anual_ut = max(
            Decimal("0.00"),
            _quantize_ut(imp_tarifa_ut - rebaja_cargas_ut - rebaja_exceso_ut),
        )
    imp_anual_bs = quantize_money(imp_anual_ut * valor_ut)

    rem_percibidas_bs = quantize_money(
        Decimal(str(saved["remuneraciones_percibidas_hasta_fecha_bs"]))
    )
    imp_retenido_bs = quantize_money(
        Decimal(str(saved["impuesto_retenido_hasta_fecha_bs"]))
    )

    # Fórmula oficial Decreto 1.808:
    # - Enero inicial (Art. 5): (Impuesto Anual UT / Remuneraciones Anuales UT) * 100
    # - Variación Marzo/Junio/Sept/Dic (Art. 7): ((Impuesto Anual Bs - Ya Retenido Bs) / (Remuneración Anual Bs - Ya Percibida Bs)) * 100
    if not supera_1000_ut or imp_anual_bs <= Decimal("0.00") or rem_est_bs <= Decimal("0.00"):
        pct_ari = Decimal("0.00")
    elif not es_variacion:
        pct_ari = min(
            Decimal("100.00"),
            ((imp_anual_ut / rem_est_ut) * Decimal("100")).quantize(
                Decimal("0.01"), rounding=ROUND_HALF_UP
            ),
        )
    else:
        imp_restante_bs = max(Decimal("0.00"), imp_anual_bs - imp_retenido_bs)
        rem_restante_bs = max(Decimal("0.00"), rem_est_bs - rem_percibidas_bs)
        if rem_restante_bs <= Decimal("0.00"):
            pct_ari = Decimal("0.00")
        else:
            pct_ari = min(
                Decimal("100.00"),
                ((imp_restante_bs / rem_restante_bs) * Decimal("100")).quantize(
                    Decimal("0.01"), rounding=ROUND_HALF_UP
                ),
            )

    sueldo_mensual_prom_bs = quantize_money(rem_est_bs / Decimal("12"))
    retencion_mensual_bs = quantize_money(
        sueldo_mensual_prom_bs * (pct_ari / Decimal("100"))
    )

    # Termómetro contra facturas reales confirmadas de Salud/HCM, Educación y Vivienda en esta cajita
    confirmadas = repo.list_facturas(
        owner_id=owner_id, anio=anio, estado=EstadoFactura.CONFIRMADA
    )
    salud_real, edu_real, viv_real, _, _, _ = _aggregate_confirmed_art60_and_art27(
        confirmadas, is_juridica=False, incluir_iva=True
    )
    reales_art60_bs = quantize_money(salud_real + edu_real + viv_real)

    if reales_art60_bs > desg_est_bs:
        excedente_real = quantize_money(reales_art60_bs - desg_est_bs)
        termometro = TermometroAriFacturas(
            estado="superavit_facturas",
            desgravamen_estimado_ari_bs=desg_est_bs,
            facturas_reales_confirmadas_bs=reales_art60_bs,
            salud_real_bs=salud_real,
            educacion_real_bs=edu_real,
            vivienda_real_bs=viv_real,
            diferencia_bs=excedente_real,
            mensaje=(
                f"¡Tus facturas reales confirmadas ({reales_art60_bs} Bs.) ya superan por +{excedente_real} Bs. "
                f"el desgravamen estimado en tu AR-I ({desg_est_bs} Bs.)! Puedes presentar una Variación AR-I "
                f"en el próximo corte trimestral para bajar el % que te retienen en nómina."
            ),
        )
    elif not usar_det:
        faltante_774 = quantize_money(desg_est_bs - reales_art60_bs)
        termometro = TermometroAriFacturas(
            estado="en_meta_774_ut",
            desgravamen_estimado_ari_bs=desg_est_bs,
            facturas_reales_confirmadas_bs=reales_art60_bs,
            salud_real_bs=salud_real,
            educacion_real_bs=edu_real,
            vivienda_real_bs=viv_real,
            diferencia_bs=faltante_774,
            mensaje=(
                f"Usas el Desgravamen Único de 774 UT ({desg_est_bs} Bs.) en tu AR-I: no tienes riesgo de "
                f"déficit de soportes. Llevas {reales_art60_bs} Bs. respaldados en facturas Art. 60."
            ),
        )
    else:
        faltante_prometido = quantize_money(desg_est_bs - reales_art60_bs)
        termometro = TermometroAriFacturas(
            estado="deficit_facturas",
            desgravamen_estimado_ari_bs=desg_est_bs,
            facturas_reales_confirmadas_bs=reales_art60_bs,
            salud_real_bs=salud_real,
            educacion_real_bs=edu_real,
            vivienda_real_bs=viv_real,
            diferencia_bs=faltante_prometido,
            mensaje=(
                f"Atención preventiva: Estimaste {desg_est_bs} Bs. de desgravámenes detallados en tu AR-I, "
                f"pero llevas {reales_art60_bs} Bs. en facturas confirmadas. Te faltan {faltante_prometido} Bs. "
                f"por respaldar antes del 31/12 para evitar pagar diferencia de ISLR en marzo."
            ),
        )

    return CalculoAriResponse(
        anio=anio,
        mes_variacion=mes_var,
        etiqueta_presentacion=ETIQUETAS_VARIACION_ARI.get(
            mes_var, ETIQUETAS_VARIACION_ARI[1]
        ),
        es_variacion=es_variacion,
        nombre_contribuyente=nombre_contrib,
        rif_contribuyente=rif_contrib,
        empresa_agente_retencion=str(saved["empresa_agente_retencion"]),
        rif_agente_retencion=str(saved["rif_agente_retencion"]),
        valor_ut_bs=valor_ut,
        remuneraciones_estimadas_bs=rem_est_bs,
        remuneraciones_estimadas_ut=rem_est_ut,
        supera_1000_ut=supera_1000_ut,
        usar_desgravamen_detallado=usar_det,
        est_educacion_bs=est_edu_bs,
        est_hcm_seguros_bs=est_hcm_bs,
        est_servicios_medicos_bs=est_med_bs,
        est_vivienda_bs=est_viv_bs,
        desgravamen_estimado_bs=desg_est_bs,
        desgravamen_estimado_ut=desg_est_ut,
        enriquecimiento_gravable_ut=gravable_ut,
        tramo_porcentaje=pct_tramo,
        sustraendo_ut=sust_ut,
        impuesto_segun_tarifa_ut=imp_tarifa_ut,
        cargas_familiares=cargas,
        rebaja_personal_y_cargas_ut=rebaja_cargas_ut,
        impuestos_retenidos_exceso_ant_bs=exceso_ant_bs,
        rebaja_exceso_anos_ant_ut=rebaja_exceso_ut,
        impuesto_estimado_anual_ut=imp_anual_ut,
        impuesto_estimado_anual_bs=imp_anual_bs,
        remuneraciones_percibidas_hasta_fecha_bs=rem_percibidas_bs,
        impuesto_retenido_hasta_fecha_bs=imp_retenido_bs,
        porcentaje_retencion_ari=pct_ari,
        retencion_mensual_estimada_bs=retencion_mensual_bs,
        termometro_facturas=termometro,
    )

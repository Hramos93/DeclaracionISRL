from __future__ import annotations

from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from enum import Enum
import re
from typing import Annotated, Optional
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

RIF_REGEX = re.compile(r"^[JVEGP]-\d{8}-\d$")
TOLERANCIA_CUADRE_BS = Decimal("0.05")
RIF_MOD11_PREFIX = {"V": 4, "E": 8, "J": 12, "P": 16, "G": 20}
RIF_MOD11_WEIGHTS = (3, 2, 7, 6, 5, 4, 3, 2)

MoneyBs = Annotated[Decimal, Field(ge=Decimal("0.00"), max_digits=18, decimal_places=2)]


def quantize_money(val: Decimal) -> Decimal:
    return val.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def normalize_rif_string(value: str) -> str:
    if not isinstance(value, str):
        raise ValueError("El RIF debe ser una cadena de texto.")
    limpio = re.sub(r"[^A-Za-z0-9]", "", value).upper()
    if len(limpio) == 10 and limpio[0] in "JVEGP" and limpio[1:].isdigit():
        formateado = f"{limpio[0]}-{limpio[1:9]}-{limpio[9]}"
    else:
        formateado = value.strip().upper()
    if not RIF_REGEX.match(formateado):
        raise ValueError(f"Formato de RIF inválido '{value}'. Esperado: [JVEGP]-########-#")
    return formateado


def verify_rif_modulo11(rif_formateado: str) -> tuple[bool, Optional[int]]:
    """
    Calcula el dígito verificador oficial Módulo 11 del SENIAT (Venezuela).
    Retorna (coincide, digito_esperado).
    """
    if not RIF_REGEX.match(rif_formateado):
        return False, None
    letra = rif_formateado[0]
    cuerpo = rif_formateado[2:10]
    digito_actual = int(rif_formateado[11])

    acumulado = RIF_MOD11_PREFIX[letra] + sum(
        int(d) * w for d, w in zip(cuerpo, RIF_MOD11_WEIGHTS)
    )
    resto = acumulado % 11
    esperado = 11 - resto
    if esperado >= 10:
        esperado = 0
    return digito_actual == esperado, esperado


class TipoDocumentoFiscal(str, Enum):
    TICKET_MAQUINA_FISCAL = "ticket_maquina_fiscal"
    FACTURA_DIGITAL = "factura_digital"
    FORMA_LIBRE = "forma_libre"
    NOTA_CREDITO = "nota_credito"


class RubroGasto(str, Enum):
    ALIMENTOS = "alimentos"
    ROPA = "ropa"
    CALZADO = "calzado"
    SALUD_HCM = "salud_hcm"
    EDUCACION = "educacion"
    VIVIENDA = "vivienda"
    OPERATIVO_ACTIVIDAD = "operativo_actividad"
    MIXTO = "mixto"
    OTROS = "otros"


class TipoAlicuotaItem(str, Enum):
    EXENTO = "E"
    GENERAL_16 = "G16"
    REDUCIDA_8 = "R8"


class EstadoFactura(str, Enum):
    REVISAR = "revisar"
    CONFIRMADA = "confirmada"
    DESCARTADA = "descartada"


class FacturaItemExtraido(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    descripcion: str = Field(min_length=1, max_length=255)
    cantidad: Decimal = Field(
        default=Decimal("1.000"), gt=Decimal("0"), max_digits=12, decimal_places=3
    )
    precio_unitario_bs: MoneyBs
    subtotal_bs: MoneyBs
    tipo_alicuota: TipoAlicuotaItem = TipoAlicuotaItem.GENERAL_16
    rubro_sugerido: Optional[RubroGasto] = None


class DatosQrFiscalDigital(BaseModel):
    """Estructura extensible para facturación digital / Providencia SNAT/2026/00093."""

    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    raw_payload: Optional[str] = Field(default=None, max_length=1024)
    url_verificacion: Optional[str] = Field(default=None, max_length=512)
    rif_imprenta_digital: Optional[str] = None
    hash_firma: Optional[str] = Field(default=None, max_length=256)

    @field_validator("rif_imprenta_digital", mode="before")
    @classmethod
    def validar_rif_imprenta(cls, value: Optional[str]) -> Optional[str]:
        if value is None or str(value).strip() == "":
            return None
        return normalize_rif_string(str(value))


class FacturaExtraida(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    rif_emisor: str = Field(description="RIF del comercio en formato [JVEGP]-########-#")
    razon_social_emisor: str = Field(min_length=2, max_length=200)
    numero_factura: str = Field(min_length=1, max_length=40)
    numero_factura_afectada: Optional[str] = Field(default=None, max_length=40)
    numero_control: Optional[str] = Field(default=None, max_length=40)
    serial_maquina_fiscal: Optional[str] = Field(default=None, max_length=30)
    tipo_documento: TipoDocumentoFiscal = TipoDocumentoFiscal.TICKET_MAQUINA_FISCAL
    fecha_emision: date

    cliente_nombre: Optional[str] = Field(default=None, max_length=160)
    cliente_documento: Optional[str] = Field(default=None, max_length=40)

    categoria_slug: RubroGasto = RubroGasto.MIXTO
    items: list[FacturaItemExtraido] = Field(default_factory=list)

    monto_exento: MoneyBs = Decimal("0.00")
    base_imponible_16: MoneyBs = Decimal("0.00")
    iva_16: MoneyBs = Decimal("0.00")
    base_imponible_8: MoneyBs = Decimal("0.00")
    iva_8: MoneyBs = Decimal("0.00")
    total_bs: MoneyBs

    base_igtf_bs: MoneyBs = Decimal("0.00")
    igtf_3_bs: MoneyBs = Decimal("0.00")
    total_pagado_con_igtf_bs: Optional[MoneyBs] = None

    qr_fiscal: Optional[DatosQrFiscalDigital] = None
    es_documento_no_fiscal: bool = False
    advertencia_rif_modulo11: Optional[str] = None
    confianza_ocr: Decimal = Field(
        default=Decimal("1.00"), ge=Decimal("0.00"), le=Decimal("1.00")
    )
    estado: EstadoFactura = EstadoFactura.REVISAR
    diferencia_cuadre_bs: Decimal = Decimal("0.00")
    motivos_revision: list[str] = Field(default_factory=list)

    @field_validator("rif_emisor", mode="before")
    @classmethod
    def validar_rif_emisor(cls, value: str) -> str:
        return normalize_rif_string(value)

    @property
    def iva_deducible_total_bs(self) -> Decimal:
        return quantize_money(self.iva_16 + self.iva_8)

    @property
    def cuadre_valido(self) -> bool:
        return self.diferencia_cuadre_bs <= TOLERANCIA_CUADRE_BS and len(self.motivos_revision) == 0

    @model_validator(mode="after")
    def validar_aritmetica_tributaria(self) -> "FacturaExtraida":
        motivos: list[str] = []

        suma_componentes = (
            self.monto_exento
            + self.base_imponible_16
            + self.iva_16
            + self.base_imponible_8
            + self.iva_8
        )
        diferencia = quantize_money(abs(suma_componentes - self.total_bs))
        self.diferencia_cuadre_bs = diferencia

        if diferencia > TOLERANCIA_CUADRE_BS:
            motivos.append(
                f"Descuadre aritmético de {diferencia} Bs. (máximo permitido: {TOLERANCIA_CUADRE_BS} Bs.)."
            )

        iva_16_esperado = quantize_money(self.base_imponible_16 * Decimal("0.16"))
        if abs(iva_16_esperado - self.iva_16) > TOLERANCIA_CUADRE_BS:
            motivos.append(
                f"IVA 16% ({self.iva_16} Bs.) no coincide con el 16% de la base ({iva_16_esperado} Bs.)."
            )

        iva_8_esperado = quantize_money(self.base_imponible_8 * Decimal("0.08"))
        if abs(iva_8_esperado - self.iva_8) > TOLERANCIA_CUADRE_BS:
            motivos.append(
                f"IVA 8% ({self.iva_8} Bs.) no coincide con el 8% de la base ({iva_8_esperado} Bs.)."
            )

        if not (self.numero_control and self.numero_control.strip()) and not (
            self.serial_maquina_fiscal and self.serial_maquina_fiscal.strip()
        ):
            motivos.append("Falta Nro. de Control o Serial de Máquina Fiscal.")

        if self.total_bs <= Decimal("0.00"):
            motivos.append("El total de la factura debe ser mayor a 0.00 Bs.")

        if self.es_documento_no_fiscal:
            motivos.append(
                "Documento NO FISCAL / Nota de Entrega: no genera crédito fiscal ni IVA deducible (Providencia SNAT/2011/00071)."
            )

        if self.tipo_documento == TipoDocumentoFiscal.NOTA_CREDITO and not (
            self.numero_factura_afectada and self.numero_factura_afectada.strip()
        ):
            motivos.append(
                "Nota de Crédito requiere indicar el Nro. de Factura Afectada (Providencia SNAT/2011/00071)."
            )

        if self.fecha_emision > date.today():
            motivos.append(
                f"La fecha de emisión ({self.fecha_emision.isoformat()}) es futura; verifica la fecha impresa."
            )

        ok_mod11, esperado_mod11 = verify_rif_modulo11(self.rif_emisor)
        if not ok_mod11 and esperado_mod11 is not None:
            self.advertencia_rif_modulo11 = (
                f"Aviso SENIAT Módulo 11: para {self.rif_emisor[:10]} el dígito verificador habitual es -{esperado_mod11}. Verifica contra la imagen."
            )
        else:
            self.advertencia_rif_modulo11 = None

        self.motivos_revision = motivos
        if motivos:
            self.estado = EstadoFactura.REVISAR

        return self


class TasaBcvRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")

    fecha_valor: date
    usd_bs: Decimal = Field(gt=Decimal("0"), max_digits=18, decimal_places=6)
    eur_bs: Optional[Decimal] = Field(default=None, gt=Decimal("0"), max_digits=18, decimal_places=6)
    fuente: str = Field(default="BCV Oficial", max_length=120)


class TasaBcvStatusResponse(BaseModel):
    fecha_consultada: date
    disponible: bool
    es_proximo_dia_habil: bool = False
    tasa: Optional[TasaBcvRecord] = None
    mensaje: str


class TasaBcvRefreshRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    fecha_objetivo: Optional[date] = None


class ExtraccionPreviewResponse(BaseModel):
    factura: FacturaExtraida
    staged_token: str
    mime_type: str
    sha256: str
    tasa_bcv_sugerida: Decimal
    fecha_tasa_bcv: date
    tasa_bcv_disponible: bool = True
    tasa_es_proximo_dia_habil: bool = False
    total_usd_sugerido: Decimal
    iva_deducible_usd_sugerido: Decimal
    posible_duplicada: bool = False
    motor_ocr_usado: str = "tesseract_seniat_local"
    titularidad_valida: bool = True
    estado_titularidad: str = "verificado"
    motivo_titularidad: Optional[str] = None


class FacturaCrearRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    factura: FacturaExtraida
    staged_token: Optional[str] = None
    tasa_bcv_override: Optional[Decimal] = Field(default=None, gt=Decimal("0"))


class FacturaGuardada(BaseModel):
    id: str
    rif_emisor: str
    razon_social_emisor: str
    numero_factura: str
    numero_factura_afectada: Optional[str] = None
    numero_control: Optional[str]
    serial_maquina_fiscal: Optional[str]
    tipo_documento: TipoDocumentoFiscal
    fecha_emision: date
    cliente_nombre: Optional[str] = None
    cliente_documento: Optional[str] = None
    estado_titularidad: str = "verificado"
    categoria_slug: RubroGasto
    monto_exento: Decimal
    base_imponible_16: Decimal
    iva_16: Decimal
    base_imponible_8: Decimal
    iva_8: Decimal
    iva_deducible_bs: Decimal
    total_bs: Decimal
    base_igtf_bs: Decimal
    igtf_3_bs: Decimal
    fecha_tasa_bcv: date
    tasa_bcv_aplicada: Decimal
    total_usd_bcv: Decimal
    iva_deducible_usd_bcv: Decimal
    comprobante_storage_key: str
    comprobante_mime_type: str
    estado: EstadoFactura
    diferencia_cuadre_bs: Decimal
    motivos_revision: list[str]
    advertencia_rif_modulo11: Optional[str] = None
    items: list[FacturaItemExtraido] = Field(default_factory=list)


class RubroDashboardItem(BaseModel):
    categoria_slug: RubroGasto
    cantidad_facturas: int
    total_bs: Decimal
    total_usd_bcv: Decimal
    iva_deducible_bs: Decimal
    iva_deducible_usd_bcv: Decimal


class DashboardMensualResponse(BaseModel):
    anio: int
    mes: int
    quincena: int = 0
    categoria_filtro: Optional[RubroGasto] = None
    cantidad_confirmadas: int
    cantidad_por_revisar: int
    total_gastado_bs: Decimal
    total_gastado_usd_bcv: Decimal
    monto_exento_bs: Decimal
    base_imponible_total_bs: Decimal
    iva_deducible_acumulado_bs: Decimal
    iva_deducible_acumulado_usd_bcv: Decimal
    iva_rubros_prioritarios_bs: Decimal = Decimal("0.00")
    igtf_informativo_bs: Decimal
    por_categoria: list[RubroDashboardItem]


class QrParseRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    qr_payload: str = Field(min_length=5, max_length=1024)


class MesResumenAnualItem(BaseModel):
    mes: int
    cantidad_confirmadas: int
    total_gastado_bs: Decimal
    total_gastado_usd_bcv: Decimal
    iva_deducible_bs: Decimal
    iva_deducible_usd_bcv: Decimal


class ResumenAnualResponse(BaseModel):
    anio: int
    cantidad_confirmadas_anual: int
    total_anual_bs: Decimal
    total_anual_usd_bcv: Decimal
    monto_exento_anual_bs: Decimal
    base_imponible_anual_bs: Decimal
    iva_deducible_anual_bs: Decimal
    iva_deducible_anual_usd_bcv: Decimal
    por_mes: list[MesResumenAnualItem]
    por_categoria: list[RubroDashboardItem]


class UsuarioCrearRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    nombre_completo: str = Field(min_length=3, max_length=160)
    tipo_documento: str = Field(default="V", pattern=r"^[VEJGPvejgp]$")
    cedula: str = Field(min_length=5, max_length=14)
    pin: Optional[str] = Field(default=None, min_length=4, max_length=64)


class UsuarioActivarRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    pin: Optional[str] = Field(default=None, max_length=64)


class UsuarioResponse(BaseModel):
    id: str
    nombre_completo: str
    tipo_documento: str
    cedula_base: str
    rif_fiscal: str
    tiene_pin: bool
    es_principal: bool
    activo_en_sesion: bool = False


class ProyectoCrearRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    nombre_proyecto: str = Field(min_length=2, max_length=120)
    nombre_contribuyente: str = Field(min_length=3, max_length=160)
    tipo_documento: str = Field(default="V", pattern=r"^[VEJGPvejgp]$")
    cedula_contribuyente: str = Field(min_length=5, max_length=14)
    nombre_responsable: str = Field(min_length=2, max_length=160)
    regimen_iva: str = Field(
        default="ordinario_mensual",
        pattern=r"^(ordinario_mensual|especial_quincenal)$",
    )
    color_cajita: str = Field(
        default="emerald",
        pattern=r"^(emerald|sky|amber|violet|rose|slate)$",
    )
    pin: Optional[str] = Field(default=None, min_length=4, max_length=64)


class ProyectoActivarRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    pin: Optional[str] = Field(default=None, max_length=64)


class ProyectoResponse(BaseModel):
    id: str
    nombre_proyecto: str
    nombre_contribuyente: str
    tipo_documento: str
    cedula_base: str
    rif_fiscal: str
    nombre_responsable: str
    carpeta_comprobantes: str
    regimen_iva: str = "ordinario_mensual"
    color_cajita: str = "emerald"
    tiene_pin: bool = False
    activo_en_sesion: bool = False
    cantidad_facturas: int = 0
    cantidad_confirmadas: int = 0
    cantidad_por_revisar: int = 0
    total_gastado_bs: Decimal = Decimal("0.00")
    iva_deducible_bs: Decimal = Decimal("0.00")
    created_at: str


class PerfilIslrAnualRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ingresos_brutos_bs: MoneyBs = Decimal("0.00")
    retenciones_arc_bs: MoneyBs = Decimal("0.00")
    cargas_familiares: int = Field(default=0, ge=0, le=20)
    valor_ut_bs: Decimal = Field(
        default=Decimal("9.00"), gt=Decimal("0"), max_digits=12, decimal_places=4
    )
    incluir_iva_en_desgravamen: bool = True


class SemaforoDesgravamenIslr(BaseModel):
    aplica_a_contribuyente: bool
    valor_ut_bs: Decimal
    desgravamen_unico_ut: Decimal = Decimal("774.00")
    desgravamen_unico_bs: Decimal
    salud_hcm_bs: Decimal
    educacion_bs: Decimal
    vivienda_bs: Decimal
    desgravamen_detallado_total_bs: Decimal
    desgravamen_detallado_ut: Decimal
    opcion_recomendada: str  # 'unico_774_ut' | 'detallado_facturas' | 'no_aplica_juridico'
    desgravamen_aplicado_bs: Decimal
    diferencia_bs: Decimal
    mensaje: str


class SimulacionIslrAnualResponse(BaseModel):
    anio: int
    tipo_contribuyente: str  # 'persona_natural' | 'persona_juridica'
    tarifa_aplicada: str  # 'Tarifa N° 1 (Art. 50)' | 'Tarifa N° 2 (Art. 52)'
    nombre_contribuyente: str
    rif_contribuyente: str
    cantidad_facturas_confirmadas_anio: int
    ingresos_brutos_bs: Decimal
    retenciones_arc_bs: Decimal
    cargas_familiares: int
    valor_ut_bs: Decimal
    incluir_iva_en_desgravamen: bool

    costos_gastos_operativos_bs: Decimal
    iva_soportado_informativo_bs: Decimal
    igtf_no_deducible_excluido_bs: Decimal

    semaforo_desgravamen: SemaforoDesgravamenIslr

    enriquecimiento_neto_bs: Decimal
    renta_neta_gravable_bs: Decimal
    renta_neta_gravable_ut: Decimal
    tramo_porcentaje: Decimal
    sustraendo_ut: Decimal
    impuesto_tarifa_ut: Decimal
    rebaja_personal_y_cargas_ut: Decimal
    impuesto_determinado_ut: Decimal
    impuesto_determinado_bs: Decimal
    anticipos_islr_pagados_bs: Decimal = Decimal("0.00")
    islr_neto_a_pagar_bs: Decimal
    credito_fiscal_a_favor_bs: Decimal


class CierreIvaPeriodoRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    quincena: int = Field(default=0, ge=0, le=2)
    debito_fiscal_ventas_bs: MoneyBs = Decimal("0.00")
    excedente_periodo_ant_bs: MoneyBs = Decimal("0.00")
    retenciones_iva_recibidas_bs: MoneyBs = Decimal("0.00")
    ingresos_brutos_periodo_bs: MoneyBs = Decimal("0.00")
    porcentaje_anticipo_islr: Decimal = Field(
        default=Decimal("1.00"),
        ge=Decimal("0.00"),
        le=Decimal("10.00"),
        max_digits=6,
        decimal_places=2,
    )
    retenciones_islr_terceros_bs: MoneyBs = Decimal("0.00")


class CierreIvaPeriodoResponse(BaseModel):
    anio: int
    mes: int
    quincena: int
    etiqueta_periodo: str
    regimen_iva: str
    nombre_contribuyente: str
    rif_contribuyente: str
    cantidad_facturas_confirmadas: int
    compras_exentas_bs: Decimal
    compras_base_imponible_bs: Decimal
    credito_fiscal_compras_bs: Decimal
    debito_fiscal_ventas_bs: Decimal
    excedente_periodo_ant_bs: Decimal
    retenciones_iva_recibidas_bs: Decimal
    cuota_iva_a_pagar_bs: Decimal
    excedente_credito_siguiente_bs: Decimal
    excedente_retenciones_siguiente_bs: Decimal
    ingresos_brutos_periodo_bs: Decimal
    porcentaje_anticipo_islr: Decimal
    anticipo_islr_estimado_bs: Decimal
    retenciones_islr_terceros_bs: Decimal
    total_tesoreria_periodo_bs: Decimal


class PerfilAriRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    mes_variacion: int = Field(default=1)
    empresa_agente_retencion: str = Field(default="", max_length=160)
    rif_agente_retencion: str = Field(default="", max_length=20)
    remuneraciones_estimadas_bs: MoneyBs = Decimal("0.00")
    usar_desgravamen_detallado: bool = False
    est_educacion_bs: MoneyBs = Decimal("0.00")
    est_hcm_seguros_bs: MoneyBs = Decimal("0.00")
    est_servicios_medicos_bs: MoneyBs = Decimal("0.00")
    est_vivienda_bs: MoneyBs = Decimal("0.00")
    cargas_familiares: int = Field(default=0, ge=0, le=20)
    impuestos_retenidos_exceso_ant_bs: MoneyBs = Decimal("0.00")
    remuneraciones_percibidas_hasta_fecha_bs: MoneyBs = Decimal("0.00")
    impuesto_retenido_hasta_fecha_bs: MoneyBs = Decimal("0.00")
    valor_ut_bs: Decimal = Field(
        default=Decimal("9.00"), gt=Decimal("0"), max_digits=12, decimal_places=4
    )

    @field_validator("mes_variacion")
    @classmethod
    def validar_mes_variacion_ari(cls, value: int) -> int:
        if value not in (1, 3, 6, 9, 12):
            raise ValueError(
                "El mes del AR-I debe ser 1 (Enero inicial) o variación 3, 6, 9 o 12."
            )
        return value


class TermometroAriFacturas(BaseModel):
    estado: str  # 'superavit_facturas' | 'en_meta_774_ut' | 'deficit_facturas'
    desgravamen_estimado_ari_bs: Decimal
    facturas_reales_confirmadas_bs: Decimal
    salud_real_bs: Decimal
    educacion_real_bs: Decimal
    vivienda_real_bs: Decimal
    diferencia_bs: Decimal
    mensaje: str


class CalculoAriResponse(BaseModel):
    anio: int
    mes_variacion: int
    etiqueta_presentacion: str
    es_variacion: bool
    nombre_contribuyente: str
    rif_contribuyente: str
    empresa_agente_retencion: str
    rif_agente_retencion: str
    valor_ut_bs: Decimal
    remuneraciones_estimadas_bs: Decimal
    remuneraciones_estimadas_ut: Decimal
    supera_1000_ut: bool
    usar_desgravamen_detallado: bool
    est_educacion_bs: Decimal
    est_hcm_seguros_bs: Decimal
    est_servicios_medicos_bs: Decimal
    est_vivienda_bs: Decimal
    desgravamen_estimado_bs: Decimal
    desgravamen_estimado_ut: Decimal
    enriquecimiento_gravable_ut: Decimal
    tramo_porcentaje: Decimal
    sustraendo_ut: Decimal
    impuesto_segun_tarifa_ut: Decimal
    cargas_familiares: int
    rebaja_personal_y_cargas_ut: Decimal
    impuestos_retenidos_exceso_ant_bs: Decimal
    rebaja_exceso_anos_ant_ut: Decimal
    impuesto_estimado_anual_ut: Decimal
    impuesto_estimado_anual_bs: Decimal
    remuneraciones_percibidas_hasta_fecha_bs: Decimal
    impuesto_retenido_hasta_fecha_bs: Decimal
    porcentaje_retencion_ari: Decimal
    retencion_mensual_estimada_bs: Decimal
    termometro_facturas: TermometroAriFacturas

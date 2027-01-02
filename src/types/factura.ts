export type TipoDocumentoFiscal =
  | 'ticket_maquina_fiscal'
  | 'factura_digital'
  | 'forma_libre'
  | 'nota_credito';

export type RubroGasto =
  | 'alimentos'
  | 'ropa'
  | 'calzado'
  | 'salud_hcm'
  | 'educacion'
  | 'vivienda'
  | 'operativo_actividad'
  | 'mixto'
  | 'otros';

export type TipoAlicuotaItem = 'E' | 'G16' | 'R8';

export type EstadoFactura = 'revisar' | 'confirmada' | 'descartada';

export interface FacturaItem {
  descripcion: string;
  cantidad: string;
  precio_unitario_bs: string;
  subtotal_bs: string;
  tipo_alicuota: TipoAlicuotaItem;
  rubro_sugerido?: RubroGasto | null;
}

export interface FacturaExtraida {
  rif_emisor: string;
  razon_social_emisor: string;
  numero_factura: string;
  numero_factura_afectada?: string | null;
  numero_control: string | null;
  serial_maquina_fiscal: string | null;
  tipo_documento: TipoDocumentoFiscal;
  fecha_emision: string;
  cliente_nombre?: string | null;
  cliente_documento?: string | null;
  categoria_slug: RubroGasto;
  items: FacturaItem[];
  monto_exento: string;
  base_imponible_16: string;
  iva_16: string;
  base_imponible_8: string;
  iva_8: string;
  total_bs: string;
  base_igtf_bs: string;
  igtf_3_bs: string;
  es_documento_no_fiscal?: boolean;
  advertencia_rif_modulo11?: string | null;
  confianza_ocr: string;
  estado: EstadoFactura;
  diferencia_cuadre_bs: string;
  motivos_revision: string[];
}

export interface TasaBcvRecord {
  fecha_valor: string;
  usd_bs: string;
  eur_bs?: string | null;
  fuente: string;
}

export interface TasaBcvStatusResponse {
  fecha_consultada: string;
  disponible: boolean;
  es_proximo_dia_habil: boolean;
  tasa: TasaBcvRecord | null;
  mensaje: string;
}

export interface ExtraccionPreviewResponse {
  factura: FacturaExtraida;
  staged_token: string;
  mime_type: string;
  sha256: string;
  tasa_bcv_sugerida: string;
  fecha_tasa_bcv: string;
  tasa_bcv_disponible?: boolean;
  tasa_es_proximo_dia_habil?: boolean;
  total_usd_sugerido: string;
  iva_deducible_usd_sugerido: string;
  posible_duplicada: boolean;
  motor_ocr_usado?: string;
  titularidad_valida?: boolean;
  estado_titularidad?: string;
  motivo_titularidad?: string | null;
}

export interface UsuarioPerfil {
  id: string;
  nombre_completo: string;
  tipo_documento: string;
  cedula_base: string;
  rif_fiscal: string;
  tiene_pin: boolean;
  es_principal: boolean;
  activo_en_sesion: boolean;
}

export type ColorCajita = 'emerald' | 'sky' | 'amber' | 'violet' | 'rose' | 'slate';
export type RegimenIvaEmpresa = 'ordinario_mensual' | 'especial_quincenal';

export interface ProyectoFiscal {
  id: string;
  nombre_proyecto: string;
  nombre_contribuyente: string;
  tipo_documento: string;
  cedula_base: string;
  rif_fiscal: string;
  nombre_responsable: string;
  carpeta_comprobantes: string;
  regimen_iva?: RegimenIvaEmpresa;
  color_cajita: ColorCajita;
  tiene_pin: boolean;
  activo_en_sesion: boolean;
  cantidad_facturas: number;
  cantidad_confirmadas: number;
  cantidad_por_revisar: number;
  total_gastado_bs: string;
  iva_deducible_bs: string;
  created_at: string;
}

export interface EvaluacionTitularidadLocal {
  esValida: boolean;
  estado: 'verificado' | 'rechazado' | 'sin_perfil';
  motivo: string | null;
}

export interface FacturaGuardada {
  id: string;
  rif_emisor: string;
  razon_social_emisor: string;
  numero_factura: string;
  numero_factura_afectada?: string | null;
  numero_control: string | null;
  serial_maquina_fiscal: string | null;
  tipo_documento: TipoDocumentoFiscal;
  fecha_emision: string;
  cliente_nombre?: string | null;
  cliente_documento?: string | null;
  estado_titularidad?: string;
  categoria_slug: RubroGasto;
  monto_exento: string;
  base_imponible_16: string;
  iva_16: string;
  base_imponible_8: string;
  iva_8: string;
  iva_deducible_bs: string;
  total_bs: string;
  base_igtf_bs: string;
  igtf_3_bs: string;
  fecha_tasa_bcv: string;
  tasa_bcv_aplicada: string;
  total_usd_bcv: string;
  iva_deducible_usd_bcv: string;
  comprobante_storage_key: string;
  comprobante_mime_type: string;
  estado: EstadoFactura;
  diferencia_cuadre_bs: string;
  motivos_revision: string[];
  advertencia_rif_modulo11?: string | null;
  items: FacturaItem[];
}

export interface RubroDashboardItem {
  categoria_slug: RubroGasto;
  cantidad_facturas: number;
  total_bs: string;
  total_usd_bcv: string;
  iva_deducible_bs: string;
  iva_deducible_usd_bcv: string;
}

export interface DashboardMensualResponse {
  anio: number;
  mes: number;
  quincena?: number;
  categoria_filtro: RubroGasto | null;
  cantidad_confirmadas: number;
  cantidad_por_revisar: number;
  total_gastado_bs: string;
  total_gastado_usd_bcv: string;
  monto_exento_bs: string;
  base_imponible_total_bs: string;
  iva_deducible_acumulado_bs: string;
  iva_deducible_acumulado_usd_bcv: string;
  iva_rubros_prioritarios_bs?: string;
  igtf_informativo_bs: string;
  por_categoria: RubroDashboardItem[];
}

export interface MesResumenAnualItem {
  mes: number;
  cantidad_confirmadas: number;
  total_gastado_bs: string;
  total_gastado_usd_bcv: string;
  iva_deducible_bs: string;
  iva_deducible_usd_bcv: string;
}

export interface ResumenAnualResponse {
  anio: number;
  cantidad_confirmadas_anual: number;
  total_anual_bs: string;
  total_anual_usd_bcv: string;
  monto_exento_anual_bs: string;
  base_imponible_anual_bs: string;
  iva_deducible_anual_bs: string;
  iva_deducible_anual_usd_bcv: string;
  por_mes: MesResumenAnualItem[];
  por_categoria: RubroDashboardItem[];
}

export interface PerfilIslrAnualInput {
  ingresos_brutos_bs: string;
  retenciones_arc_bs: string;
  cargas_familiares: number;
  valor_ut_bs: string;
  incluir_iva_en_desgravamen: boolean;
}

export interface SemaforoDesgravamenIslr {
  aplica_a_contribuyente: boolean;
  valor_ut_bs: string;
  desgravamen_unico_ut: string;
  desgravamen_unico_bs: string;
  salud_hcm_bs: string;
  educacion_bs: string;
  vivienda_bs: string;
  desgravamen_detallado_total_bs: string;
  desgravamen_detallado_ut: string;
  opcion_recomendada: 'unico_774_ut' | 'detallado_facturas' | 'no_aplica_juridico';
  desgravamen_aplicado_bs: string;
  diferencia_bs: string;
  mensaje: string;
}

export interface SimulacionIslrAnualResponse {
  anio: number;
  tipo_contribuyente: 'persona_natural' | 'persona_juridica';
  tarifa_aplicada: string;
  nombre_contribuyente: string;
  rif_contribuyente: string;
  cantidad_facturas_confirmadas_anio: number;
  ingresos_brutos_bs: string;
  retenciones_arc_bs: string;
  cargas_familiares: number;
  valor_ut_bs: string;
  incluir_iva_en_desgravamen: boolean;
  costos_gastos_operativos_bs: string;
  iva_soportado_informativo_bs: string;
  igtf_no_deducible_excluido_bs: string;
  semaforo_desgravamen: SemaforoDesgravamenIslr;
  enriquecimiento_neto_bs: string;
  renta_neta_gravable_bs: string;
  renta_neta_gravable_ut: string;
  tramo_porcentaje: string;
  sustraendo_ut: string;
  impuesto_tarifa_ut: string;
  rebaja_personal_y_cargas_ut: string;
  impuesto_determinado_ut: string;
  impuesto_determinado_bs: string;
  anticipos_islr_pagados_bs?: string;
  islr_neto_a_pagar_bs: string;
  credito_fiscal_a_favor_bs: string;
}

export interface CierreIvaPeriodoInput {
  quincena: number;
  debito_fiscal_ventas_bs: string;
  excedente_periodo_ant_bs: string;
  retenciones_iva_recibidas_bs: string;
  ingresos_brutos_periodo_bs: string;
  porcentaje_anticipo_islr: string;
  retenciones_islr_terceros_bs: string;
}

export interface CierreIvaPeriodoResponse {
  anio: number;
  mes: number;
  quincena: number;
  etiqueta_periodo: string;
  regimen_iva: RegimenIvaEmpresa;
  nombre_contribuyente: string;
  rif_contribuyente: string;
  cantidad_facturas_confirmadas: number;
  compras_exentas_bs: string;
  compras_base_imponible_bs: string;
  credito_fiscal_compras_bs: string;
  debito_fiscal_ventas_bs: string;
  excedente_periodo_ant_bs: string;
  retenciones_iva_recibidas_bs: string;
  cuota_iva_a_pagar_bs: string;
  excedente_credito_siguiente_bs: string;
  excedente_retenciones_siguiente_bs: string;
  ingresos_brutos_periodo_bs: string;
  porcentaje_anticipo_islr: string;
  anticipo_islr_estimado_bs: string;
  retenciones_islr_terceros_bs: string;
  total_tesoreria_periodo_bs: string;
}

export interface PerfilAriInput {
  mes_variacion: number;
  empresa_agente_retencion: string;
  rif_agente_retencion: string;
  remuneraciones_estimadas_bs: string;
  usar_desgravamen_detallado: boolean;
  est_educacion_bs: string;
  est_hcm_seguros_bs: string;
  est_servicios_medicos_bs: string;
  est_vivienda_bs: string;
  cargas_familiares: number;
  impuestos_retenidos_exceso_ant_bs: string;
  remuneraciones_percibidas_hasta_fecha_bs: string;
  impuesto_retenido_hasta_fecha_bs: string;
  valor_ut_bs: string;
}

export interface TermometroAriFacturas {
  estado: 'superavit_facturas' | 'en_meta_774_ut' | 'deficit_facturas';
  desgravamen_estimado_ari_bs: string;
  facturas_reales_confirmadas_bs: string;
  salud_real_bs: string;
  educacion_real_bs: string;
  vivienda_real_bs: string;
  diferencia_bs: string;
  mensaje: string;
}

export interface CalculoAriResponse {
  anio: number;
  mes_variacion: number;
  etiqueta_presentacion: string;
  es_variacion: boolean;
  nombre_contribuyente: string;
  rif_contribuyente: string;
  empresa_agente_retencion: string;
  rif_agente_retencion: string;
  valor_ut_bs: string;
  remuneraciones_estimadas_bs: string;
  remuneraciones_estimadas_ut: string;
  supera_1000_ut: boolean;
  usar_desgravamen_detallado: boolean;
  est_educacion_bs: string;
  est_hcm_seguros_bs: string;
  est_servicios_medicos_bs: string;
  est_vivienda_bs: string;
  desgravamen_estimado_bs: string;
  desgravamen_estimado_ut: string;
  enriquecimiento_gravable_ut: string;
  tramo_porcentaje: string;
  sustraendo_ut: string;
  impuesto_segun_tarifa_ut: string;
  cargas_familiares: number;
  rebaja_personal_y_cargas_ut: string;
  impuestos_retenidos_exceso_ant_bs: string;
  rebaja_exceso_anos_ant_ut: string;
  impuesto_estimado_anual_ut: string;
  impuesto_estimado_anual_bs: string;
  remuneraciones_percibidas_hasta_fecha_bs: string;
  impuesto_retenido_hasta_fecha_bs: string;
  porcentaje_retencion_ari: string;
  retencion_mensual_estimada_bs: string;
  termometro_facturas: TermometroAriFacturas;
}

export const RUBRO_LABELS: Record<RubroGasto, string> = {
  salud_hcm: '🏥 Salud / HCM / Odontología (ISLR)',
  educacion: '🎓 Educación / Colegios (ISLR)',
  vivienda: '🏠 Vivienda Principal (ISLR)',
  operativo_actividad: '💼 Costo / Gasto Operativo (ISLR)',
  alimentos: 'Alimentos',
  ropa: 'Ropa',
  calzado: 'Calzado',
  mixto: 'Mixto',
  otros: 'Otros'
};

export interface ResultadoCuadreLocal {
  sumaCalculadaBs: string;
  diferenciaBs: string;
  ivaDeducibleBs: string;
  esCuadreValido: boolean;
  motivos: string[];
  advertenciaModulo11: string | null;
}

const RIF_REGEX = /^[JVEGP]-\d{8}-\d$/;
const RIF_MOD11_PREFIX: Record<string, number> = { V: 4, E: 8, J: 12, P: 16, G: 20 };
const RIF_MOD11_WEIGHTS = [3, 2, 7, 6, 5, 4, 3, 2] as const;

export function verifyRifModulo11(rifFormateado: string): {
  valid: boolean;
  expected: number | null;
} {
  if (!RIF_REGEX.test(rifFormateado)) {
    return { valid: false, expected: null };
  }
  const letra = rifFormateado[0];
  const cuerpo = rifFormateado.slice(2, 10);
  const actual = Number(rifFormateado[11]);
  let sum = RIF_MOD11_PREFIX[letra] ?? 0;
  for (let i = 0; i < 8; i += 1) {
    sum += Number(cuerpo[i]) * RIF_MOD11_WEIGHTS[i];
  }
  let expected = 11 - (sum % 11);
  if (expected >= 10) expected = 0;
  return { valid: actual === expected, expected };
}

export function parseToCentavos(raw: string | number): number {
  const clean = String(raw ?? '0').replace(',', '.').trim();
  const num = Number.parseFloat(clean);
  if (!Number.isFinite(num) || num < 0) return 0;
  return Math.round(num * 100);
}

export function formatCentavos(cents: number): string {
  return (cents / 100).toFixed(2);
}

export function normalizeRifClient(raw: string): string {
  const alnum = raw.replace(/[^A-Za-z0-9]/g, '').toUpperCase();
  if (alnum.length === 10 && 'JVEGP'.includes(alnum[0]) && /^\d{9}$/.test(alnum.slice(1))) {
    return `${alnum[0]}-${alnum.slice(1, 9)}-${alnum[9]}`;
  }
  return raw.trim().toUpperCase();
}

const NAME_STOPWORDS = new Set(['DE', 'DEL', 'LA', 'LAS', 'EL', 'LOS', 'Y', 'VDA', 'MC']);
const GENERIC_BUYER_REGEX =
  /\b(?:CONSUMIDOR\s+FINAL|CLIENTE\s+GENERICO|SIN\s+NOMBRE|CONTADO|NO\s+CONTRIBUYENTE|TIENDA\s+\d+\s+CAJA\s+\d+|AUTOPAGO)\b/i;

export function computePersonalRifClient(
  tipoDocumento: string,
  cedulaRaw: string
): { cedulaBase: string; rifFiscal: string } | null {
  const letra = (tipoDocumento || 'V').trim().toUpperCase();
  if (!(letra in RIF_MOD11_PREFIX)) return null;
  const digits = (cedulaRaw || '').replace(/\D/g, '');
  if (digits.length < 5 || digits.length > 9) return null;
  const body8 = digits.length === 9 ? digits.slice(0, 8) : digits.padStart(8, '0');
  const cedulaBase = body8.replace(/^0+/, '') || '0';
  let sum = RIF_MOD11_PREFIX[letra] ?? 0;
  for (let i = 0; i < 8; i += 1) {
    sum += Number(body8[i]) * RIF_MOD11_WEIGHTS[i];
  }
  let digito = 11 - (sum % 11);
  if (digito >= 10) digito = 0;
  return {
    cedulaBase,
    rifFiscal: `${letra}-${body8}-${digito}`
  };
}

function extractBuyerDocumentRootClient(
  rawDoc: string | null | undefined,
  defaultTipo = 'V'
): { letra: string | null; root: string | null } {
  if (!rawDoc || !rawDoc.trim()) return { letra: null, root: null };
  let cleaned = rawDoc.trim().toUpperCase();
  if (cleaned.length > 0 && '¥UY'.includes(cleaned[0])) {
    cleaned = `V${cleaned.slice(1)}`;
  }
  const letterMatch = cleaned.match(/[VEJGP]/);
  const letra = letterMatch ? letterMatch[0] : defaultTipo.toUpperCase();
  const digits = cleaned.replace(/\D/g, '');
  if (!digits) return { letra: null, root: null };
  if (digits.length < 6 || digits.length > 9) {
    return { letra: 'INVALID', root: digits };
  }
  const hasExplicitHyphenCheck = /-\s*\d$/.test(cleaned) && digits.length === 9;
  const root =
    digits.length === 9 || hasExplicitHyphenCheck
      ? digits.slice(0, 8).replace(/^0+/, '') || '0'
      : digits.replace(/^0+/, '') || '0';
  return { letra, root };
}

function normalizeNameTokensClient(text: string | null | undefined): string[] {
  if (!text) return [];
  const ascii = text
    .normalize('NFKD')
    .replace(/[\u0300-\u036f]/g, '')
    .toUpperCase();
  const words = ascii.match(/[A-Z]{2,}/g) ?? [];
  return words.filter((w) => !NAME_STOPWORDS.has(w));
}

function levenshteinSimilarityClient(a: string, b: string): number {
  if (a === b) return 1;
  if (!a || !b) return 0;
  const cols = b.length + 1;
  const dist = Array.from({ length: cols }, (_, idx) => idx);
  for (let i = 1; i <= a.length; i += 1) {
    let prev = dist[0];
    dist[0] = i;
    for (let j = 1; j <= b.length; j += 1) {
      const temp = dist[j];
      const cost = a[i - 1] === b[j - 1] ? 0 : 1;
      dist[j] = Math.min(dist[j] + 1, dist[j - 1] + 1, prev + cost);
      prev = temp;
    }
  }
  return 1 - dist[b.length] / Math.max(a.length, b.length);
}

export function evaluarTitularidadCliente(
  factura: Pick<FacturaExtraida, 'cliente_nombre' | 'cliente_documento'>,
  usuarioActivo: UsuarioPerfil | null
): EvaluacionTitularidadLocal {
  if (!usuarioActivo) {
    return {
      esValida: false,
      estado: 'sin_perfil',
      motivo:
        'Debes registrar o seleccionar un Usuario Contribuyente (Nombre y Cédula) para validar la titularidad del IVA.'
    };
  }

  const nombreRaw = (factura.cliente_nombre ?? '').trim();
  const docRaw = (factura.cliente_documento ?? '').trim();

  if (GENERIC_BUYER_REGEX.test(nombreRaw)) {
    return {
      esValida: false,
      estado: 'rechazado',
      motivo: `Factura emitida a consumidor genérico ('${nombreRaw}'). Según SENIAT SNAT/2011/00071 debe figurar tu Nombre y Cédula/RIF para ser aceptada.`
    };
  }

  if (!docRaw) {
    return {
      esValida: false,
      estado: 'rechazado',
      motivo:
        'La factura no presenta Cédula ni RIF del comprador. No se acepta para el cálculo de IVA del usuario activo.'
    };
  }

  const { letra: tLetra, root: tRoot } = extractBuyerDocumentRootClient(
    docRaw,
    usuarioActivo.tipo_documento
  );
  const uRoot = usuarioActivo.cedula_base.replace(/\D/g, '').replace(/^0+/, '') || '0';
  const uLetra = usuarioActivo.tipo_documento.trim().toUpperCase();

  if (tLetra === 'INVALID' || !tRoot || tLetra !== uLetra || tRoot !== uRoot) {
    return {
      esValida: false,
      estado: 'rechazado',
      motivo: `La Cédula/RIF del comprador en la factura ('${docRaw}') NO coincide con el usuario activo (${uLetra}-${uRoot}). Factura rechazada.`
    };
  }

  if (!nombreRaw) {
    return {
      esValida: false,
      estado: 'rechazado',
      motivo:
        'La factura tiene tu Cédula pero no tiene Nombre/Razón Social del comprador impreso.'
    };
  }

  const userTokens = normalizeNameTokensClient(usuarioActivo.nombre_completo);
  const ticketTokens = normalizeNameTokensClient(nombreRaw);
  if (ticketTokens.length === 0) {
    return {
      esValida: false,
      estado: 'rechazado',
      motivo: 'El nombre del comprador en la factura es ilegible o vacío.'
    };
  }

  let matched = false;
  for (const tTok of ticketTokens) {
    for (const uTok of userTokens) {
      if (levenshteinSimilarityClient(tTok, uTok) >= 0.78) {
        matched = true;
        break;
      }
    }
    if (matched) break;
  }

  if (!matched) {
    return {
      esValida: false,
      estado: 'rechazado',
      motivo: `El nombre impreso en la factura ('${nombreRaw}') NO coincide con el titular activo ('${usuarioActivo.nombre_completo}'). Factura rechazada.`
    };
  }

  return {
    esValida: true,
    estado: 'verificado',
    motivo: null
  };
}

/**
 * Replica exactamente en centavos enteros la regla tributaria del backend:
 * abs((monto_exento + base_imponible_16 + iva_16 + base_imponible_8 + iva_8) - total_bs) <= 0.05
 */
export function evaluarCuadreFiscal(f: FacturaExtraida): ResultadoCuadreLocal {
  const motivos: string[] = [];
  const exento = parseToCentavos(f.monto_exento);
  const base16 = parseToCentavos(f.base_imponible_16);
  const iva16 = parseToCentavos(f.iva_16);
  const base8 = parseToCentavos(f.base_imponible_8);
  const iva8 = parseToCentavos(f.iva_8);
  const total = parseToCentavos(f.total_bs);

  const suma = exento + base16 + iva16 + base8 + iva8;
  const diffCents = Math.abs(suma - total);

  if (diffCents > 5) {
    motivos.push(
      `Descuadre aritmético de ${formatCentavos(diffCents)} Bs. (máximo permitido: 0.05 Bs.).`
    );
  }

  const iva16Esperado = Math.round(base16 * 0.16);
  if (Math.abs(iva16Esperado - iva16) > 5) {
    motivos.push(
      `IVA 16% (${formatCentavos(iva16)} Bs.) difiere del 16% de la base (${formatCentavos(iva16Esperado)} Bs.).`
    );
  }

  const iva8Esperado = Math.round(base8 * 0.08);
  if (Math.abs(iva8Esperado - iva8) > 5) {
    motivos.push(
      `IVA 8% (${formatCentavos(iva8)} Bs.) difiere del 8% de la base (${formatCentavos(iva8Esperado)} Bs.).`
    );
  }

  const rifNorm = normalizeRifClient(f.rif_emisor);
  if (!RIF_REGEX.test(rifNorm)) {
    motivos.push('Formato de RIF inválido. Usa [JVEGP]-########-#.');
  }

  if (!f.numero_factura.trim()) {
    motivos.push('Falta el Número de Factura.');
  }

  if (!(f.numero_control ?? '').trim() && !(f.serial_maquina_fiscal ?? '').trim()) {
    motivos.push('Ingresa Nro. de Control o Serial de Máquina Fiscal.');
  }

  if (total <= 0) {
    motivos.push('El total de la factura debe ser mayor a 0.00 Bs.');
  }

  if (f.es_documento_no_fiscal) {
    motivos.push(
      'Documento NO FISCAL / Nota de Entrega: no genera crédito fiscal ni IVA deducible (Providencia SNAT/2011/00071).'
    );
  }

  if (f.tipo_documento === 'nota_credito' && !(f.numero_factura_afectada ?? '').trim()) {
    motivos.push(
      'Nota de Crédito requiere indicar el Nro. de Factura Afectada (Providencia SNAT/2011/00071).'
    );
  }

  const now = new Date();
  const todayIso = `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, '0')}-${String(
    now.getDate()
  ).padStart(2, '0')}`;
  if (/^\d{4}-\d{2}-\d{2}$/.test(f.fecha_emision) && f.fecha_emision > todayIso) {
    motivos.push(`La fecha de emisión (${f.fecha_emision}) es futura; verifica la fecha impresa.`);
  }

  let advertenciaModulo11: string | null = null;
  if (RIF_REGEX.test(rifNorm)) {
    const mod11 = verifyRifModulo11(rifNorm);
    if (!mod11.valid && mod11.expected !== null) {
      advertenciaModulo11 = `Aviso SENIAT Módulo 11: para ${rifNorm.slice(
        0,
        10
      )} el dígito verificador habitual es -${mod11.expected}. Verifica contra la imagen.`;
    }
  }

  return {
    sumaCalculadaBs: formatCentavos(suma),
    diferenciaBs: formatCentavos(diffCents),
    ivaDeducibleBs: formatCentavos(iva16 + iva8),
    esCuadreValido: motivos.length === 0,
    motivos,
    advertenciaModulo11
  };
}

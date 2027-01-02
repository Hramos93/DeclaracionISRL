import type {
  CalculoAriResponse,
  CierreIvaPeriodoInput,
  CierreIvaPeriodoResponse,
  ColorCajita,
  DashboardMensualResponse,
  EstadoFactura,
  ExtraccionPreviewResponse,
  FacturaExtraida,
  FacturaGuardada,
  PerfilAriInput,
  PerfilIslrAnualInput,
  ProyectoFiscal,
  RegimenIvaEmpresa,
  ResumenAnualResponse,
  RubroGasto,
  SimulacionIslrAnualResponse,
  TasaBcvRecord,
  TasaBcvStatusResponse,
  UsuarioPerfil
} from '../types/factura';

const API_BASE =
  (import.meta.env.VITE_API_BASE_URL as string | undefined)?.replace(/\/$/, '') || '/api/v1';

async function requestJson<T>(url: string, init?: RequestInit): Promise<T> {
  const controller = new AbortController();
  const timeout = window.setTimeout(() => controller.abort(), 25000);
  try {
    const response = await fetch(url, {
      ...init,
      credentials: 'include',
      signal: controller.signal
    });
    if (!response.ok) {
      let message = `Error HTTP ${response.status}`;
      try {
        const body = (await response.json()) as { detail?: unknown };
        if (typeof body.detail === 'string') {
          message = body.detail;
        } else if (Array.isArray(body.detail)) {
          message = body.detail.map((e) => e.msg ?? JSON.stringify(e)).join('; ');
        }
      } catch {
        // Mantiene mensaje genérico sin exponer trazas internas
      }
      throw new Error(message);
    }
    return (await response.json()) as T;
  } finally {
    window.clearTimeout(timeout);
  }
}

export async function extractReceiptFile(file: File): Promise<ExtraccionPreviewResponse> {
  const formData = new FormData();
  formData.append('file', file);
  return requestJson<ExtraccionPreviewResponse>(`${API_BASE}/facturas/extract`, {
    method: 'POST',
    body: formData
  });
}

export async function parseQrFactura(qrPayload: string): Promise<ExtraccionPreviewResponse> {
  return requestJson<ExtraccionPreviewResponse>(`${API_BASE}/facturas/parse-qr`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ qr_payload: qrPayload })
  });
}

export async function saveFactura(params: {
  factura: FacturaExtraida;
  stagedToken?: string;
  tasaBcvOverride?: string;
}): Promise<FacturaGuardada> {
  return requestJson<FacturaGuardada>(`${API_BASE}/facturas`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      factura: params.factura,
      staged_token: params.stagedToken ?? null,
      tasa_bcv_override: params.tasaBcvOverride || null
    })
  });
}

export async function updateFactura(params: {
  id: string;
  factura: FacturaExtraida;
  tasaBcvOverride?: string;
}): Promise<FacturaGuardada> {
  return requestJson<FacturaGuardada>(`${API_BASE}/facturas/${encodeURIComponent(params.id)}`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      factura: params.factura,
      tasa_bcv_override: params.tasaBcvOverride || null
    })
  });
}

export async function deleteFactura(id: string): Promise<void> {
  const controller = new AbortController();
  const timeout = window.setTimeout(() => controller.abort(), 15000);
  try {
    const resp = await fetch(`${API_BASE}/facturas/${encodeURIComponent(id)}`, {
      method: 'DELETE',
      credentials: 'include',
      signal: controller.signal
    });
    if (!resp.ok && resp.status !== 204) {
      throw new Error(`No se pudo eliminar la factura (HTTP ${resp.status}).`);
    }
  } finally {
    window.clearTimeout(timeout);
  }
}

export async function fetchFacturas(params: {
  anio: number;
  mes: number;
  quincena?: number;
  categoria?: RubroGasto | null;
  estado?: EstadoFactura | null;
}): Promise<FacturaGuardada[]> {
  const qs = new URLSearchParams({
    anio: String(params.anio),
    mes: String(params.mes)
  });
  if (params.quincena === 1 || params.quincena === 2) {
    qs.set('quincena', String(params.quincena));
  }
  if (params.categoria) qs.set('categoria', params.categoria);
  if (params.estado) qs.set('estado', params.estado);
  return requestJson<FacturaGuardada[]>(`${API_BASE}/facturas?${qs.toString()}`);
}

export async function fetchDashboardMensual(params: {
  anio: number;
  mes: number;
  quincena?: number;
  categoria?: RubroGasto | null;
}): Promise<DashboardMensualResponse> {
  const qs = new URLSearchParams();
  if (params.quincena === 1 || params.quincena === 2) {
    qs.set('quincena', String(params.quincena));
  }
  if (params.categoria) qs.set('categoria', params.categoria);
  const suffix = qs.toString() ? `?${qs.toString()}` : '';
  return requestJson<DashboardMensualResponse>(
    `${API_BASE}/dashboard/${params.anio}/${params.mes}${suffix}`
  );
}

export async function fetchResumenAnual(anio: number): Promise<ResumenAnualResponse> {
  return requestJson<ResumenAnualResponse>(`${API_BASE}/dashboard/${anio}/anual`);
}

export async function fetchSimulacionIslrAnual(
  anio: number
): Promise<SimulacionIslrAnualResponse> {
  return requestJson<SimulacionIslrAnualResponse>(`${API_BASE}/islr/${anio}`);
}

export async function updatePerfilIslrAnual(
  anio: number,
  payload: PerfilIslrAnualInput
): Promise<SimulacionIslrAnualResponse> {
  return requestJson<SimulacionIslrAnualResponse>(`${API_BASE}/islr/${anio}`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload)
  });
}

export async function fetchTasasBcvList(): Promise<TasaBcvRecord[]> {
  return requestJson<TasaBcvRecord[]>(`${API_BASE}/tasas-bcv`);
}

export async function upsertManualTasaBcv(params: {
  fecha_valor: string;
  usd_bs: string;
  fuente?: string;
}): Promise<TasaBcvRecord> {
  return requestJson<TasaBcvRecord>(`${API_BASE}/tasas-bcv`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      fecha_valor: params.fecha_valor,
      usd_bs: params.usd_bs,
      fuente: params.fuente ?? 'BCV Manual Verificado'
    })
  });
}

export function getReceiptPreviewUrl(params: {
  facturaId?: string;
  stagedToken?: string;
}): string | null {
  if (params.facturaId) {
    return `${API_BASE}/facturas/${encodeURIComponent(params.facturaId)}/comprobante`;
  }
  if (params.stagedToken) {
    return `${API_BASE}/facturas/staged/${encodeURIComponent(params.stagedToken)}`;
  }
  return null;
}

export function getExportUrl(params: {
  anio: number;
  mes: number;
  quincena?: number;
  formato: 'csv' | 'xlsx' | 'zip';
}): string {
  const qPart =
    params.quincena === 1 || params.quincena === 2 ? `&quincena=${params.quincena}` : '';
  return `${API_BASE}/export/${params.anio}/${params.mes}?formato=${params.formato}&solo_confirmadas=true${qPart}`;
}

export async function fetchCierreIvaPeriodo(params: {
  anio: number;
  mes: number;
  quincena?: number;
}): Promise<CierreIvaPeriodoResponse> {
  const q = params.quincena === 1 || params.quincena === 2 ? params.quincena : 0;
  return requestJson<CierreIvaPeriodoResponse>(
    `${API_BASE}/cierre-iva/${params.anio}/${params.mes}?quincena=${q}`
  );
}

export async function updateCierreIvaPeriodo(
  anio: number,
  mes: number,
  payload: CierreIvaPeriodoInput
): Promise<CierreIvaPeriodoResponse> {
  return requestJson<CierreIvaPeriodoResponse>(`${API_BASE}/cierre-iva/${anio}/${mes}`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload)
  });
}

export function getCierreIvaExportUrl(params: {
  anio: number;
  mes: number;
  quincena?: number;
}): string {
  const q = params.quincena === 1 || params.quincena === 2 ? params.quincena : 0;
  return `${API_BASE}/cierre-iva/${params.anio}/${params.mes}/export?quincena=${q}`;
}

export async function fetchCalculoAri(anio: number): Promise<CalculoAriResponse> {
  return requestJson<CalculoAriResponse>(`${API_BASE}/islr/${anio}/ari`);
}

export async function updateCalculoAri(
  anio: number,
  payload: PerfilAriInput
): Promise<CalculoAriResponse> {
  return requestJson<CalculoAriResponse>(`${API_BASE}/islr/${anio}/ari`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload)
  });
}

export function getPlanillaAriExportUrl(anio: number): string {
  return `${API_BASE}/islr/${anio}/ari/export`;
}

export async function fetchTasaBcvStatus(fechaIso: string): Promise<TasaBcvStatusResponse> {
  return requestJson<TasaBcvStatusResponse>(
    `${API_BASE}/tasas-bcv/status/${encodeURIComponent(fechaIso)}`
  );
}

export async function refreshTasaBcv(fechaIso?: string): Promise<TasaBcvStatusResponse> {
  return requestJson<TasaBcvStatusResponse>(`${API_BASE}/tasas-bcv/refresh`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ fecha_objetivo: fechaIso ?? null })
  });
}

export interface AuthStatusResponse {
  auth_required: boolean;
  authenticated: boolean;
}

export async function fetchAuthStatus(): Promise<AuthStatusResponse> {
  return requestJson<AuthStatusResponse>(`${API_BASE}/auth/status`);
}

export async function loginWithPin(pin: string): Promise<AuthStatusResponse> {
  return requestJson<AuthStatusResponse>(`${API_BASE}/auth/login`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ pin })
  });
}

export async function logoutSession(): Promise<AuthStatusResponse> {
  return requestJson<AuthStatusResponse>(`${API_BASE}/auth/logout`, {
    method: 'POST'
  });
}

export async function fetchUsuarios(): Promise<UsuarioPerfil[]> {
  return requestJson<UsuarioPerfil[]>(`${API_BASE}/usuarios`);
}

export async function createUsuario(params: {
  nombre_completo: string;
  tipo_documento: string;
  cedula: string;
  pin?: string;
}): Promise<UsuarioPerfil> {
  return requestJson<UsuarioPerfil>(`${API_BASE}/usuarios`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      nombre_completo: params.nombre_completo,
      tipo_documento: params.tipo_documento,
      cedula: params.cedula,
      pin: params.pin && params.pin.trim() ? params.pin.trim() : null
    })
  });
}

export async function activarUsuario(params: {
  userId: string;
  pin?: string;
}): Promise<UsuarioPerfil> {
  return requestJson<UsuarioPerfil>(
    `${API_BASE}/usuarios/${encodeURIComponent(params.userId)}/activar`,
    {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        pin: params.pin && params.pin.trim() ? params.pin.trim() : null
      })
    }
  );
}

export async function discardStagedReceipt(stagedToken: string): Promise<void> {
  const controller = new AbortController();
  const timeout = window.setTimeout(() => controller.abort(), 15000);
  try {
    const resp = await fetch(
      `${API_BASE}/facturas/staged/${encodeURIComponent(stagedToken)}`,
      {
        method: 'DELETE',
        credentials: 'include',
        signal: controller.signal
      }
    );
    if (!resp.ok && resp.status !== 204 && resp.status !== 404) {
      throw new Error(`No se pudo descartar el archivo temporal (HTTP ${resp.status}).`);
    }
  } finally {
    window.clearTimeout(timeout);
  }
}

export async function fetchProyectos(): Promise<ProyectoFiscal[]> {
  return requestJson<ProyectoFiscal[]>(`${API_BASE}/proyectos`);
}

export async function createProyecto(params: {
  nombre_proyecto: string;
  nombre_contribuyente: string;
  tipo_documento: string;
  cedula_contribuyente: string;
  nombre_responsable: string;
  regimen_iva?: RegimenIvaEmpresa;
  color_cajita?: ColorCajita;
  pin?: string;
}): Promise<ProyectoFiscal> {
  return requestJson<ProyectoFiscal>(`${API_BASE}/proyectos`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      nombre_proyecto: params.nombre_proyecto,
      nombre_contribuyente: params.nombre_contribuyente,
      tipo_documento: params.tipo_documento,
      cedula_contribuyente: params.cedula_contribuyente,
      nombre_responsable: params.nombre_responsable,
      regimen_iva: params.regimen_iva ?? 'ordinario_mensual',
      color_cajita: params.color_cajita ?? 'emerald',
      pin: params.pin && params.pin.trim() ? params.pin.trim() : null
    })
  });
}

export async function activarProyecto(params: {
  projectId: string;
  pin?: string;
}): Promise<ProyectoFiscal> {
  return requestJson<ProyectoFiscal>(
    `${API_BASE}/proyectos/${encodeURIComponent(params.projectId)}/activar`,
    {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        pin: params.pin && params.pin.trim() ? params.pin.trim() : null
      })
    }
  );
}

export async function deleteProyecto(projectId: string): Promise<void> {
  const controller = new AbortController();
  const timeout = window.setTimeout(() => controller.abort(), 15000);
  try {
    const resp = await fetch(`${API_BASE}/proyectos/${encodeURIComponent(projectId)}`, {
      method: 'DELETE',
      credentials: 'include',
      signal: controller.signal
    });
    if (!resp.ok && resp.status !== 204) {
      let msg = `No se pudo eliminar la cajita (HTTP ${resp.status}).`;
      try {
        const body = (await resp.json()) as { detail?: string };
        if (body.detail) msg = body.detail;
      } catch {
        // Mantiene mensaje por defecto
      }
      throw new Error(msg);
    }
  } finally {
    window.clearTimeout(timeout);
  }
}

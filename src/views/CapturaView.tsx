import { useId, useState, type ChangeEvent } from 'react';
import { QrScannerDialog } from '../components/qr/QrScannerDialog';
import { compressReceiptImage } from '../utils/imageCompression';

interface CapturaViewProps {
  isExtracting: boolean;
  errorMessage: string | null;
  offlineQueuedCount?: number;
  isOnline?: boolean;
  onProcessNextOffline?: () => Promise<void>;
  onUploadFile: (file: File, localPreviewUrl: string | null) => Promise<void>;
  onScanQrPayload?: (rawQr: string) => Promise<void>;
}

/**
 * Crea un PNG válido mínimo (con Magic Bytes reales \x89PNG\r\n\x1a\n) para probar el flujo completo
 * incluso sin tener un ticket físico frente a la cámara.
 */
function buildSyntheticReceiptPngFile(filename: string): File {
  const pngBytes = new Uint8Array([
    0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a, 0x00, 0x00, 0x00, 0x0d, 0x49, 0x48, 0x44,
    0x52, 0x00, 0x00, 0x00, 0x01, 0x00, 0x00, 0x00, 0x01, 0x08, 0x02, 0x00, 0x00, 0x00, 0x90,
    0x77, 0x53, 0xde, 0x00, 0x00, 0x00, 0x0c, 0x49, 0x44, 0x41, 0x54, 0x08, 0xd7, 0x63, 0xf8,
    0xcf, 0xc0, 0x00, 0x00, 0x03, 0x01, 0x01, 0x00, 0x18, 0xdd, 0x8d, 0xb0, 0x00, 0x00, 0x00,
    0x00, 0x49, 0x45, 0x4e, 0x44, 0xae, 0x42, 0x60, 0x82
  ]);
  return new File([pngBytes], filename, { type: 'image/png' });
}

export function CapturaView({
  isExtracting,
  errorMessage,
  offlineQueuedCount = 0,
  isOnline = true,
  onProcessNextOffline,
  onUploadFile,
  onScanQrPayload
}: CapturaViewProps) {
  const cameraInputId = useId();
  const galleryInputId = useId();
  const [selectedName, setSelectedName] = useState<string | null>(null);
  const [sizeNote, setSizeNote] = useState<string | null>(null);
  const [qrOpen, setQrOpen] = useState(false);

  const handleFileChange = async (event: ChangeEvent<HTMLInputElement>) => {
    const rawFile = event.target.files?.[0];
    if (!rawFile) return;
    event.target.value = '';
    setSelectedName(rawFile.name);
    const optimized = await compressReceiptImage(rawFile);
    if (optimized.size < rawFile.size) {
      setSizeNote(
        `${Math.round(rawFile.size / 1024)} KB → ${Math.round(optimized.size / 1024)} KB`
      );
    } else {
      setSizeNote(null);
    }
    const previewUrl = optimized.type.startsWith('image/')
      ? URL.createObjectURL(optimized)
      : null;
    await onUploadFile(optimized, previewUrl);
  };

  return (
    <section aria-labelledby="captura-heading" className="space-y-5">
      <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs">
        <h2 id="captura-heading" className="text-lg font-bold text-slate-900">
          Fotografiar o Subir Comprobante Fiscal
        </h2>
        <p className="mt-1 text-sm text-slate-600">
          Captura tu ticket térmico antes de que se borre la tinta o sube una factura digital PDF.
          Extraemos RIF, alícuotas (Exento, 16%, 8%, IGTF) y verificamos el cuadre con la tasa BCV.
        </p>

        {errorMessage && (
          <div
            role="alert"
            className="mt-4 rounded-xl border border-red-300 bg-red-50 p-3.5 text-sm text-red-900"
          >
            <strong>No se pudo procesar el archivo:</strong> {errorMessage}
          </div>
        )}

        {offlineQueuedCount > 0 && (
          <div
            role="status"
            aria-live="polite"
            className="mt-4 flex flex-wrap items-center justify-between gap-3 rounded-xl border border-amber-300 bg-amber-50 p-3.5 text-xs text-amber-950"
          >
            <span>
              📴 <strong>{offlineQueuedCount} comprobante(s)</strong> guardados localmente en cola
              offline (IndexedDB).
            </span>
            {isOnline && onProcessNextOffline && (
              <button
                type="button"
                disabled={isExtracting}
                onClick={() => void onProcessNextOffline()}
                className="rounded-xl bg-emerald-600 px-3.5 py-2 text-xs font-bold text-white hover:bg-emerald-700 disabled:opacity-60"
              >
                ☁️ Procesar comprobante pendiente
              </button>
            )}
          </div>
        )}

        <div className="mt-5 grid gap-3 sm:grid-cols-2">
          <div>
            <input
              id={cameraInputId}
              name="captura_camara"
              type="file"
              accept="image/*"
              capture="environment"
              disabled={isExtracting}
              onChange={handleFileChange}
              className="visually-hidden"
            />
            <label
              htmlFor={cameraInputId}
              className={`flex min-h-16 cursor-pointer items-center justify-center gap-3 rounded-2xl bg-emerald-600 px-5 py-4 text-center font-bold text-white shadow-sm transition hover:bg-emerald-700 ${
                isExtracting ? 'opacity-60 pointer-events-none' : ''
              }`}
            >
              <span aria-hidden="true" className="text-2xl">
                📸
              </span>
              <span className="text-left">
                <span className="block text-base">Tomar Foto de Factura</span>
                <span className="block text-xs font-normal text-emerald-100">
                  Abre cámara trasera nativa (iPhone / Android)
                </span>
              </span>
            </label>
          </div>

          <div>
            <input
              id={galleryInputId}
              name="subir_archivo"
              type="file"
              accept="image/jpeg,image/png,image/webp,image/heic,application/pdf"
              disabled={isExtracting}
              onChange={handleFileChange}
              className="visually-hidden"
            />
            <label
              htmlFor={galleryInputId}
              className={`flex min-h-16 cursor-pointer items-center justify-center gap-3 rounded-2xl border-2 border-slate-300 bg-slate-50 px-5 py-4 text-center font-semibold text-slate-800 transition hover:bg-slate-100 ${
                isExtracting ? 'opacity-60 pointer-events-none' : ''
              }`}
            >
              <span aria-hidden="true" className="text-2xl">
                📄
              </span>
              <span className="text-left">
                <span className="block text-base">Subir PDF o Foto Guardada</span>
                <span className="block text-xs font-normal text-slate-500">
                  JPEG, PNG, HEIC o Factura Digital PDF (máx. 10 MB)
                </span>
              </span>
            </label>
          </div>
        </div>

        {onScanQrPayload && (
          <div className="mt-3">
            <button
              type="button"
              disabled={isExtracting}
              onClick={() => setQrOpen(true)}
              className="flex w-full items-center justify-center gap-2.5 rounded-2xl border border-slate-800 bg-slate-900 px-4 py-3 text-xs font-bold text-white hover:bg-slate-800 disabled:opacity-60"
            >
              <span aria-hidden="true" className="text-base">
                🔳
              </span>
              <span>Escanear Código QR Fiscal Digital (Providencia SNAT/2026/00093)</span>
            </button>
          </div>
        )}

        {isExtracting && (
          <div
            role="status"
            aria-live="polite"
            className="mt-4 flex items-center gap-3 rounded-xl bg-slate-900 p-3.5 text-sm text-white"
          >
            <span className="inline-block h-4 w-4 animate-spin rounded-full border-2 border-emerald-400 border-t-transparent" />
            <span>
              Analizando comprobante {selectedName ? `(${selectedName})` : ''}{' '}
              {sizeNote ? `[optimizado ${sizeNote}] ` : ''}y verificando aritmética SENIAT...
            </span>
          </div>
        )}
      </div>

      <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs">
        <h3 className="text-sm font-bold uppercase tracking-wide text-slate-500">
          Pruebas Rápidas con Ejemplos Fiscales Venezolanos
        </h3>
        <p className="mt-1 text-xs text-slate-600">
          Carga un ticket simulado para inspeccionar el flujo de Revisión Asistida y el semáforo de
          cuadre (±0.05 Bs.):
        </p>
        <div className="mt-3 grid gap-2.5 sm:grid-cols-3">
          <button
            type="button"
            disabled={isExtracting}
            onClick={() =>
              onUploadFile(
                buildSyntheticReceiptPngFile('__demo_ticket_supermercado_mixto.png'),
                null
              )
            }
            className="rounded-xl border border-slate-200 bg-slate-50 px-3.5 py-3 text-left text-xs font-semibold text-slate-800 hover:bg-slate-100"
          >
            🛒 Supermercado Mixto
            <span className="mt-0.5 block font-normal text-slate-500">
              Exento (E) + Base 16% cuadrado
            </span>
          </button>

          <button
            type="button"
            disabled={isExtracting}
            onClick={() =>
              onUploadFile(buildSyntheticReceiptPngFile('__demo_factura_ropa_digital.png'), null)
            }
            className="rounded-xl border border-slate-200 bg-slate-50 px-3.5 py-3 text-left text-xs font-semibold text-slate-800 hover:bg-slate-100"
          >
            👕 Tienda de Ropa
            <span className="mt-0.5 block font-normal text-slate-500">
              Factura digital 16% con Nro. Control
            </span>
          </button>

          <button
            type="button"
            disabled={isExtracting}
            onClick={() =>
              onUploadFile(buildSyntheticReceiptPngFile('__demo_ticket_descuadre_ocr.png'), null)
            }
            className="rounded-xl border border-amber-300 bg-amber-50/70 px-3.5 py-3 text-left text-xs font-semibold text-amber-950 hover:bg-amber-100/70"
          >
            ⚠️ Ticket con Descuadre
            <span className="mt-0.5 block font-normal text-amber-800">
              Bloquea confirmación hasta corregir
            </span>
          </button>
        </div>
      </div>

      <div className="rounded-2xl border border-slate-200 bg-slate-900 p-4 text-xs text-slate-200">
        <p className="font-semibold text-emerald-400">Consejos para tickets térmicos en Venezuela:</p>
        <ul className="mt-1.5 list-disc space-y-1 pl-4 text-slate-300">
          <li>Asegúrate de que sean legibles el RIF, la Fecha y el serial fiscal `MH` al pie.</li>
          <li>
            Si pagaste en divisas y cobraron <strong>IGTF (3%)</strong>, colócalo en el campo IGTF:
            no suma como IVA deducible.
          </li>
        </ul>
      </div>

      {onScanQrPayload && (
        <QrScannerDialog
          isOpen={qrOpen}
          isProcessing={isExtracting}
          onClose={() => setQrOpen(false)}
          onDetectedQr={async (raw) => {
            setQrOpen(false);
            await onScanQrPayload(raw);
          }}
        />
      )}
    </section>
  );
}

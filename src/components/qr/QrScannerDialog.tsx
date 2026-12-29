import { useCallback, useEffect, useId, useRef, useState, type FormEvent } from 'react';

interface QrScannerDialogProps {
  isOpen: boolean;
  isProcessing: boolean;
  onClose: () => void;
  onDetectedQr: (rawPayload: string) => Promise<void>;
}

interface BarcodeDetectionResult {
  rawValue?: string;
}

interface NativeBarcodeDetector {
  detect: (source: ImageBitmapSource) => Promise<BarcodeDetectionResult[]>;
}

type BarcodeDetectorConstructor = new (options?: {
  formats?: string[];
}) => NativeBarcodeDetector;

const SAMPLE_SENIAT_QR = JSON.stringify({
  rif: 'J-50395274-1',
  razon_social: 'HIPER NEWTONS DIGITAL C.A.',
  factura: '00204510',
  control: '00-00984512',
  fecha: '2026-12-28',
  categoria: 'alimentos',
  exento: '3200.00',
  base16: '5000.00',
  iva16: '800.00',
  total: '9000.00',
  rif_imprenta: 'J-40123456-2',
  url: 'https://verificacion-imprenta.seniat.gob.ve/qr/00204510'
});

export function QrScannerDialog({
  isOpen,
  isProcessing,
  onClose,
  onDetectedQr
}: QrScannerDialogProps) {
  const titleId = useId();
  const payloadInputId = useId();
  const dialogRef = useRef<HTMLDialogElement | null>(null);
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const rafRef = useRef<number | null>(null);

  const [manualQr, setManualQr] = useState('');
  const [cameraError, setCameraError] = useState<string | null>(null);
  const [cameraActive, setCameraActive] = useState(false);

  const stopCamera = useCallback(() => {
    if (rafRef.current !== null) {
      window.cancelAnimationFrame(rafRef.current);
      rafRef.current = null;
    }
    if (streamRef.current) {
      for (const track of streamRef.current.getTracks()) {
        track.stop();
      }
      streamRef.current = null;
    }
    setCameraActive(false);
  }, []);

  useEffect(() => {
    const dialog = dialogRef.current;
    if (!dialog) return;
    if (isOpen && !dialog.open) {
      dialog.showModal();
    } else if (!isOpen && dialog.open) {
      stopCamera();
      dialog.close();
    }
  }, [isOpen, stopCamera]);

  useEffect(() => () => stopCamera(), [stopCamera]);

  const startLiveQrCamera = async () => {
    setCameraError(null);
    const DetectorCtor = (
      window as unknown as { BarcodeDetector?: BarcodeDetectorConstructor }
    ).BarcodeDetector;

    if (!DetectorCtor || !navigator.mediaDevices?.getUserMedia) {
      setCameraError(
        'Tu navegador actual no soporta BarcodeDetector nativo en vivo. Pega el contenido del QR abajo o usa Safari iOS 17.4+ / Chrome Android.'
      );
      return;
    }

    try {
      const detector = new DetectorCtor({ formats: ['qr_code'] });
      const stream = await navigator.mediaDevices.getUserMedia({
        video: { facingMode: 'environment' }
      });
      streamRef.current = stream;
      setCameraActive(true);
      if (videoRef.current) {
        videoRef.current.srcObject = stream;
        await videoRef.current.play();
      }

      const scanFrame = async () => {
        if (!videoRef.current || !streamRef.current) return;
        if (videoRef.current.readyState >= 2) {
          try {
            const codes = await detector.detect(videoRef.current);
            const found = codes.find((c) => c.rawValue && c.rawValue.trim().length > 4);
            if (found?.rawValue) {
              const raw = found.rawValue.trim();
              stopCamera();
              await onDetectedQr(raw);
              return;
            }
          } catch {
            // Continúa escaneando el siguiente frame
          }
        }
        rafRef.current = window.requestAnimationFrame(() => {
          void scanFrame();
        });
      };

      rafRef.current = window.requestAnimationFrame(() => {
        void scanFrame();
      });
    } catch {
      setCameraError('No se pudo acceder a la cámara para escanear el código QR.');
      stopCamera();
    }
  };

  const handleManualSubmit = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    if (!manualQr.trim()) return;
    stopCamera();
    await onDetectedQr(manualQr.trim());
  };

  return (
    <dialog
      ref={dialogRef}
      aria-labelledby={titleId}
      onClose={() => {
        stopCamera();
        onClose();
      }}
      className="m-auto w-full max-w-lg rounded-2xl border border-slate-200 bg-white p-5 text-slate-900 shadow-xl"
    >
      <div className="flex items-start justify-between gap-3">
        <div>
          <h1 id={titleId} className="text-base font-bold text-slate-900">
            Escanear Código QR Fiscal (SNAT/2026/00093)
          </h1>
          <p className="mt-0.5 text-xs text-slate-600">
            Compatible con JSON de imprenta digital, URL HTTPS de verificación o cadena fiscal `|`.
          </p>
        </div>
        <button
          type="button"
          onClick={() => dialogRef.current?.close()}
          aria-label="Cerrar escáner QR"
          className="rounded-lg px-2.5 py-1 text-sm font-bold text-slate-500 hover:bg-slate-100"
        >
          ✕
        </button>
      </div>

      <div className="mt-4 space-y-3">
        {!cameraActive ? (
          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              disabled={isProcessing}
              onClick={() => void startLiveQrCamera()}
              className="flex-1 rounded-xl bg-slate-900 px-4 py-2.5 text-xs font-bold text-white hover:bg-slate-800"
            >
              📷 Activar Cámara Lector QR
            </button>
            <button
              type="button"
              disabled={isProcessing}
              onClick={() => setManualQr(SAMPLE_SENIAT_QR)}
              className="rounded-xl border border-emerald-300 bg-emerald-50 px-3.5 py-2.5 text-xs font-bold text-emerald-900 hover:bg-emerald-100"
            >
              ⚡ Cargar QR Ejemplo SENIAT
            </button>
          </div>
        ) : (
          <div className="space-y-2">
            <video
              ref={videoRef}
              muted
              playsInline
              className="h-56 w-full rounded-xl bg-slate-950 object-cover"
            />
            <button
              type="button"
              onClick={stopCamera}
              className="w-full rounded-xl border border-slate-300 bg-slate-100 py-2 text-xs font-semibold text-slate-800"
            >
              Detener Cámara
            </button>
          </div>
        )}

        {cameraError && (
          <p role="alert" className="rounded-xl bg-amber-50 p-3 text-xs text-amber-900 border border-amber-300">
            {cameraError}
          </p>
        )}

        <form onSubmit={handleManualSubmit} className="space-y-2.5 pt-1">
          <label htmlFor={payloadInputId} className="block text-xs font-semibold text-slate-700">
            Carga útil del QR Fiscal (JSON / URL HTTPS / Cadena `|`):
          </label>
          <textarea
            id={payloadInputId}
            name="qr_payload"
            rows={3}
            required
            value={manualQr}
            onChange={(e) => setManualQr(e.target.value)}
            placeholder='{"rif":"J-50395274-1","factura":"00204510","control":"00-00984512",...}'
            className="w-full rounded-xl border border-slate-300 p-2.5 font-mono text-xs text-slate-900"
          />
          <div className="flex justify-end gap-2">
            <button
              type="button"
              onClick={() => dialogRef.current?.close()}
              className="rounded-xl border border-slate-300 bg-white px-4 py-2 text-xs font-bold text-slate-700 hover:bg-slate-100"
            >
              Cancelar
            </button>
            <button
              type="submit"
              disabled={isProcessing || !manualQr.trim()}
              className="rounded-xl bg-emerald-600 px-4 py-2 text-xs font-bold text-white hover:bg-emerald-700 disabled:opacity-60"
            >
              {isProcessing ? 'Validando QR...' : 'Procesar Código QR'}
            </button>
          </div>
        </form>
      </div>
    </dialog>
  );
}

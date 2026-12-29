const MAX_DIMENSION_PX = 1850;
const COMPRESS_THRESHOLD_BYTES = 450 * 1024;
const JPEG_QUALITY = 0.86;

/**
 * Optimiza fotos grandes tomadas con cámara de iPhone/Android (> 450 KB) reduciéndolas a ~250-350 KB
 * mediante <canvas> para acelerar la subida en redes móviles 4G sin perder nitidez en el OCR térmico.
 * Conserva intactos PDFs, archivos pequeños y fixtures __demo_*.
 */
export async function compressReceiptImage(file: File): Promise<File> {
  if (
    file.name.toLowerCase().startsWith('__demo_') ||
    file.type === 'application/pdf' ||
    file.size <= COMPRESS_THRESHOLD_BYTES ||
    !file.type.startsWith('image/')
  ) {
    return file;
  }

  try {
    const bitmap = await createImageBitmap(file);
    const { width, height } = bitmap;
    const maxSide = Math.max(width, height);
    const scale = maxSide > MAX_DIMENSION_PX ? MAX_DIMENSION_PX / maxSide : 1;
    const targetW = Math.max(1, Math.round(width * scale));
    const targetH = Math.max(1, Math.round(height * scale));

    const canvas = document.createElement('canvas');
    canvas.width = targetW;
    canvas.height = targetH;
    const ctx = canvas.getContext('2d');
    if (!ctx) {
      bitmap.close();
      return file;
    }

    ctx.fillStyle = '#FFFFFF';
    ctx.fillRect(0, 0, targetW, targetH);
    ctx.drawImage(bitmap, 0, 0, targetW, targetH);
    bitmap.close();

    const blob = await new Promise<Blob | null>((resolve) => {
      canvas.toBlob(resolve, 'image/jpeg', JPEG_QUALITY);
    });
    if (!blob || blob.size >= file.size) {
      return file;
    }

    const baseName = file.name.replace(/\.[^.]+$/, '') || 'factura_optimizada';
    return new File([blob], `${baseName}.jpg`, {
      type: 'image/jpeg',
      lastModified: file.lastModified
    });
  } catch {
    // Si el navegador no decodifica un formato exótico (ej. HEIC en Chrome Windows), envía el original al backend
    return file;
  }
}

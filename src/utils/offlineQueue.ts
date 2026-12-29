export interface OfflineQueuedReceipt {
  id: string;
  filename: string;
  mimeType: string;
  blob: Blob;
  queuedAt: string;
}

const DB_NAME = 'factuve_offline_db';
const STORE_NAME = 'pending_receipts';
const DB_VERSION = 1;

function openOfflineDb(): Promise<IDBDatabase> {
  return new Promise((resolve, reject) => {
    const req = indexedDB.open(DB_NAME, DB_VERSION);
    req.onupgradeneeded = () => {
      const db = req.result;
      if (!db.objectStoreNames.contains(STORE_NAME)) {
        db.createObjectStore(STORE_NAME, { keyPath: 'id' });
      }
    };
    req.onsuccess = () => resolve(req.result);
    req.onerror = () => reject(req.error ?? new Error('No se pudo abrir IndexedDB offline.'));
  });
}

export async function enqueueOfflineReceipt(file: File): Promise<OfflineQueuedReceipt> {
  const db = await openOfflineDb();
  const entry: OfflineQueuedReceipt = {
    id: `${Date.now()}-${Math.random().toString(36).slice(2, 8)}`,
    filename: file.name || 'captura_offline.jpg',
    mimeType: file.type || 'image/jpeg',
    blob: file,
    queuedAt: new Date().toISOString()
  };

  await new Promise<void>((resolve, reject) => {
    const tx = db.transaction(STORE_NAME, 'readwrite');
    tx.objectStore(STORE_NAME).put(entry);
    tx.oncomplete = () => resolve();
    tx.onerror = () => reject(tx.error ?? new Error('Error al guardar foto en cola offline.'));
  });
  db.close();
  return entry;
}

export async function listOfflineReceipts(): Promise<OfflineQueuedReceipt[]> {
  if (typeof indexedDB === 'undefined') return [];
  try {
    const db = await openOfflineDb();
    const items = await new Promise<OfflineQueuedReceipt[]>((resolve, reject) => {
      const tx = db.transaction(STORE_NAME, 'readonly');
      const req = tx.objectStore(STORE_NAME).getAll();
      req.onsuccess = () => resolve((req.result as OfflineQueuedReceipt[]) ?? []);
      req.onerror = () => reject(req.error);
    });
    db.close();
    return items.sort((a, b) => a.queuedAt.localeCompare(b.queuedAt));
  } catch {
    return [];
  }
}

export async function removeOfflineReceipt(id: string): Promise<void> {
  const db = await openOfflineDb();
  await new Promise<void>((resolve, reject) => {
    const tx = db.transaction(STORE_NAME, 'readwrite');
    tx.objectStore(STORE_NAME).delete(id);
    tx.oncomplete = () => resolve();
    tx.onerror = () => reject(tx.error);
  });
  db.close();
}

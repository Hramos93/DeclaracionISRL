const CACHE_NAME = 'factuve-shell-v3';
const SHELL_ASSETS = ['/', '/index.html', '/manifest.webmanifest', '/icons/factuve-icon.svg'];

self.addEventListener('install', (event) => {
  event.waitUntil(
    caches.open(CACHE_NAME).then((cache) => cache.addAll(SHELL_ASSETS))
  );
  self.skipWaiting();
});

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches.keys().then((keys) =>
      Promise.all(
        keys.filter((key) => key !== CACHE_NAME).map((oldKey) => caches.delete(oldKey))
      )
    )
  );
  self.clients.claim();
});

self.addEventListener('fetch', (event) => {
  const req = event.request;
  if (req.method !== 'GET') return;

  const url = new URL(req.url);
  // Jamás cachear respuestas privadas de la API (/api/*) por seguridad (01_cybersecurity_engineer)
  if (url.pathname.startsWith('/api/')) return;

  // Assets estáticos con hash de Vite: Cache-First
  if (url.pathname.startsWith('/assets/')) {
    event.respondWith(
      caches.match(req).then(
        (cached) =>
          cached ||
          fetch(req).then((networkResp) => {
            const clone = networkResp.clone();
            caches.open(CACHE_NAME).then((cache) => cache.put(req, clone));
            return networkResp;
          })
      )
    );
    return;
  }

  // Shell HTML y manifiesto: Network-First con fallback a caché para abrir la cámara sin señal
  event.respondWith(
    fetch(req)
      .then((networkResp) => {
        const clone = networkResp.clone();
        caches.open(CACHE_NAME).then((cache) => cache.put(req, clone));
        return networkResp;
      })
      .catch(() => caches.match(req).then((cached) => cached || caches.match('/index.html')))
  );
});

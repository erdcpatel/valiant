// ValiantFlow minimal service worker for PWA installability.
// Strictly bypasses /api/*, WebSockets, and non-GET requests so live runs
// and API calls always hit the backend directly.

self.addEventListener('install', () => {
  self.skipWaiting();
});

self.addEventListener('activate', (event) => {
  event.waitUntil(self.clients.claim());
});

self.addEventListener('fetch', (event) => {
  const { request } = event;
  if (request.method !== 'GET') return;

  const url = new URL(request.url);
  if (
    url.origin !== self.location.origin ||
    url.pathname.startsWith('/api/') ||
    url.pathname === '/api' ||
    url.pathname.startsWith('/docs') ||
    url.pathname.startsWith('/redoc') ||
    url.pathname === '/openapi.json'
  ) {
    return;
  }

  event.respondWith(fetch(request));
});

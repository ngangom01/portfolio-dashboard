/* Offline cache for the portfolio dashboard.
   App shell and the versioned price history: cache first. Latest prices and gold prices: network first, cached copy offline.
   GitHub API calls (your private data) are never cached here. */
const SHELL = 'nexus-shell-v1', DATA = 'nexus-data-v1';
const SHELL_FILES = ['./', 'index.html', 'icon.svg', 'manifest.webmanifest', 'icon-192.png',
  'https://cdnjs.cloudflare.com/ajax/libs/Chart.js/4.4.1/chart.umd.min.js'];
self.addEventListener('install', e => { e.waitUntil(caches.open(SHELL).then(c => c.addAll(SHELL_FILES)).then(() => self.skipWaiting())); });
self.addEventListener('activate', e => { e.waitUntil(caches.keys().then(ks => Promise.all(ks.filter(k => ![SHELL, DATA].includes(k)).map(k => caches.delete(k)))).then(() => self.clients.claim())); });
const key = u => { const x = new URL(u); x.searchParams.delete('t'); return x.toString(); };
async function networkFirst(req, cacheName) {
  const c = await caches.open(cacheName);
  try { const r = await fetch(req); if (r.ok) c.put(key(req.url), r.clone()); return r; }
  catch (e) { const hit = await c.match(key(req.url)); if (hit) return hit; throw e; }
}
async function cacheFirst(req, cacheName, prune) {
  const c = await caches.open(cacheName), hit = await c.match(req.url);
  if (hit) return hit;
  const r = await fetch(req);
  if (r.ok) { if (prune) for (const k of await c.keys()) if (prune(k.url)) c.delete(k); c.put(req.url, r.clone()); }
  return r;
}
self.addEventListener('fetch', e => {
  const req = e.request; if (req.method !== 'GET') return;
  const u = new URL(req.url);
  if (u.hostname === 'api.github.com') return;                                  // private data: always live
  if (u.pathname.endsWith('/data/history.json'))                                // versioned: keep only the current one
    return e.respondWith(cacheFirst(req, DATA, k => k.includes('/data/history.json') && k !== req.url));
  if (u.pathname.endsWith('/data/latest.json') || u.pathname.endsWith('/data/prices.json') || u.pathname.includes('/gold-dashboard/data/'))
    return e.respondWith(networkFirst(req, DATA));
  if (req.mode === 'navigate' || u.pathname.endsWith('/index.html'))
    return e.respondWith(networkFirst(req, SHELL));
  if (u.hostname === 'cdnjs.cloudflare.com' || (u.origin === location.origin && /\.(svg|png|webmanifest)$/.test(u.pathname)))
    return e.respondWith(cacheFirst(req, SHELL));
});

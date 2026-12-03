/* Keeps the screens' files on the device so the dashboard opens with no field station (read-only replica, T-EDGE-10b).
   API answers are never cached here: the pages keep their own last snapshot and say "as of HH:MM". */
const CACHE = 'tt-shell-v1';
self.addEventListener('install', (e) => {
  e.waitUntil(caches.open(CACHE).then((c) => c.addAll(['/', '/checkpoint.html', '/tracker.html'])).then(() => self.skipWaiting()));
});
self.addEventListener('activate', (e) => {
  e.waitUntil(caches.keys().then((keys) => Promise.all(keys.filter((k) => k !== CACHE).map((k) => caches.delete(k)))).then(() => self.clients.claim()));
});
self.addEventListener('fetch', (e) => {
  const url = new URL(e.request.url);
  if (e.request.method !== 'GET' || url.origin !== location.origin || /^\/(app|api|health|docs)/.test(url.pathname)) return;
  // Network first so updates arrive; the cached copy when the station can't be reached.
  e.respondWith(fetch(e.request).then((res) => {
    if (res.ok) { const copy = res.clone(); caches.open(CACHE).then((c) => c.put(e.request, copy)); }
    return res;
  }).catch(() => caches.match(e.request).then((r) => r || caches.match('/'))));
});

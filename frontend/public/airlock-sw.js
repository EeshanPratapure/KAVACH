/*
 * KAVACH AIRLOCK service worker: lets the /airlock vault page open with no network.
 * It caches ONLY the page shell and the app's static, content-hashed scripts and styles.
 * It never caches API responses, packages, capsules or anything decrypted — the plaintext paper
 * exists only in page memory and is never fetched from anywhere.
 */
const CACHE = "kavach-airlock-shell-v1";

self.addEventListener("install", (event) => {
  event.waitUntil(caches.open(CACHE).then((c) => c.add("/airlock")).catch(() => undefined));
  self.skipWaiting();
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches.keys().then((keys) => Promise.all(keys.filter((k) => k.startsWith("kavach-airlock-") && k !== CACHE).map((k) => caches.delete(k))))
      .then(() => self.clients.claim()),
  );
});

self.addEventListener("fetch", (event) => {
  const req = event.request;
  const url = new URL(req.url);
  if (req.method !== "GET" || url.origin !== self.location.origin) return; // API calls go straight to the network

  if (req.mode === "navigate" && url.pathname === "/airlock") {
    // Network first so updates arrive; fall back to the cached shell when offline.
    event.respondWith(
      fetch(req)
        .then((res) => {
          if (res.ok) caches.open(CACHE).then((c) => c.put("/airlock", res.clone()));
          return res;
        })
        .catch(() => caches.match("/airlock").then((r) => r || Response.error())),
    );
    return;
  }

  if (url.pathname.startsWith("/_next/static/") || url.pathname === "/favicon.ico" || url.pathname.startsWith("/icon")) {
    // Content-hashed build files never change: cache first.
    event.respondWith(
      caches.match(req).then((hit) => hit || fetch(req).then((res) => {
        if (res.ok) caches.open(CACHE).then((c) => c.put(req, res.clone()));
        return res;
      })),
    );
  }
});

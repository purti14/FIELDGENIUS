/* FIELDGENIUS Service Worker (Offline-First with Fresh App Assets)
 * - Heavy vendor OCR/PDF binaries (/static/vendor/): Cache-first for instant offline speed.
 * - App shell HTML, CSS, JS, and i18n JSON dictionaries: Network-first with automatic
 *   cache update and instant cache fallback when offline (prevents stale EN/HI dictionaries).
 * - /api/* and /uploads/*: Never serve stale cached API responses.
 */

const CACHE_NAME = "fieldgenius-shell-v11";

const APP_SHELL_ASSETS = [
  "/",
  "/inspect",
  "/history",
  "/knowledge",
  "/static/css/styles.css",
  "/static/manifest.json",
  "/static/icon.svg",
  "/static/i18n/languages.json",
  "/static/i18n/en.json",
  "/static/i18n/hi.json",
  "/static/js/storage_idb.js",
  "/static/js/i18n.js",
  "/static/js/translations_ui.js",
  "/static/js/pdf_local.js",
  "/static/js/sync.js",
  "/static/js/network.js",
  "/static/js/dashboard.js",
  "/static/js/compare.js",
  "/static/js/camera.js",
  "/static/js/audio_recorder.js",
  "/static/js/ocr.js",
  "/static/js/inspect.js",
  "/static/js/history.js",
  "/static/js/knowledge.js",
  "/static/vendor/tesseract/tesseract.min.js",
  "/static/vendor/tesseract/worker.min.js",
  "/static/vendor/tesseract/tesseract-core-lstm.wasm.js",
  "/static/vendor/tesseract/tesseract-core-simd-lstm.wasm.js",
  "/static/vendor/tesseract/tesseract-core-lstm.wasm",
  "/static/vendor/tesseract/tesseract-core-simd-lstm.wasm",
  "/static/vendor/tesseract/eng.traineddata.gz",
  "/static/vendor/tesseract/hin.traineddata.gz",
  "/static/vendor/jspdf/jspdf.umd.min.js"
];

self.addEventListener("install", (event) => {
  event.waitUntil(
    caches.open(CACHE_NAME).then((cache) => cache.addAll(APP_SHELL_ASSETS))
  );
  self.skipWaiting();
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches.keys().then((keys) =>
      Promise.all(
        keys
          .filter((key) => key !== CACHE_NAME)
          .map((oldKey) => caches.delete(oldKey))
      )
    )
  );
  self.clients.claim();
});

self.addEventListener("fetch", (event) => {
  const request = event.request;
  if (request.method !== "GET") {
    return;
  }

  const url = new URL(request.url);

  // Never cache live API or dynamic upload endpoints.
  if (url.pathname.startsWith("/api/") || url.pathname.startsWith("/uploads/")) {
    return;
  }

  // Heavy immutable vendor binaries (Tesseract WASM, traineddata.gz, jsPDF): Cache-first.
  if (url.pathname.startsWith("/static/vendor/")) {
    event.respondWith(
      caches.match(request).then((cached) => {
        if (cached) return cached;
        return fetch(request).then((response) => {
          if (response && response.status === 200 && url.origin === self.location.origin) {
            const copy = response.clone();
            caches.open(CACHE_NAME).then((cache) => cache.put(request, copy));
          }
          return response;
        });
      })
    );
    return;
  }

  // HTML navigations, i18n JSON dictionaries, CSS, and JS: Network-first, cache fallback offline.
  event.respondWith(
    fetch(request)
      .then((response) => {
        if (response && response.status === 200 && url.origin === self.location.origin) {
          const copy = response.clone();
          caches.open(CACHE_NAME).then((cache) => cache.put(request, copy));
        }
        return response;
      })
      .catch(() =>
        caches
          .match(url.pathname)
          .then((cached) => cached || caches.match(request))
          .then((cached) => {
            if (cached) return cached;
            if (request.mode === "navigate") return caches.match("/");
            return new Response("", { status: 503, statusText: "Offline" });
          })
      )
  );
});

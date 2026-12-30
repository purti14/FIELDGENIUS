/* FIELDGENIUS Service Worker (Offline-First Navigation & Asset Shell)
 * Version: fieldgenius-shell-v14
 *
 * Caching Architecture:
 * - Navigation requests (/, /inspect, /history, /knowledge and query variants):
 *   Network-first with automatic cache refresh; when a cached page already exists,
 *   a 4.5s timeout prevents Render Free cold starts from blocking offline-capable UI.
 *   Never caches /login, /register, /logout, or redirected auth pages.
 * - Heavy immutable vendor OCR/PDF binaries (/static/vendor/) and bundled fonts (/static/fonts/):
 *   Cache-first (ignoreSearch: true) for instant offline Tesseract.js & jsPDF.
 * - App shell CSS, JS, and i18n JSON dictionaries:
 *   Network-first with automatic cache update and ignoreSearch cache fallback.
 * - /api/* and /uploads/*:
 *   Never serve stale cached API responses (handled by IndexedDB offline layer).
 */

const CACHE_NAME = "fieldgenius-shell-v14";
const NAV_COLD_START_TIMEOUT_MS = 4500;

const CORE_NAV_ROUTES = [
  "/",
  "/inspect",
  "/history",
  "/knowledge",
];

const AUTH_PATHS = new Set(["/login", "/register", "/logout"]);

const APP_SHELL_ASSETS = [
  ...CORE_NAV_ROUTES,
  "/favicon.ico",
  "/static/css/styles.css",
  "/static/manifest.json",
  "/static/icon.svg",
  "/static/brand/logo-symbol.svg",
  "/static/brand/logo-symbol-dark.svg",
  "/static/brand/logo-horizontal-light.svg",
  "/static/brand/logo-horizontal-dark.svg",
  "/static/brand/icon-192.png",
  "/static/brand/icon-512.png",
  "/static/i18n/languages.json",
  "/static/i18n/en.json",
  "/static/i18n/hi.json",
  "/static/js/theme.js",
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
  "/static/vendor/jspdf/jspdf.umd.min.js",
];

function isAuthRedirect(response) {
  if (!response || !response.redirected || !response.url) return false;
  try {
    const finalPath = new URL(response.url).pathname;
    return AUTH_PATHS.has(finalPath);
  } catch (_err) {
    return false;
  }
}

async function precacheAll() {
  const cache = await caches.open(CACHE_NAME);
  const failures = [];

  await Promise.all(
    APP_SHELL_ASSETS.map(async (assetUrl) => {
      try {
        const req = new Request(assetUrl, { cache: "reload", credentials: "same-origin" });
        const resp = await fetch(req);
        if (!resp || !resp.ok) {
          throw new Error(`HTTP ${resp ? resp.status : "network"}`);
        }
        if (isAuthRedirect(resp)) {
          throw new Error("Redirected to login during precache");
        }
        await cache.put(assetUrl, resp);
      } catch (err) {
        failures.push({ assetUrl, error: err ? err.message : String(err) });
      }
    })
  );

  // Core navigation routes are mandatory for offline reliability
  const coreFailures = failures.filter((f) => CORE_NAV_ROUTES.includes(f.assetUrl));
  if (coreFailures.length > 0) {
    console.error("[FIELDGENIUS SW] Core route precache failed:", coreFailures);
    throw new Error("Core navigation routes could not be precached.");
  }
  if (failures.length > 0) {
    console.warn("[FIELDGENIUS SW] Non-critical asset precache skipped:", failures);
  }
}

self.addEventListener("install", (event) => {
  event.waitUntil(precacheAll());
  self.skipWaiting();
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches
      .keys()
      .then((keys) =>
        Promise.all(
          keys
            .filter((key) => key !== CACHE_NAME)
            .map((oldKey) => caches.delete(oldKey))
        )
      )
      .then(() => self.clients.claim())
  );
});

async function matchFromCache(request, pathname) {
  const cache = await caches.open(CACHE_NAME);
  return (
    (await cache.match(request)) ||
    (await cache.match(pathname)) ||
    (await cache.match(request, { ignoreSearch: true })) ||
    (await caches.match(pathname)) ||
    (await caches.match(request, { ignoreSearch: true }))
  );
}

async function handleNavigationRequest(request, pathname) {
  const cachedFallback =
    (await matchFromCache(request, pathname)) ||
    (await matchFromCache(new Request("/"), "/"));

  const networkPromise = fetch(request).then(async (response) => {
    if (response && response.status === 200 && !isAuthRedirect(response)) {
      const cache = await caches.open(CACHE_NAME);
      cache.put(pathname, response.clone()).catch(() => {});
    }
    return response;
  });

  // If we already have a cached shell, race against a cold-start timeout so sleeping cloud hosts never hang UX
  if (cachedFallback) {
    let timeoutId;
    const timeoutPromise = new Promise((_, reject) => {
      timeoutId = setTimeout(() => reject(new Error("nav_timeout")), NAV_COLD_START_TIMEOUT_MS);
    });
    try {
      const response = await Promise.race([networkPromise, timeoutPromise]);
      clearTimeout(timeoutId);
      return response;
    } catch (_err) {
      clearTimeout(timeoutId);
      // Let background network refresh finish silently if it wakes up
      networkPromise.catch(() => {});
      return cachedFallback;
    }
  }

  try {
    return await networkPromise;
  } catch (_err) {
    return new Response(
      "<!doctype html><meta charset='utf-8'><title>FIELDGENIUS Offline</title><body style='font-family:sans-serif;background:#F3F1E9;color:#252824;padding:24px;'><h2>FIELDGENIUS — Offline Cache Unavailable</h2><p>Connect once online to cache the application shell for offline use.</p></body>",
      { status: 503, headers: { "Content-Type": "text/html; charset=utf-8" } }
    );
  }
}

self.addEventListener("fetch", (event) => {
  const request = event.request;
  if (request.method !== "GET") {
    return;
  }

  const url = new URL(request.url);
  if (url.origin !== self.location.origin) {
    return;
  }

  // Never cache live API, dynamic media uploads, or authentication routes.
  if (
    url.pathname.startsWith("/api/") ||
    url.pathname.startsWith("/uploads/") ||
    AUTH_PATHS.has(url.pathname)
  ) {
    return;
  }

  // 1. Navigation requests (HTML pages including query routes like /knowledge?asset=COMP-X500)
  if (request.mode === "navigate") {
    event.respondWith(handleNavigationRequest(request, url.pathname));
    return;
  }

  // 2. Heavy immutable vendor binaries & bundled fonts: Cache-first.
  if (url.pathname.startsWith("/static/vendor/") || url.pathname.startsWith("/static/fonts/")) {
    event.respondWith(
      matchFromCache(request, url.pathname).then((cached) => {
        if (cached) return cached;
        return fetch(request).then(async (response) => {
          if (response && response.status === 200) {
            const cache = await caches.open(CACHE_NAME);
            cache.put(url.pathname, response.clone()).catch(() => {});
          }
          return response;
        });
      })
    );
    return;
  }

  // 3. App shell CSS, JS, i18n JSON, icons, manifest: Network-first with ignoreSearch cache fallback.
  event.respondWith(
    fetch(request)
      .then(async (response) => {
        if (response && response.status === 200) {
          const cache = await caches.open(CACHE_NAME);
          cache.put(url.pathname, response.clone()).catch(() => {});
        }
        return response;
      })
      .catch(async () => {
        const cached = await matchFromCache(request, url.pathname);
        if (cached) return cached;
        return new Response("", { status: 503, statusText: "Offline" });
      })
  );
});

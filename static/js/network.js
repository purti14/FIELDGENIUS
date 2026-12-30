/**
 * FIELDGENIUS Network Monitor, Service Worker Lifecycle & Pending Sync Counter
 * Keeps offline-first caching and IndexedDB hydration active underneath while
 * exposing transparent Service Worker diagnostics when registration fails.
 */

(function () {
  const statusPill = document.getElementById("fg-status-pill");
  const statusText = document.getElementById("fg-status-text");
  const pendingCountEl = document.getElementById("fg-pending-count");
  const syncBadgeEl = document.getElementById("fg-sync-badge");
  const connLabelEl = document.getElementById("fg-connection-label");

  let serverReachable = false;
  let lastState = "online";

  const swDiagnostics = {
    isSecureContext: Boolean(window.isSecureContext),
    apiAvailable: "serviceWorker" in navigator,
    hasRegister: Boolean(
      "serviceWorker" in navigator &&
        navigator.serviceWorker &&
        typeof navigator.serviceWorker.register === "function"
    ),
    hasGetRegistrations: Boolean(
      "serviceWorker" in navigator &&
        navigator.serviceWorker &&
        typeof navigator.serviceWorker.getRegistrations === "function"
    ),
    state: "initializing",
    scope: null,
    controlled: Boolean(
      "serviceWorker" in navigator &&
        navigator.serviceWorker &&
        navigator.serviceWorker.controller
    ),
    errorName: null,
    errorMessage: null,
    reason: null,
  };
  window.FG_SW_STATUS = swDiagnostics;

  function tr(key, fallback) {
    return window.FG_I18N ? window.FG_I18N.t(key, fallback) : fallback;
  }

  function renderConnectionUI(isOffline) {
    lastState = isOffline ? "offline" : "online";
    if (statusPill && statusText) {
      statusPill.hidden = !isOffline;
      statusPill.classList.remove("fg-status-pill--local", "fg-status-pill--online");
      statusPill.classList.add("fg-status-pill--offline");
      statusText.textContent = tr("status.offline_short", "Offline");
    }
    if (connLabelEl) {
      connLabelEl.textContent = isOffline
        ? tr("status.offline_short", "OFFLINE")
        : tr("status.ready_short", "ONLINE");
    }
  }

  async function refreshPendingBadge() {
    if (!window.FG_STORAGE) return;
    try {
      const count = await window.FG_STORAGE.getPendingSyncCount();
      if (pendingCountEl) pendingCountEl.textContent = String(count);
      if (syncBadgeEl) {
        syncBadgeEl.classList.toggle("has-pending", count > 0);
      }
      const statPending = document.getElementById("fg-stat-pending");
      if (statPending) statPending.textContent = String(count);
    } catch (_err) {
      // Ignore if IndexedDB unavailable
    }
  }

  async function registerServiceWorker() {
    if (!swDiagnostics.apiAvailable || !swDiagnostics.hasRegister) {
      swDiagnostics.state = "unsupported";
      swDiagnostics.reason = window.isSecureContext
        ? "service_worker_api_unavailable"
        : "insecure_context";
      console.warn(
        "[FIELDGENIUS SW] Service Worker API unavailable.",
        {
          origin: window.location.origin,
          isSecureContext: window.isSecureContext,
          hasServiceWorker: swDiagnostics.apiAvailable,
          hasRegister: swDiagnostics.hasRegister,
          hasGetRegistrations: swDiagnostics.hasGetRegistrations,
        }
      );
      return null;
    }

    try {
      const registration = await navigator.serviceWorker.register("/sw.js", {
        scope: "/",
        updateViaCache: "none",
      });
      swDiagnostics.scope = registration.scope;
      swDiagnostics.state = registration.active
        ? registration.active.state
        : registration.installing
          ? registration.installing.state
          : registration.waiting
            ? registration.waiting.state
            : "registered";
      swDiagnostics.controlled = Boolean(navigator.serviceWorker.controller);
      swDiagnostics.errorName = null;
      swDiagnostics.errorMessage = null;
      swDiagnostics.reason = null;

      registration.addEventListener("updatefound", () => {
        const worker = registration.installing;
        if (!worker) return;
        worker.addEventListener("statechange", () => {
          swDiagnostics.state = worker.state;
          swDiagnostics.controlled = Boolean(navigator.serviceWorker.controller);
        });
      });

      navigator.serviceWorker.addEventListener("controllerchange", () => {
        swDiagnostics.controlled = Boolean(navigator.serviceWorker.controller);
        swDiagnostics.state = "activated";
      });

      return registration;
    } catch (err) {
      const errName = (err && err.name) || "Error";
      const errMsg = (err && err.message) || String(err);
      swDiagnostics.state = "failed";
      swDiagnostics.errorName = errName;
      swDiagnostics.errorMessage = errMsg;

      const isCertTrustIssue =
        window.location.protocol === "https:" &&
        (errName === "SecurityError" ||
          /ssl|certificate|script/i.test(errMsg));

      swDiagnostics.reason = isCertTrustIssue
        ? "untrusted_tls_certificate"
        : "registration_failed";

      console.error(
        "[FIELDGENIUS SW] Registration failed:",
        errName,
        errMsg,
        isCertTrustIssue
          ? "(Hint: Chrome blocks Service Workers on untrusted self-signed HTTPS certificates. Use a trusted HTTPS certificate, a locally trusted dev CA cert, or localhost/adb reverse.)"
          : ""
      );
      return null;
    }
  }

  async function hydrateOfflineCache() {
    if (!window.FG_STORAGE) return;
    try {
      const resp = await fetch("/api/bootstrap", { cache: "no-store" });
      if (!resp.ok) return;
      const data = await resp.json();
      await window.FG_STORAGE.cacheBootstrapData(data);
    } catch (_err) {
      // Expected when offline
    }
  }

  async function refreshConnectivity() {
    await refreshPendingBadge();

    if (!navigator.onLine) {
      serverReachable = false;
      renderConnectionUI(true);
      window.FG_ONLINE_STATE = { online: false, serverReachable: false };
      return;
    }

    try {
      const controller = new AbortController();
      const timer = setTimeout(() => controller.abort(), 10000);
      const response = await fetch("/api/health", {
        cache: "no-store",
        signal: controller.signal,
      });
      clearTimeout(timer);

      if (!response.ok) throw new Error(`HTTP ${response.status}`);
      const health = await response.json();
      serverReachable = true;
      renderConnectionUI(false);
      window.FG_ONLINE_STATE = {
        online: true,
        serverReachable: true,
        health,
      };
      if (!health.auth_required || health.authenticated) {
        hydrateOfflineCache();
      }
    } catch (_err) {
      serverReachable = false;
      renderConnectionUI(true);
      window.FG_ONLINE_STATE = { online: false, serverReachable: false };
    }
  }

  window.FG_NETWORK = {
    isServerReachable: () => serverReachable,
    refresh: refreshConnectivity,
    getServiceWorkerStatus: () => Object.assign({}, swDiagnostics),
  };

  window.addEventListener("online", refreshConnectivity);
  window.addEventListener("offline", refreshConnectivity);
  window.addEventListener("fg:storage-updated", refreshPendingBadge);
  window.addEventListener("fg:language-changed", () =>
    renderConnectionUI(lastState === "offline")
  );

  document.addEventListener("DOMContentLoaded", async () => {
    registerServiceWorker();
    if (window.FG_I18N && window.FG_I18N.ready) await window.FG_I18N.ready;
    refreshConnectivity();
    setInterval(refreshConnectivity, 25000);
  });
})();

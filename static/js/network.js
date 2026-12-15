/**
 * FIELDGENIUS Network Monitor, Service Worker Registration & Pending Sync Counter
 * Keeps offline-first caching and IndexedDB hydration active underneath while
 * presenting a clean, non-technical status experience in the UI.
 */

(function () {
  const statusPill = document.getElementById("fg-status-pill");
  const statusText = document.getElementById("fg-status-text");
  const pendingCountEl = document.getElementById("fg-pending-count");
  const syncBadgeEl = document.getElementById("fg-sync-badge");
  const connLabelEl = document.getElementById("fg-connection-label");

  let serverReachable = false;
  let lastState = "online";

  function tr(key, fallback) {
    return window.FG_I18N ? window.FG_I18N.t(key, fallback) : fallback;
  }

  function renderConnectionUI(isOffline) {
    lastState = isOffline ? "offline" : "online";
    if (statusPill && statusText) {
      // Only surface topbar pill when Offline (no developer-facing "LOCAL • OFFLINE-FIRST" label)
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

  function registerServiceWorker() {
    if (!("serviceWorker" in navigator)) return;
    navigator.serviceWorker.register("/sw.js", { scope: "/" }).catch(() => {});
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
      const timer = setTimeout(() => controller.abort(), 3000);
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
      hydrateOfflineCache();
    } catch (_err) {
      serverReachable = false;
      renderConnectionUI(true);
      window.FG_ONLINE_STATE = { online: false, serverReachable: false };
    }
  }

  window.FG_NETWORK = {
    isServerReachable: () => serverReachable,
    refresh: refreshConnectivity,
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

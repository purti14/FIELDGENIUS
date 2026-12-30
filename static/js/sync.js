/**
 * FIELDGENIUS Duplicate-Safe Offline-to-Server Synchronization Engine
 * - Single-flight lock prevents overlapping double-sync runs.
 * - Sends queued IndexedDB records idempotently by client_uuid to POST /api/sync/inspection.
 * - Preserves records safely in IndexedDB & sync_queue whenever network fails or interrupts.
 * - Automatically retries on reconnect (`online` event) and supports manual Sync Now click.
 */

window.FG_SYNC = (function () {
  let syncing = false;

  function tr(key, fallback) {
    return window.FG_I18N ? window.FG_I18N.t(key, fallback) : fallback;
  }

  async function syncPendingRecords(options = {}) {
    const { silent = false } = options;
    if (syncing || !window.FG_STORAGE) {
      return { synced: 0, failed: 0, skipped: true };
    }

    const queueItems = await window.FG_STORAGE.getPendingQueueItems();
    if (!queueItems.length) {
      if (!silent) {
        window.FG_STORAGE.showToast(tr("sync.none_pending", "All inspections are already synchronized."));
      }
      return { synced: 0, failed: 0 };
    }

    if (!navigator.onLine) {
      if (!silent) {
        window.FG_STORAGE.showToast(
          tr("sync.offline_wait", "Offline — pending records are preserved locally and will sync when connected.")
        );
      }
      return { synced: 0, failed: queueItems.length, offline: true };
    }

    syncing = true;
    const syncBadge = document.getElementById("fg-sync-badge");
    if (syncBadge) syncBadge.setAttribute("aria-busy", "true");

    let syncedCount = 0;
    let failedCount = 0;
    let authExpired = false;

    try {
      // Quick reachability check before uploading binary blobs
      const ping = await fetch("/api/sync/status", { cache: "no-store" });
      if (ping.status === 401) {
        authExpired = true;
        throw new Error("AUTH_REQUIRED");
      }
      if (!ping.ok) throw new Error(`Server unavailable (${ping.status})`);

      for (const qItem of queueItems) {
        const record = await window.FG_STORAGE.getInspectionByUuid(qItem.client_uuid);
        if (!record) {
          // Orphaned queue pointer without record — clean safely
          await window.FG_STORAGE.markSynced(qItem.client_uuid, null);
          continue;
        }

        try {
          const formData = new FormData();
          formData.append("client_uuid", record.client_uuid);
          formData.append("asset_tag", record.asset_tag || "UNIDENTIFIED");
          formData.append("inspector_name", record.inspector_name || "Field Technician");
          formData.append("captured_at", record.captured_at || new Date().toISOString());
          formData.append("created_offline", record.created_offline ? "1" : "0");
          formData.append("ocr_text", record.ocr_text || "");
          formData.append("ocr_language", record.ocr_language || "eng");
          formData.append("observation_language", record.observation_language || "en");
          formData.append("voice_transcript", record.voice_transcript || "");
          formData.append("manual_notes", record.manual_notes || "");
          formData.append("inspector_assessment", record.inspector_assessment || "monitor");
          formData.append("corrective_action", record.corrective_action || "");
          formData.append("audio_mime_type", record.audio_mime_type || "");
          formData.append("is_sample", window.FG_STORAGE.isSampleRecord(record) ? "1" : "0");

          if (record.translated_notes && Object.keys(record.translated_notes).length > 0) {
            formData.append("translated_notes_json", JSON.stringify(record.translated_notes));
          }
          if (record.gemini_observations) {
            formData.append("gemini_observations_json", JSON.stringify(record.gemini_observations));
          }
          if (record.image_blob instanceof Blob) {
            formData.append("image", record.image_blob, `${record.asset_tag || "capture"}.jpg`);
          }
          if (record.audio_blob instanceof Blob) {
            formData.append("audio", record.audio_blob, `${record.asset_tag || "audio"}.webm`);
          }

          const resp = await fetch("/api/sync/inspection", {
            method: "POST",
            body: formData,
          });
          if (resp.status === 401) {
            authExpired = true;
            break;
          }
          const data = await resp.json();

          if (!resp.ok || data.client_uuid !== record.client_uuid) {
            throw new Error(data.error || `HTTP ${resp.status}`);
          }

          // Remove from sync_queue ONLY after explicit server confirmation
          await window.FG_STORAGE.markSynced(record.client_uuid, data.inspection);
          syncedCount += 1;
        } catch (itemErr) {
          failedCount += 1;
          await window.FG_STORAGE.recordSyncFailure(
            record.client_uuid,
            itemErr.message || "Sync interrupted"
          );
        }
      }
    } catch (_serverErr) {
      failedCount = queueItems.length - syncedCount;
    } finally {
      syncing = false;
      if (syncBadge) syncBadge.removeAttribute("aria-busy");
    }

    if (authExpired) {
      if (!silent) {
        window.FG_STORAGE.showToast(
          tr(
            "sync.auth_expired",
            "Session expired — sign in to synchronize pending records (saved safely offline)."
          )
        );
      }
      return { synced: syncedCount, failed: queueItems.length - syncedCount, authRequired: true };
    }

    if (syncedCount > 0) {
      window.FG_STORAGE.showToast(
        `${tr("sync.done", "Synchronized inspections safely:")} ${syncedCount}`
      );
    } else if (failedCount > 0 && !silent) {
      window.FG_STORAGE.showToast(
        tr("sync.failed_preserved", "Sync paused — pending records remain safely preserved offline.")
      );
    }

    return { synced: syncedCount, failed: failedCount };
  }

  function init() {
    const syncBtn = document.getElementById("fg-sync-badge");
    if (syncBtn) {
      syncBtn.addEventListener("click", () => {
        syncPendingRecords({ silent: false });
      });
    }

    // Auto-sync queued offline records as soon as connectivity returns
    window.addEventListener("online", () => {
      setTimeout(() => syncPendingRecords({ silent: false }), 800);
    });
  }

  document.addEventListener("DOMContentLoaded", init);

  return {
    syncPendingRecords,
    isSyncing: () => syncing,
  };
})();

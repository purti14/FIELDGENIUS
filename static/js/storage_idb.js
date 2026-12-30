/**
 * FIELDGENIUS Offline-First IndexedDB Storage Layer
 * Stores inspection records (with image & audio Blobs), pending sync queue,
 * and local mirrors of registered assets and Industrial Knowledge Memory playbooks.
 *
 * Data Integrity Guarantee:
 *  - Original technician observations, observation_language, audio_blob, and
 *    voice_transcript are preserved untouched.
 *  - Optional translations are stored separately under translated_notes.
 *  - Pending records stay in sync_queue until confirmed server sync.
 */

window.FG_STORAGE = (function () {
  const DB_NAME = "fieldgenius_offline_v1";
  const DB_VERSION = 1;

  let dbPromise = null;

  function open() {
    if (dbPromise) return dbPromise;

    dbPromise = new Promise((resolve, reject) => {
      if (!("indexedDB" in window)) {
        reject(new Error("IndexedDB is not supported in this browser."));
        return;
      }

      const req = indexedDB.open(DB_NAME, DB_VERSION);

      req.onupgradeneeded = (event) => {
        const db = event.target.result;

        if (!db.objectStoreNames.contains("inspections")) {
          const store = db.createObjectStore("inspections", {
            keyPath: "client_uuid",
          });
          store.createIndex("asset_tag", "asset_tag", { unique: false });
          store.createIndex("captured_at", "captured_at", { unique: false });
          store.createIndex("sync_status", "sync_status", { unique: false });
        }

        if (!db.objectStoreNames.contains("sync_queue")) {
          const q = db.createObjectStore("sync_queue", {
            keyPath: "client_uuid",
          });
          q.createIndex("queued_at", "queued_at", { unique: false });
        }

        if (!db.objectStoreNames.contains("assets_cache")) {
          db.createObjectStore("assets_cache", { keyPath: "asset_tag" });
        }

        if (!db.objectStoreNames.contains("knowledge_cache")) {
          db.createObjectStore("knowledge_cache", { keyPath: "id" });
        }
      };

      req.onsuccess = () => resolve(req.result);
      req.onerror = () => reject(req.error);
    });

    return dbPromise;
  }

  function generateUuid() {
    if (window.crypto && typeof window.crypto.randomUUID === "function") {
      return window.crypto.randomUUID();
    }
    return "fg-" + Date.now().toString(36) + "-" + Math.random().toString(36).slice(2, 10);
  }

  function txDone(tx) {
    return new Promise((resolve, reject) => {
      tx.oncomplete = () => resolve();
      tx.onerror = () => reject(tx.error);
      tx.onabort = () => reject(tx.error || new Error("Transaction aborted"));
    });
  }

  function reqToPromise(req) {
    return new Promise((resolve, reject) => {
      req.onsuccess = () => resolve(req.result);
      req.onerror = () => reject(req.error);
    });
  }

  async function saveInspection(record) {
    const db = await open();
    const nowIso = new Date().toISOString();
    const clientUuid = record.client_uuid || generateUuid();

    const cleanRecord = {
      client_uuid: clientUuid,
      asset_tag: (record.asset_tag || "").trim().toUpperCase(),
      inspector_name: (record.inspector_name || "Field Technician").trim(),
      captured_at: record.captured_at || nowIso,
      synced_at: null,
      sync_status: "pending_sync",
      created_offline: Boolean(record.created_offline),

      image_blob: record.image_blob || null,
      image_mime_type: record.image_mime_type || "",
      image_url: record.image_url || "",
      annotated_image_url: record.annotated_image_url || "",
      comparison_diff_url: record.comparison_diff_url || "",
      audio_blob: record.audio_blob || null,
      audio_mime_type: record.audio_mime_type || "",
      audio_url: record.audio_url || "",

      // Immutable original technician inputs
      ocr_text: record.ocr_text || "",
      ocr_language: record.ocr_language || "eng",
      observation_language: record.observation_language || "en",
      voice_transcript: record.voice_transcript || "",
      manual_notes: record.manual_notes || "",
      observation_provenance: record.observation_provenance || {
        audio_recorded: Boolean(record.audio_blob),
        transcribed: false,
        manual_text: Boolean((record.manual_notes || "").trim()),
        translated: false,
      },
      translated_notes: record.translated_notes || {},

      // Strictly separated 3-tier analysis fields
      local_cv_indicators: record.local_cv_indicators || null,
      local_model_predictions: record.local_model_predictions || null,
      gemini_observations: record.gemini_observations || null,

      inspector_assessment: record.inspector_assessment || "monitor",
      corrective_action: record.corrective_action || "",
      is_sample: Boolean(record.is_sample),
    };

    const tx = db.transaction(["inspections", "sync_queue"], "readwrite");
    tx.objectStore("inspections").put(cleanRecord);
    tx.objectStore("sync_queue").put({
      client_uuid: clientUuid,
      asset_tag: cleanRecord.asset_tag,
      queued_at: nowIso,
      attempts: 0,
      last_error: null,
    });

    await txDone(tx);
    window.dispatchEvent(new CustomEvent("fg:storage-updated"));
    return cleanRecord;
  }

  async function markSynced(clientUuid, serverInspection) {
    const db = await open();
    const tx = db.transaction(["inspections", "sync_queue"], "readwrite");
    const store = tx.objectStore("inspections");
    const existing = await reqToPromise(store.get(clientUuid));

    if (existing) {
      const merged = Object.assign({}, existing, {
        sync_status: "synced",
        synced_at: serverInspection?.synced_at || new Date().toISOString(),
        image_url: serverInspection?.image_url || existing.image_url || "",
        annotated_image_url:
          serverInspection?.annotated_image_url || existing.annotated_image_url || "",
        comparison_diff_url:
          serverInspection?.comparison_diff_url || existing.comparison_diff_url || "",
        audio_url: serverInspection?.audio_url || existing.audio_url || "",
        local_cv_indicators:
          serverInspection?.local_cv_indicators || existing.local_cv_indicators || null,
        local_model_predictions:
          serverInspection?.local_model_predictions || existing.local_model_predictions || null,
        gemini_observations:
          serverInspection?.gemini_observations || existing.gemini_observations || null,
      });
      store.put(merged);
    }

    tx.objectStore("sync_queue").delete(clientUuid);
    await txDone(tx);
    window.dispatchEvent(new CustomEvent("fg:storage-updated"));
  }

  async function addSeparateTranslation(clientUuid, lang, text, source = "technician_translation") {
    const db = await open();
    const tx = db.transaction("inspections", "readwrite");
    const store = tx.objectStore("inspections");
    const existing = await reqToPromise(store.get(clientUuid));
    if (existing) {
      const translations = Object.assign({}, existing.translated_notes || {});
      translations[lang] = {
        text,
        source,
        updated_at: new Date().toISOString(),
      };
      existing.translated_notes = translations;
      existing.observation_provenance = Object.assign({}, existing.observation_provenance || {}, {
        translated: true,
      });
      store.put(existing);
    }
    await txDone(tx);
    window.dispatchEvent(new CustomEvent("fg:storage-updated"));
  }

  async function removeSeparateTranslation(clientUuid, lang) {
    const db = await open();
    const tx = db.transaction("inspections", "readwrite");
    const store = tx.objectStore("inspections");
    const existing = await reqToPromise(store.get(clientUuid));
    if (existing && existing.translated_notes) {
      const translations = Object.assign({}, existing.translated_notes);
      delete translations[lang];
      existing.translated_notes = translations;
      existing.observation_provenance = Object.assign({}, existing.observation_provenance || {}, {
        translated: Object.keys(translations).length > 0,
      });
      store.put(existing);
    }
    await txDone(tx);
    window.dispatchEvent(new CustomEvent("fg:storage-updated"));
  }

  async function getAllInspections() {
    const db = await open();
    const tx = db.transaction("inspections", "readonly");
    const items = await reqToPromise(tx.objectStore("inspections").getAll());
    return (items || []).sort((a, b) =>
      String(b.captured_at || "").localeCompare(String(a.captured_at || ""))
    );
  }

  async function getInspectionsByAsset(assetTag) {
    const normalized = (assetTag || "").trim().toUpperCase();
    if (!normalized) return [];
    const all = await getAllInspections();
    return all.filter((item) => (item.asset_tag || "").toUpperCase() === normalized);
  }

  async function getPendingSyncCount() {
    const db = await open();
    const tx = db.transaction("sync_queue", "readonly");
    return reqToPromise(tx.objectStore("sync_queue").count());
  }

  async function getPendingQueueItems() {
    const db = await open();
    const tx = db.transaction("sync_queue", "readonly");
    const items = await reqToPromise(tx.objectStore("sync_queue").getAll());
    return (items || []).sort((a, b) =>
      String(a.queued_at || "").localeCompare(String(b.queued_at || ""))
    );
  }

  async function getInspectionByUuid(clientUuid) {
    const db = await open();
    const tx = db.transaction("inspections", "readonly");
    return reqToPromise(tx.objectStore("inspections").get(clientUuid));
  }

  async function recordSyncFailure(clientUuid, errorMessage) {
    const db = await open();
    const tx = db.transaction("sync_queue", "readwrite");
    const store = tx.objectStore("sync_queue");
    const item = await reqToPromise(store.get(clientUuid));
    if (item) {
      item.attempts = (item.attempts || 0) + 1;
      item.last_error = String(errorMessage || "Network unavailable");
      item.last_attempt_at = new Date().toISOString();
      store.put(item);
    }
    await txDone(tx);
  }

  function isSampleRecord(record) {
    if (!record) return false;
    if (record.is_sample) return true;
    // Identify pre-Day-3 local demo records without deleting them
    const note = String(record.manual_notes || "");
    return (
      note.includes("Baseline visual inspection: flange dry, bolts intact, no visible surface oxidation.") ||
      note.includes("पंप फ्लैंज के निचले हिस्से में हल्का जंग और नमी के निशान दिखाई दे रहे हैं।")
    );
  }

  async function cacheBootstrapData(payload) {
    if (!payload) return;
    const db = await open();

    // Workspace-scoped cache hygiene: when switching accounts on a shared device,
    // clear stale synced caches from the previous workspace while NEVER touching pending_sync records.
    const nextWsKey =
      payload.workspace_id === null || payload.workspace_id === undefined
        ? "local"
        : `ws_${payload.workspace_id}`;
    let switchedWorkspace = false;
    try {
      const prevWsKey = localStorage.getItem("fg_active_workspace");
      if (prevWsKey && prevWsKey !== nextWsKey) {
        switchedWorkspace = true;
      }
      localStorage.setItem("fg_active_workspace", nextWsKey);
    } catch (_e) {}

    const tx = db.transaction(["assets_cache", "knowledge_cache", "inspections"], "readwrite");
    const assetStore = tx.objectStore("assets_cache");
    const knowledgeStore = tx.objectStore("knowledge_cache");
    const inspStore = tx.objectStore("inspections");

    if (switchedWorkspace) {
      assetStore.clear();
      knowledgeStore.clear();
      const allCached = await reqToPromise(inspStore.getAll());
      for (const rec of allCached || []) {
        if (rec && rec.sync_status !== "pending_sync") {
          inspStore.delete(rec.client_uuid);
        }
      }
    }

    (payload.assets || []).forEach((asset) => {
      if (asset && asset.asset_tag) assetStore.put(asset);
    });
    (payload.knowledge_entries || []).forEach((entry) => {
      if (entry && entry.id != null) knowledgeStore.put(entry);
    });

    const serverInspections = Array.isArray(payload.inspections) ? payload.inspections : [];
    for (const srv of serverInspections) {
      if (!srv || !srv.client_uuid) continue;
      const existing = await reqToPromise(inspStore.get(srv.client_uuid));
      // Never overwrite an unsynced local record waiting in sync_queue
      if (existing && existing.sync_status === "pending_sync") continue;
      const merged = Object.assign(
        {
          image_blob: existing ? existing.image_blob || null : null,
          image_mime_type: existing ? existing.image_mime_type || "" : "",
          audio_blob: existing ? existing.audio_blob || null : null,
        },
        srv,
        { sync_status: "synced" }
      );
      inspStore.put(merged);
    }

    await txDone(tx);
  }

  async function getCachedAssets() {
    const db = await open();
    const tx = db.transaction("assets_cache", "readonly");
    return reqToPromise(tx.objectStore("assets_cache").getAll());
  }

  async function getCachedKnowledge() {
    const db = await open();
    const tx = db.transaction("knowledge_cache", "readonly");
    return reqToPromise(tx.objectStore("knowledge_cache").getAll());
  }

  function showToast(message) {
    const el = document.getElementById("fg-toast");
    if (!el) return;
    el.textContent = message;
    el.hidden = false;
    clearTimeout(el._hideTimer);
    el._hideTimer = setTimeout(() => {
      el.hidden = true;
    }, 4200);
  }

  return {
    open,
    generateUuid,
    saveInspection,
    markSynced,
    addSeparateTranslation,
    removeSeparateTranslation,
    getAllInspections,
    getInspectionsByAsset,
    getInspectionByUuid,
    getPendingSyncCount,
    getPendingQueueItems,
    recordSyncFailure,
    isSampleRecord,
    cacheBootstrapData,
    getCachedAssets,
    getCachedKnowledge,
    showToast,
  };
})();

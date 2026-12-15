/**
 * FIELDGENIUS Offline-First Cached Tesseract.js OCR Engine (Step 03)
 * Uses 100% locally vendored worker, WASM core, and eng/hin traineddata.gz packs
 * under /static/vendor/tesseract/ — zero CDN dependency at runtime.
 */

window.FG_OCR = (function () {
  let detectedComponentId = "";
  let running = false;
  let ocrState = "ready";
  let lastOcrLang = "eng";

  const VENDOR_BASE = "/static/vendor/tesseract";

  function tr(key, fallback) {
    return window.FG_I18N ? window.FG_I18N.t(key, fallback) : fallback;
  }

  function renderOcrState() {
    if (ocrState === "done") {
      setStatus(`${tr("inspect.ocr_done", "Offline OCR complete.")} (${lastOcrLang})`, "signal");
    } else if (ocrState === "empty") {
      setStatus(`${tr("inspect.ocr_empty", "Offline OCR complete, no text found.")} (${lastOcrLang})`);
    } else if (ocrState === "no_image") {
      setStatus(tr("inspect.ocr_no_image", "Capture or upload a photograph in Step 02 first."), "error");
    } else if (ocrState === "bundle_error") {
      setStatus(tr("inspect.ocr_bundle_error", "Local Tesseract.js bundle failed to load."), "error");
    } else {
      setStatus(tr("inspect.ocr_ready", "Local English (eng) and Hindi (hin) OCR packs ready offline."));
    }
  }

  function setStatus(msg, type = "normal") {
    const el = document.getElementById("fg-ocr-status");
    if (!el) return;
    el.className = "instrument-status";
    if (type === "signal") el.classList.add("instrument-status--signal");
    if (type === "error") el.classList.add("instrument-status--error");
    el.textContent = msg;
  }

  function setProgress(pct, visible) {
    const wrap = document.getElementById("fg-ocr-progress-wrap");
    const bar = document.getElementById("fg-ocr-progress-bar");
    if (wrap) wrap.hidden = !visible;
    if (bar) bar.style.width = `${Math.max(0, Math.min(100, Math.round(pct)))}%`;
  }

  function extractComponentId(text) {
    if (!text) return "";
    // Match industrial asset tags like PUMP-A104, VALVE-B207, MTR-C312, HEX-D088, SN-48219
    const patterns = [
      /\b([A-Z]{2,6}[-_/][A-Z0-9]{2,8})\b/i,
      /\b((?:PUMP|VALVE|MTR|HEX|COMP|GEN|PIPE|TANK)[A-Z0-9-]{2,10})\b/i,
      /\b([A-Z]{2,4}\d{3,6})\b/i,
    ];
    for (const pattern of patterns) {
      const match = text.match(pattern);
      if (match && match[1]) {
        return match[1].toUpperCase().replace(/\s+/g, "");
      }
    }
    return "";
  }

  async function runOfflineOcr() {
    if (running) return;

    const imageBlob = window.FG_CAMERA ? window.FG_CAMERA.getCurrentBlob() : null;
    if (!imageBlob) {
      ocrState = "no_image";
      renderOcrState();
      return;
    }

    if (!window.Tesseract || typeof window.Tesseract.createWorker !== "function") {
      ocrState = "bundle_error";
      renderOcrState();
      return;
    }

    const langSelect = document.getElementById("fg-ocr-lang");
    const ocrLang = langSelect ? langSelect.value : "eng";
    const btnRun = document.getElementById("fg-btn-run-ocr");
    const btnApply = document.getElementById("fg-btn-apply-id");
    const ocrTextEl = document.getElementById("fg-ocr-text");
    const detectedWrap = document.getElementById("fg-ocr-detected-wrap");
    const detectedIdEl = document.getElementById("fg-ocr-detected-id");

    running = true;
    if (btnRun) btnRun.disabled = true;
    setProgress(5, true);
    setStatus(`${tr("inspect.ocr_loading", "Loading local offline OCR pack...")} (${ocrLang})`);

    let worker = null;
    try {
      worker = await window.Tesseract.createWorker(ocrLang, 1, {
        workerPath: `${VENDOR_BASE}/worker.min.js`,
        corePath: VENDOR_BASE,
        langPath: VENDOR_BASE,
        workerBlobURL: false,
        logger: (m) => {
          if (m && typeof m.progress === "number") {
            const pct = Math.round(m.progress * 100);
            setProgress(pct, true);
            setStatus(`OCR (${ocrLang}): ${pct}%`);
          }
        },
      });

      const result = await worker.recognize(imageBlob);
      const rawText = (result?.data?.text || "").trim();

      if (ocrTextEl) ocrTextEl.value = rawText;

      detectedComponentId = extractComponentId(rawText);
      if (detectedComponentId) {
        if (detectedIdEl) detectedIdEl.textContent = detectedComponentId;
        if (detectedWrap) detectedWrap.hidden = false;
        if (btnApply) btnApply.disabled = false;
      } else {
        if (detectedWrap) detectedWrap.hidden = true;
        if (btnApply) btnApply.disabled = true;
      }

      setProgress(100, true);
      lastOcrLang = ocrLang;
      ocrState = rawText ? "done" : "empty";
      renderOcrState();
    } catch (err) {
      console.error("Offline OCR error:", err);
      setStatus(`${tr("inspect.ocr_failed", "Offline OCR failed:")} ${err.message || err}`, "error");
    } finally {
      if (worker) {
        try {
          await worker.terminate();
        } catch (_e) {
          // ignore
        }
      }
      running = false;
      if (btnRun) btnRun.disabled = false;
      setTimeout(() => setProgress(0, false), 1200);
    }
  }

  function applyDetectedId() {
    if (!detectedComponentId) return;
    const tagInput = document.getElementById("fg-asset-tag");
    if (tagInput) {
      tagInput.value = detectedComponentId;
      tagInput.dispatchEvent(new Event("input", { bubbles: true }));
    }
    if (window.FG_STORAGE) {
      window.FG_STORAGE.showToast(`${tr("inspect.ocr_applied_toast", "Applied Component ID:")} ${detectedComponentId}`);
    }
  }

  function init() {
    const btnRun = document.getElementById("fg-btn-run-ocr");
    const btnApply = document.getElementById("fg-btn-apply-id");
    if (!btnRun) return;

    btnRun.addEventListener("click", runOfflineOcr);
    if (btnApply) btnApply.addEventListener("click", applyDetectedId);
    window.addEventListener("fg:language-changed", () => {
      if (!running) renderOcrState();
    });
  }

  document.addEventListener("DOMContentLoaded", init);

  return {
    runOfflineOcr,
    extractComponentId,
  };
})();

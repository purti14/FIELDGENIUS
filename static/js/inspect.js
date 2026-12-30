/**
 * FIELDGENIUS 7-Step Inspection Workstation Controller
 * Fully localized via FG_I18N.t(...) without overwriting recorded observations or
 * changing the technician's chosen observation language on UI language switch.
 */

(function () {
  let latestAnalysisPayload = null;
  let latestGeminiObservations = null;
  let lastSavedRecord = null;
  let obsLangPopulated = false;
  let lastSaveFeedback = null;

  function tr(key, fallback) {
    return window.FG_I18N ? window.FG_I18N.t(key, fallback) : fallback;
  }

  function fmtAssess(code) {
    return window.FG_I18N ? window.FG_I18N.formatAssessment(code) : code || "monitor";
  }

  function escapeHtml(str) {
    return (str === null || str === undefined ? "" : String(str))
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function formatTimestamp(iso) {
    if (!iso) return "";
    try {
      return new Date(iso).toLocaleString();
    } catch (_e) {
      return iso;
    }
  }

  function populateObservationLanguages() {
    const select = document.getElementById("fg-obs-lang");
    if (!select || !window.FG_I18N || obsLangPopulated) return;

    const registry = window.FG_I18N.getRegistry();
    if (!registry.length) return;

    obsLangPopulated = true;
    const saved = localStorage.getItem("fg_observation_language") || "en";
    select.innerHTML = "";

    registry.forEach((lang) => {
      const opt = document.createElement("option");
      opt.value = lang.code;
      opt.textContent = `${lang.native_name} — ${lang.name} (${lang.code})`;
      if (lang.code === saved) opt.selected = true;
      select.appendChild(opt);
    });

    select.onchange = () => {
      localStorage.setItem("fg_observation_language", select.value);
    };
  }

  function renderCvAnalysisResult(data) {
    const cvBox = document.getElementById("fg-cv-results");
    const modelBox = document.getElementById("fg-model-results");
    const statusEl = document.getElementById("fg-cv-status");

    if (!cvBox || !data || !data.local_cv_indicators) return;

    const ind = data.local_cv_indicators;
    const q = ind.quality || {};
    const m = ind.indicators || {};
    const notes = ind.summary_notes || [];

    const focusText = tr(`cv.focus_${q.focus_status || "acceptable"}`, q.focus_status || "ok");
    const expText = tr(`cv.exp_${q.exposure_status || "balanced"}`, q.exposure_status || "ok");

    cvBox.innerHTML = `
      <div class="cv-metrics-grid">
        <div class="cv-metric-box">
          <div class="cv-metric-val">${escapeHtml(focusText)}</div>
          <div class="cv-metric-lbl">${escapeHtml(tr("inspect.cv_metric_focus", "Focus"))} (${escapeHtml(q.sharpness_score)})</div>
        </div>
        <div class="cv-metric-box">
          <div class="cv-metric-val">${escapeHtml(expText)}</div>
          <div class="cv-metric-lbl">${escapeHtml(tr("inspect.cv_metric_exposure", "Exposure"))} (${escapeHtml(q.brightness_mean)})</div>
        </div>
        <div class="cv-metric-box">
          <div class="cv-metric-val">${escapeHtml(m.warm_hue_coverage_pct)}%</div>
          <div class="cv-metric-lbl">${escapeHtml(tr("inspect.cv_metric_warm", "Warm-Hue Regions"))} (${escapeHtml(m.warm_hue_region_count)})</div>
        </div>
        <div class="cv-metric-box">
          <div class="cv-metric-val">${escapeHtml(m.edge_density_pct)}%</div>
          <div class="cv-metric-lbl">${escapeHtml(tr("inspect.cv_metric_edges", "Edge Density"))}</div>
        </div>
      </div>
      ${
        data.annotated_image_url
          ? `<div class="photo-plate" style="margin:10px 0;"><img src="${escapeHtml(data.annotated_image_url)}" alt="OpenCV baseline visual indicator overlay"></div>`
          : ""
      }
      <ul style="margin:8px 0 6px;padding-left:18px;font-size:0.82rem;color:var(--ink-secondary);">
        ${notes.map((n) => `<li>${escapeHtml(n)}</li>`).join("")}
      </ul>
      <p class="muted" style="margin:6px 0 0;font-size:0.75rem;">
        <strong>${escapeHtml(tr("inspect.cv_disclaimer_label", "Disclaimer:"))}</strong> ${escapeHtml(tr("inspect.cv_disclaimer", ind.disclaimer))}
      </p>
    `;

    if (modelBox && data.local_model_predictions) {
      modelBox.innerHTML = `<p class="ai-tier-body">${escapeHtml(data.local_model_predictions.note)}</p>`;
    }

    if (statusEl) {
      statusEl.hidden = false;
      statusEl.className = "instrument-status instrument-status--signal";
      statusEl.textContent = tr("inspect.cv_done", "OpenCV baseline visual indicators computed.");
    }
  }

  async function runOpenCvAnalysis() {
    const statusEl = document.getElementById("fg-cv-status");
    const btn = document.getElementById("fg-btn-run-cv");
    const imageBlob = window.FG_CAMERA ? window.FG_CAMERA.getCurrentBlob() : null;
    const assetTag = (document.getElementById("fg-asset-tag")?.value || "").trim().toUpperCase();

    if (!imageBlob) {
      if (statusEl) {
        statusEl.hidden = false;
        statusEl.className = "instrument-status instrument-status--error";
        statusEl.textContent = tr("inspect.cv_need_photo", "Capture or upload a component photograph in Step 02 first.");
      }
      return;
    }

    if (btn) btn.disabled = true;
    if (statusEl) {
      statusEl.hidden = false;
      statusEl.className = "instrument-status";
      statusEl.textContent = tr("inspect.cv_running", "Running OpenCV baseline visual analysis...");
    }

    try {
      const formData = new FormData();
      formData.append("image", imageBlob, "capture.jpg");
      if (assetTag) formData.append("asset_tag", assetTag);

      const resp = await fetch("/api/inspections/analyze", {
        method: "POST",
        body: formData,
      });
      const data = await resp.json();
      if (!resp.ok) throw new Error(data.error || `HTTP ${resp.status}`);

      latestAnalysisPayload = data;
      renderCvAnalysisResult(data);

      if (assetTag) {
        await renderHistoricalMatch(assetTag);
      }
    } catch (_err) {
      if (statusEl) {
        statusEl.hidden = false;
        statusEl.className = "instrument-status instrument-status--error";
        statusEl.textContent = tr("inspect.cv_offline", "OpenCV analysis unavailable offline.");
      }
    } finally {
      if (btn) btn.disabled = false;
    }
  }

  function renderGeminiResult(observations, message, isError = false) {
    const box = document.getElementById("fg-gemini-results");
    if (!box) return;

    if (observations && observations.summary) {
      const features = (observations.visible_features || [])
        .map((f) => `<li>${escapeHtml(f)}</li>`)
        .join("");
      const checks = (observations.inspection_points || [])
        .map((c) => `<li>${escapeHtml(c)}</li>`)
        .join("");
      box.innerHTML = `
        <p class="ai-tier-body" style="margin-bottom:6px;"><strong>${escapeHtml(observations.model || "Gemini Vision")}:</strong> ${escapeHtml(observations.summary)}</p>
        ${features ? `<ul style="margin:4px 0 6px;padding-left:18px;font-size:0.8rem;">${features}</ul>` : ""}
        ${checks ? `<ul style="margin:4px 0 6px;padding-left:18px;font-size:0.8rem;color:var(--ink-secondary);">${checks}</ul>` : ""}
        ${observations.safety_reminder ? `<div class="safety-callout" style="margin-top:6px;">${escapeHtml(observations.safety_reminder)}</div>` : ""}
        <p class="muted" style="margin:6px 0 0;font-size:0.74rem;"><strong>${escapeHtml(tr("gemini.disclaimer_label", "Online AI Notice:"))}</strong> ${escapeHtml(observations.disclaimer || "")}</p>
      `;
    } else {
      box.innerHTML = `<p class="ai-tier-body" style="${isError ? "color:var(--olive);" : ""}">${escapeHtml(message || tr("inspect.ai_gemini_body", "Optional online enhancement."))}</p>`;
    }
  }

  async function runOptionalGeminiVision() {
    const btn = document.getElementById("fg-btn-run-gemini");
    const imageBlob = window.FG_CAMERA ? window.FG_CAMERA.getCurrentBlob() : null;

    if (!imageBlob) {
      renderGeminiResult(null, tr("inspect.cv_need_photo", "Capture or upload a component photograph in Step 02 first."), true);
      return;
    }
    if (!navigator.onLine) {
      renderGeminiResult(null, tr("gemini.offline", "Offline — Gemini Vision is optional and skipped."), true);
      return;
    }

    if (btn) btn.disabled = true;
    renderGeminiResult(null, tr("gemini.running", "Requesting optional online Gemini Vision observations..."));

    try {
      const formData = new FormData();
      formData.append("image", imageBlob, "capture.jpg");
      formData.append("asset_tag", (document.getElementById("fg-asset-tag")?.value || "").trim().toUpperCase());
      formData.append("ocr_text", (document.getElementById("fg-ocr-text")?.value || "").trim());
      formData.append("manual_notes", (document.getElementById("fg-manual-notes")?.value || "").trim());

      const resp = await fetch("/api/inspections/gemini-analyze", {
        method: "POST",
        body: formData,
      });
      const data = await resp.json();
      if (data.available && data.observations) {
        latestGeminiObservations = data.observations;
        renderGeminiResult(data.observations, data.message, false);
      } else {
        latestGeminiObservations = null;
        renderGeminiResult(null, data.message || tr("gemini.offline", "Gemini Vision unavailable."), true);
      }
    } catch (_err) {
      latestGeminiObservations = null;
      renderGeminiResult(null, tr("gemini.offline", "Offline — Gemini Vision is optional and skipped."), true);
    } finally {
      if (btn) btn.disabled = false;
    }
  }

  async function renderHistoricalMatch(assetTag) {
    const container = document.getElementById("fg-knowledge-match");
    if (!container || !window.FG_STORAGE) return;

    const normalized = (assetTag || "").trim().toUpperCase();
    if (!normalized) {
      container.innerHTML = `<div class="instrument-status">${escapeHtml(
        tr("inspect.match_empty", "Enter or scan a Component ID in Step 01 to view prior inspections and relevant playbooks.")
      )}</div>`;
      return;
    }

    const [localInspections, cachedPlaybooks] = await Promise.all([
      window.FG_STORAGE.getInspectionsByAsset(normalized),
      window.FG_STORAGE.getCachedKnowledge(),
    ]);

    let serverMemory = null;
    try {
      const resp = await fetch(`/api/knowledge/component/${encodeURIComponent(normalized)}`, {
        cache: "no-store",
      });
      if (resp.ok) serverMemory = await resp.json();
    } catch (_err) {
      // Offline — rely on IndexedDB
    }

    const mergedMap = new Map();
    (serverMemory?.timeline || []).forEach((rec) => mergedMap.set(rec.client_uuid, rec));
    (localInspections || []).forEach((rec) => {
      if (!mergedMap.has(rec.client_uuid)) mergedMap.set(rec.client_uuid, rec);
    });
    const priorInspections = Array.from(mergedMap.values()).sort((a, b) =>
      String(b.captured_at || "").localeCompare(String(a.captured_at || ""))
    );

    const matchingPlaybooks =
      serverMemory?.playbooks && serverMemory.playbooks.length > 0
        ? serverMemory.playbooks
        : (cachedPlaybooks || []).filter((pb) => {
            const pbTag = (pb.asset_tag || "").toUpperCase();
            return pbTag === normalized || normalized.startsWith(pbTag.split("-")[0] || "___");
          });

    let html = "";

    if (priorInspections.length > 0) {
      const latest = priorInspections[0];
      const thumbUrl =
        latest.image_blob instanceof Blob
          ? URL.createObjectURL(latest.image_blob)
          : latest.image_url || "";

      html += `
        <div class="instrument-status instrument-status--signal">
          <strong>${escapeHtml(tr("inspect.match_prior_count", "Prior Inspections Found"))}: ${priorInspections.length}</strong>
          <span class="mono" style="margin-left:8px;">${escapeHtml(normalized)}</span>
        </div>
        <div class="activity-row" style="border:1px solid var(--grey);padding:10px;background:var(--ivory);margin-bottom:10px;">
          <div class="thumb-plate">
            ${thumbUrl ? `<img src="${thumbUrl}" alt="Previous inspection photo" style="width:100%;height:100%;object-fit:cover;">` : escapeHtml(tr("history.no_photo", "NO PHOTO"))}
          </div>
          <div>
            <div style="display:flex;justify-content:space-between;gap:6px;flex-wrap:wrap;">
              <span class="badge badge--active">${escapeHtml(tr("inspect.match_latest_prior", "Latest Prior"))}</span>
              <span class="mono muted" style="font-size:0.74rem;">${escapeHtml(formatTimestamp(latest.captured_at))}</span>
            </div>
            <p style="margin:6px 0 4px;font-size:0.84rem;">${escapeHtml(latest.manual_notes || latest.voice_transcript || tr("history.no_obs_text", "No written observation recorded."))}</p>
            <div style="display:flex;gap:6px;flex-wrap:wrap;align-items:center;">
              <span class="badge badge--muted">${escapeHtml((latest.observation_language || "en").toUpperCase())}</span>
              <span class="badge badge--info">${escapeHtml(fmtAssess(latest.inspector_assessment))}</span>
              <a href="/knowledge?asset=${encodeURIComponent(normalized)}" class="mono" style="font-size:0.75rem;color:var(--orange);font-weight:700;">${escapeHtml(tr("inspect.match_open_timeline", "Open Full Timeline"))} &rarr;</a>
            </div>
          </div>
        </div>
      `;

      const currBlob = window.FG_CAMERA ? window.FG_CAMERA.getCurrentBlob() : null;
      if (currBlob && window.FG_COMPARE) {
        html += `<div id="fg-step6-compare" style="margin:12px 0;"></div>`;
      }
    } else {
      html += `<div class="instrument-status"><strong>${escapeHtml(normalized)}</strong> — ${escapeHtml(tr("inspect.match_none_for_tag", "No prior inspections logged for this component yet."))}</div>`;
    }

    if (matchingPlaybooks.length > 0) {
      html += matchingPlaybooks
        .slice(0, 2)
        .map(
          (pb) => `
          <div style="border:1px solid var(--grey);border-left:3px solid var(--olive);padding:10px 12px;background:var(--white);margin-top:8px;">
            <div style="font-weight:700;font-size:0.86rem;">${escapeHtml(pb.title)}</div>
            <div style="font-size:0.8rem;color:var(--olive);margin-top:3px;">${escapeHtml(pb.recommended_action)}</div>
          </div>
        `
        )
        .join("");
    }

    container.innerHTML = html;

    const compareSlot = document.getElementById("fg-step6-compare");
    const currBlob = window.FG_CAMERA ? window.FG_CAMERA.getCurrentBlob() : null;
    if (compareSlot && currBlob && priorInspections.length > 0 && window.FG_COMPARE) {
      window.FG_COMPARE.render(compareSlot, {
        assetTag: normalized,
        previous: priorInspections[0],
        current: {
          image_blob: currBlob,
          captured_at: new Date().toISOString(),
          observation_language: document.getElementById("fg-obs-lang")?.value || "en",
          manual_notes: document.getElementById("fg-manual-notes")?.value || "",
        },
        diffImageUrl: latestAnalysisPayload?.comparison?.diff_image_url || "",
        opencvComparison: latestAnalysisPayload?.comparison?.opencv_comparison || null,
      });
    }
  }

  async function handleSave(event) {
    event.preventDefault();
    const feedback = document.getElementById("fg-save-feedback");
    const tagInput = document.getElementById("fg-asset-tag");
    const assetTag = (tagInput?.value || "").trim().toUpperCase();

    if (!assetTag) {
      if (feedback) {
        feedback.hidden = false;
        feedback.className = "instrument-status instrument-status--error";
        feedback.textContent = tr("inspect.save_error_id", "Please enter or select a Component ID in Step 01.");
      }
      tagInput?.focus();
      return;
    }

    const imageBlob = window.FG_CAMERA ? window.FG_CAMERA.getCurrentBlob() : null;
    const audioBlob = window.FG_AUDIO ? window.FG_AUDIO.getCurrentBlob() : null;
    const audioMime = window.FG_AUDIO ? window.FG_AUDIO.getMimeType() : "";
    const wasTranscribed = window.FG_AUDIO ? window.FG_AUDIO.wasTranscribed() : false;

    const notesText = (document.getElementById("fg-manual-notes")?.value || "").trim();
    const ocrText = (document.getElementById("fg-ocr-text")?.value || "").trim();
    const ocrLang = document.getElementById("fg-ocr-lang")?.value || "eng";
    const obsLang = document.getElementById("fg-obs-lang")?.value || "en";
    const inspectorName = (document.getElementById("fg-inspector-name")?.value || "Field Technician").trim();
    const decision = document.getElementById("fg-decision")?.value || "monitor";
    const correctiveAction = (document.getElementById("fg-corrective-action")?.value || "").trim();

    const saveBtn = document.getElementById("fg-btn-save");
    if (saveBtn) saveBtn.disabled = true;

    try {
      const saved = await window.FG_STORAGE.saveInspection({
        asset_tag: assetTag,
        inspector_name: inspectorName,
        captured_at: new Date().toISOString(),
        created_offline: !navigator.onLine,
        image_blob: imageBlob,
        image_mime_type: imageBlob ? imageBlob.type || "image/jpeg" : "",
        audio_blob: audioBlob,
        audio_mime_type: audioMime,
        ocr_text: ocrText,
        ocr_language: ocrLang,
        observation_language: obsLang,
        voice_transcript: wasTranscribed ? notesText : "",
        manual_notes: notesText,
        observation_provenance: {
          audio_recorded: Boolean(audioBlob),
          transcribed: Boolean(wasTranscribed),
          manual_text: Boolean(notesText),
          translated: false,
        },
        translated_notes: {},
        local_cv_indicators: latestAnalysisPayload?.local_cv_indicators || null,
        local_model_predictions: latestAnalysisPayload?.local_model_predictions || null,
        gemini_observations: latestGeminiObservations || null,
        inspector_assessment: decision,
        corrective_action: correctiveAction,
      });

      lastSavedRecord = saved;
      const pdfBtn = document.getElementById("fg-btn-save-pdf");
      if (pdfBtn) pdfBtn.disabled = false;

      let syncedMode = "local";
      let syncedMessage = `${tr("inspect.save_success", "Inspection saved locally (Pending Sync).")} [${saved.asset_tag}]`;

      if (navigator.onLine) {
        try {
          const formData = new FormData();
          formData.append("client_uuid", saved.client_uuid);
          formData.append("asset_tag", saved.asset_tag);
          formData.append("inspector_name", saved.inspector_name);
          formData.append("captured_at", saved.captured_at);
          formData.append("created_offline", saved.created_offline ? "1" : "0");
          formData.append("ocr_text", saved.ocr_text);
          formData.append("ocr_language", saved.ocr_language);
          formData.append("observation_language", saved.observation_language);
          formData.append("voice_transcript", saved.voice_transcript);
          formData.append("manual_notes", saved.manual_notes);
          formData.append("inspector_assessment", saved.inspector_assessment);
          formData.append("corrective_action", saved.corrective_action);
          formData.append("audio_mime_type", saved.audio_mime_type);
          if (saved.gemini_observations) {
            formData.append("gemini_observations_json", JSON.stringify(saved.gemini_observations));
          }
          if (imageBlob) formData.append("image", imageBlob, `${saved.asset_tag}.jpg`);
          if (audioBlob) formData.append("audio", audioBlob, `${saved.asset_tag}.webm`);

          const resp = await fetch("/api/inspections", {
            method: "POST",
            body: formData,
          });
          if (resp.ok) {
            const serverData = await resp.json();
            await window.FG_STORAGE.markSynced(saved.client_uuid, serverData.inspection);
            lastSavedRecord = Object.assign({}, saved, serverData.inspection);
            syncedMode = "synced";
            syncedMessage = `${tr("inspect.save_synced", "Inspection saved and analyzed with OpenCV for")} ${saved.asset_tag}.`;
          }
        } catch (_syncErr) {
          // Offline — record stays safely preserved in IndexedDB sync_queue
        }
      }

      lastSaveFeedback = { mode: syncedMode, assetTag: saved.asset_tag };
      if (feedback) {
        feedback.hidden = false;
        feedback.className = "instrument-status instrument-status--signal";
        feedback.textContent = syncedMessage;
      }
      window.FG_STORAGE.showToast(syncedMessage);

      latestAnalysisPayload = null;
      latestGeminiObservations = null;
      if (window.FG_CAMERA) window.FG_CAMERA.clearPhoto();
      if (window.FG_AUDIO) window.FG_AUDIO.clearAudio();
      const ocrEl = document.getElementById("fg-ocr-text");
      const notesEl = document.getElementById("fg-manual-notes");
      const actionEl = document.getElementById("fg-corrective-action");
      if (ocrEl) ocrEl.value = "";
      if (notesEl) notesEl.value = "";
      if (actionEl) actionEl.value = "";

      await renderHistoricalMatch(assetTag);
    } catch (err) {
      console.error("Failed to save inspection:", err);
      if (feedback) {
        feedback.hidden = false;
        feedback.className = "instrument-status instrument-status--error";
        feedback.textContent = `${tr("inspect.save_failed", "Save failed:")} ${err.message || err}`;
      }
    } finally {
      if (saveBtn) saveBtn.disabled = false;
    }
  }

  async function init() {
    const form = document.getElementById("fg-inspection-form");
    const assetSelect = document.getElementById("fg-asset-select");
    const tagInput = document.getElementById("fg-asset-tag");
    const btnCv = document.getElementById("fg-btn-run-cv");
    const btnGemini = document.getElementById("fg-btn-run-gemini");
    const btnSavePdf = document.getElementById("fg-btn-save-pdf");

    if (!form) return;

    if (window.FG_I18N && window.FG_I18N.ready) await window.FG_I18N.ready;
    populateObservationLanguages();

    const params = new URLSearchParams(window.location.search);
    const presetAsset = params.get("asset");
    if (presetAsset && tagInput) {
      tagInput.value = presetAsset.toUpperCase();
      if (assetSelect) assetSelect.value = presetAsset.toUpperCase();
      renderHistoricalMatch(presetAsset);
    }

    if (assetSelect && tagInput) {
      assetSelect.addEventListener("change", () => {
        if (assetSelect.value) {
          tagInput.value = assetSelect.value;
          renderHistoricalMatch(assetSelect.value);
        }
      });
      tagInput.addEventListener("input", () => {
        renderHistoricalMatch(tagInput.value);
      });
    }

    if (btnCv) btnCv.addEventListener("click", runOpenCvAnalysis);
    if (btnGemini) btnGemini.addEventListener("click", runOptionalGeminiVision);
    if (btnSavePdf) {
      btnSavePdf.addEventListener("click", async () => {
        if (!lastSavedRecord || !window.FG_PDF_LOCAL) return;
        try {
          const prior = await window.FG_STORAGE.getInspectionsByAsset(lastSavedRecord.asset_tag);
          const prevRec = prior.find((r) => r.client_uuid !== lastSavedRecord.client_uuid) || null;
          const fn = await window.FG_PDF_LOCAL.generateAndDownload(lastSavedRecord, prevRec);
          window.FG_STORAGE.showToast(`${tr("pdf.done", "PDF report downloaded:")} ${fn}`);
        } catch (err) {
          window.FG_STORAGE.showToast(`${tr("pdf.failed", "PDF generation failed:")} ${err.message}`);
        }
      });
    }

    window.addEventListener("fg:photo-changed", () => {
      latestAnalysisPayload = null;
      latestGeminiObservations = null;
      if (tagInput && tagInput.value) {
        renderHistoricalMatch(tagInput.value);
      }
    });

    window.addEventListener("fg:language-changed", () => {
      if (latestAnalysisPayload) renderCvAnalysisResult(latestAnalysisPayload);
      if (lastSaveFeedback) {
        const fb = document.getElementById("fg-save-feedback");
        if (fb && !fb.hidden) {
          fb.textContent =
            lastSaveFeedback.mode === "synced"
              ? `${tr("inspect.save_synced", "Inspection saved and analyzed with OpenCV for")} ${lastSaveFeedback.assetTag}.`
              : `${tr("inspect.save_success", "Inspection saved locally (Pending Sync).")} [${lastSaveFeedback.assetTag}]`;
        }
      }
      if (tagInput && tagInput.value) {
        renderHistoricalMatch(tagInput.value);
      } else {
        renderHistoricalMatch("");
      }
    });

    form.addEventListener("submit", handleSave);
  }

  document.addEventListener("DOMContentLoaded", init);
})();

/**
 * FIELDGENIUS Inspection History Maintenance Logbook (/history)
 * Fully localized interface labels via FG_I18N.t(...) while keeping original
 * technician observations immutable in their original language.
 */

(function () {
  let allInspections = [];

  function escapeHtml(str) {
    return (str === null || str === undefined ? "" : String(str))
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function tr(key, fallback) {
    return window.FG_I18N ? window.FG_I18N.t(key, fallback) : fallback;
  }

  function fmtAssess(code) {
    return window.FG_I18N ? window.FG_I18N.formatAssessment(code) : code || "monitor";
  }

  function renderTranslationsBlock(translatedNotes) {
    if (!translatedNotes || typeof translatedNotes !== "object") return "";
    const entries = Object.entries(translatedNotes);
    if (!entries.length) return "";
    return `
      <div style="margin:8px 0;padding:8px 10px;background:var(--ivory);border-left:3px solid var(--olive);font-size:0.8rem;">
        <div class="mono muted" style="font-size:0.68rem;font-weight:700;margin-bottom:4px;">${escapeHtml(tr("history.trans_header", "SEPARATE TRANSLATION NOTE (ORIGINAL PRESERVED)"))}</div>
        ${entries
          .map(
            ([lang, val]) =>
              `<div><strong>${escapeHtml(lang.toUpperCase())}:</strong> ${escapeHtml(typeof val === "string" ? val : val.text || "")}</div>`
          )
          .join("")}
      </div>
    `;
  }

  function renderFindingsSummary(item) {
    const cv = item.local_cv_indicators;
    if (!cv || !cv.indicators) {
      return `<div class="muted" style="font-size:0.76rem;">${escapeHtml(tr("history.cv_pending", "OpenCV baseline indicators pending local analysis."))}</div>`;
    }
    const ind = cv.indicators;
    const comp = cv.comparison_vs_previous;
    return `
      <div style="font-size:0.76rem;color:var(--ink-secondary);">
        <div><strong>${escapeHtml(tr("history.cv_summary_label", "OpenCV Indicators:"))}</strong> ${escapeHtml(tr("history.cv_warm", "Warm hue"))} ${escapeHtml(ind.warm_hue_coverage_pct)}%, ${escapeHtml(tr("history.cv_edge", "Edge density"))} ${escapeHtml(ind.edge_density_pct)}%</div>
        ${
          comp
            ? `<div><strong>${escapeHtml(tr("history.cv_diff_label", "Visual Diff vs Prev:"))}</strong> ${escapeHtml(comp.changed_area_pct)}% (${escapeHtml(comp.alignment_method)})</div>`
            : ""
        }
      </div>
    `;
  }

  function renderList(filterText = "") {
    const container = document.getElementById("fg-history-list");
    if (!container) return;

    const q = filterText.trim().toLowerCase();
    const filtered = allInspections.filter((item) => {
      if (!q) return true;
      const haystack = [
        item.asset_tag,
        item.manual_notes,
        item.voice_transcript,
        item.ocr_text,
        item.inspector_assessment,
        item.inspector_name,
        item.observation_language,
        item.corrective_action,
      ]
        .join(" ")
        .toLowerCase();
      return haystack.includes(q);
    });

    if (filtered.length === 0) {
      container.innerHTML = `
        <div class="journal-panel">
          <div class="welcome-empty">
            <div class="welcome-empty-eyebrow">${escapeHtml(tr("dash.welcome_eyebrow", "READY FOR FIRST FIELD LOG"))}</div>
            <h3 class="welcome-empty-title">${escapeHtml(tr("history.welcome_title", "Your maintenance logbook is ready"))}</h3>
            <p class="lead-copy" style="font-size:0.88rem;margin-bottom:14px;">${escapeHtml(tr("history.empty", "No inspections have been recorded yet."))}</p>
            <a href="/inspect" class="btn btn-primary btn-sm">${escapeHtml(tr("dash.cta_first_inspection", "Begin First Inspection"))}</a>
          </div>
        </div>
      `;
      return;
    }

    const byAsset = {};
    allInspections.forEach((rec) => {
      const key = (rec.asset_tag || "").toUpperCase();
      if (!byAsset[key]) byAsset[key] = [];
      byAsset[key].push(rec);
    });

    container.innerHTML = filtered
      .map((item) => {
        const assetKey = (item.asset_tag || "").toUpperCase();
        const assetRecords = byAsset[assetKey] || [];
        const idx = assetRecords.findIndex((r) => r.client_uuid === item.client_uuid);
        const prevRec = idx >= 0 && idx + 1 < assetRecords.length ? assetRecords[idx + 1] : null;

        const thumbUrl =
          item.image_blob instanceof Blob
            ? URL.createObjectURL(item.image_blob)
            : item.image_url || "";
        const audioUrl =
          item.audio_blob instanceof Blob
            ? URL.createObjectURL(item.audio_blob)
            : item.audio_url || "";
        const dt = item.captured_at ? new Date(item.captured_at).toLocaleString() : "";
        const assessment = item.inspector_assessment || "monitor";
        const syncClass = item.sync_status === "synced" ? "badge--active" : "badge--signal";
        const syncLabel =
          item.sync_status === "synced"
            ? tr("history.sync_synced", "Synced")
            : tr("history.sync_pending", "Pending Sync");

        const prov = item.observation_provenance || {};
        const hasAudio = Boolean(audioUrl || prov.audio_recorded);
        const hasTrans = Boolean(item.translated_notes && Object.keys(item.translated_notes).length > 0);
        const isSample = window.FG_STORAGE && window.FG_STORAGE.isSampleRecord(item);

        return `
          <article class="logbook-entry logbook-entry--${escapeHtml(assessment)}">
            <div>
              ${
                thumbUrl
                  ? `<img src="${thumbUrl}" alt="${escapeHtml(item.asset_tag)}" class="logbook-thumb">`
                  : `<div class="logbook-thumb" style="display:grid;place-items:center;font-family:var(--font-mono);font-size:0.72rem;color:var(--olive);">${escapeHtml(tr("history.no_photo", "NO PHOTO"))}</div>`
              }
              ${
                item.annotated_image_url
                  ? `<a href="${escapeHtml(item.annotated_image_url)}" target="_blank" rel="noopener" class="mono" style="display:inline-block;margin-top:6px;font-size:0.7rem;color:var(--orange);font-weight:700;">${escapeHtml(tr("history.view_overlay", "View OpenCV Overlay"))} &rarr;</a>`
                  : ""
              }
            </div>

            <div>
              <div style="display:flex;align-items:center;gap:6px;flex-wrap:wrap;margin-bottom:6px;">
                <span class="tag-code">${escapeHtml(item.asset_tag)}</span>
                <span class="mono muted" style="font-size:0.76rem;">${escapeHtml(dt)}</span>
                <span class="badge badge--muted">${escapeHtml(tr("history.orig_lang_prefix", "ORIG:"))} ${escapeHtml((item.observation_language || "en").toUpperCase())}</span>
                ${isSample ? `<span class="badge badge--warn">${escapeHtml(tr("badge.demo_sample", "Demo / Sample"))}</span>` : ""}
                ${hasAudio ? `<span class="badge badge--active">${escapeHtml(tr("history.badge_audio", "Audio Recorded"))}</span>` : ""}
                ${prov.transcribed ? `<span class="badge badge--info">${escapeHtml(tr("history.badge_transcribed", "Transcribed"))}</span>` : ""}
                ${hasTrans ? `<span class="badge badge--signal">${escapeHtml(tr("history.badge_translated", "Translated"))}</span>` : ""}
              </div>

              <div class="obs-quote-block">
                <div class="obs-quote-meta">${escapeHtml(tr("obs.original_note_prefix", "Original Technician Note — Recorded in"))} ${escapeHtml((window.FG_I18N && window.FG_I18N.getLangMeta(item.observation_language || "en")?.name) || (item.observation_language || "en").toUpperCase())} (${escapeHtml((item.observation_language || "en").toUpperCase())})</div>
                <p class="obs-quote-text">${escapeHtml(item.manual_notes || item.voice_transcript || tr("history.no_obs_text", "No written observation recorded."))}</p>
              </div>

              ${window.FG_TRANSLATIONS ? window.FG_TRANSLATIONS.renderControls(item) : ""}

              ${
                item.ocr_text
                  ? `<p style="margin:8px 0 8px;font-size:0.78rem;" class="mono muted"><strong>OCR (${escapeHtml(item.ocr_language || "eng")}):</strong> ${escapeHtml(item.ocr_text)}</p>`
                  : ""
              }

              ${
                audioUrl
                  ? `<div style="margin:8px 0;"><audio controls src="${audioUrl}"></audio></div>`
                  : ""
              }

              ${
                item.corrective_action
                  ? `<p style="margin:6px 0 0;font-size:0.82rem;"><strong>${escapeHtml(tr("history.action_label", "Corrective Action:"))}</strong> ${escapeHtml(item.corrective_action)}</p>`
                  : ""
              }
            </div>

            <div style="display:flex;flex-direction:column;gap:8px;border-top:1px solid var(--grey);padding-top:10px;">
              <div style="display:flex;gap:6px;flex-wrap:wrap;">
                <span class="badge ${syncClass}">${escapeHtml(syncLabel)}</span>
                <span class="badge badge--info">${escapeHtml(fmtAssess(assessment))}</span>
              </div>
              <div class="muted" style="font-size:0.78rem;">${escapeHtml(tr("history.technician_label", "Technician:"))} <strong>${escapeHtml(item.inspector_name || "Field Technician")}</strong></div>
              ${renderFindingsSummary(item)}
              <div style="display:flex;gap:6px;flex-wrap:wrap;margin-top:4px;">
                <a href="/knowledge?asset=${encodeURIComponent(item.asset_tag)}" class="btn btn-sm btn-dark">${escapeHtml(tr("history.view_timeline", "Timeline"))}</a>
                <button type="button" class="btn btn-sm fg-offline-pdf-btn" data-uuid="${escapeHtml(item.client_uuid)}">${escapeHtml(tr("pdf.download_offline", "PDF Report (Offline)"))}</button>
                ${
                  item.sync_status === "synced"
                    ? `<a href="/api/reports/${encodeURIComponent(item.client_uuid)}/pdf" class="btn btn-sm btn-ghost">${escapeHtml(tr("pdf.download_server", "Archival PDF"))}</a>`
                    : ""
                }
                ${
                  prevRec
                    ? `<a href="/knowledge?asset=${encodeURIComponent(item.asset_tag)}" class="btn btn-sm btn-ghost">${escapeHtml(tr("history.prev_link", "Prev:"))} ${escapeHtml(new Date(prevRec.captured_at).toLocaleDateString())}</a>`
                    : `<span class="badge badge--muted">${escapeHtml(tr("history.first_record", "First Record"))}</span>`
                }
              </div>
            </div>
          </article>
        `;
      })
      .join("");

    if (window.FG_TRANSLATIONS) {
      window.FG_TRANSLATIONS.bindEvents(container, loadHistory);
    }

    container.querySelectorAll(".fg-offline-pdf-btn").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const uuid = btn.getAttribute("data-uuid");
        const rec = allInspections.find((r) => r.client_uuid === uuid);
        if (!rec || !window.FG_PDF_LOCAL) return;
        const assetRecs = allInspections.filter(
          (r) => (r.asset_tag || "").toUpperCase() === (rec.asset_tag || "").toUpperCase()
        );
        const idx = assetRecs.findIndex((r) => r.client_uuid === uuid);
        const prev = idx >= 0 && idx + 1 < assetRecs.length ? assetRecs[idx + 1] : null;
        try {
          const fn = await window.FG_PDF_LOCAL.generateAndDownload(rec, prev);
          if (window.FG_STORAGE) {
            window.FG_STORAGE.showToast(`${tr("pdf.done", "PDF report downloaded:")} ${fn}`);
          }
        } catch (err) {
          if (window.FG_STORAGE) {
            window.FG_STORAGE.showToast(`${tr("pdf.failed", "PDF generation failed:")} ${err.message}`);
          }
        }
      });
    });
  }

  async function handleAddTranslation(clientUuid) {
    const targetLang = window.prompt(tr("history.trans_prompt_lang", "Target translation language code (e.g. en, hi, mr, ta):"), "en");
    if (!targetLang || !targetLang.trim()) return;
    const text = window.prompt(tr("history.trans_prompt_text", "Enter separate translation note (original observation will NOT be modified):"));
    if (!text || !text.trim()) return;

    const cleanLang = targetLang.trim().toLowerCase();
    const cleanText = text.trim();

    if (window.FG_STORAGE) {
      await window.FG_STORAGE.addSeparateTranslation(clientUuid, cleanLang, cleanText);
    }

    try {
      await fetch(`/api/inspections/${encodeURIComponent(clientUuid)}/translations`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ lang: cleanLang, text: cleanText, source: "technician_translation" }),
      });
    } catch (_err) {
      // Saved locally in IndexedDB even when offline
    }

    if (window.FG_STORAGE) {
      window.FG_STORAGE.showToast(`${tr("history.trans_saved_toast", "Saved separate translation note.")} (${cleanLang.toUpperCase()})`);
    }
    await loadHistory();
  }

  async function loadHistory() {
    if (window.FG_I18N && window.FG_I18N.ready) await window.FG_I18N.ready;

    const localList = window.FG_STORAGE ? await window.FG_STORAGE.getAllInspections() : [];
    let serverList = [];
    try {
      const resp = await fetch("/api/inspections", { cache: "no-store" });
      if (resp.ok) {
        const data = await resp.json();
        serverList = data.inspections || [];
      }
    } catch (_err) {
      // Offline fallback to IndexedDB
    }

    const merged = new Map();
    serverList.forEach((rec) => merged.set(rec.client_uuid, rec));
    localList.forEach((rec) => {
      const existing = merged.get(rec.client_uuid);
      if (!existing) {
        merged.set(rec.client_uuid, rec);
      } else {
        merged.set(
          rec.client_uuid,
          Object.assign({}, existing, {
            image_blob: rec.image_blob || null,
            audio_blob: rec.audio_blob || null,
            translated_notes: Object.keys(existing.translated_notes || {}).length
              ? existing.translated_notes
              : rec.translated_notes || {},
          })
        );
      }
    });

    allInspections = Array.from(merged.values()).sort((a, b) =>
      String(b.captured_at || "").localeCompare(String(a.captured_at || ""))
    );

    const searchInput = document.getElementById("fg-history-search");
    renderList(searchInput ? searchInput.value : "");
  }

  document.addEventListener("DOMContentLoaded", () => {
    const searchInput = document.getElementById("fg-history-search");
    if (searchInput) {
      searchInput.addEventListener("input", () => renderList(searchInput.value));
    }
    loadHistory();
  });

  window.addEventListener("fg:storage-updated", loadHistory);
  window.addEventListener("fg:language-changed", () => {
    const searchInput = document.getElementById("fg-history-search");
    renderList(searchInput ? searchInput.value : "");
  });
})();

/**
 * FIELDGENIUS Dashboard Live Ledger Hydrator
 * Awaits FG_I18N.ready and re-renders cleanly on language change without modifying
 * user-recorded observations.
 */

(function () {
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

  async function loadMergedInspections() {
    const localList = window.FG_STORAGE ? await window.FG_STORAGE.getAllInspections() : [];
    let serverList = [];
    try {
      const resp = await fetch("/api/inspections", { cache: "no-store" });
      if (resp.ok) {
        const data = await resp.json();
        serverList = data.inspections || [];
      }
    } catch (_err) {
      // Offline — use IndexedDB records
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

    return Array.from(merged.values()).sort((a, b) =>
      String(b.captured_at || "").localeCompare(String(a.captured_at || ""))
    );
  }

  async function renderDashboardData() {
    if (window.FG_I18N && window.FG_I18N.ready) await window.FG_I18N.ready;
    if (!window.FG_STORAGE) return;

    try {
      const [inspections, pendingCount] = await Promise.all([
        loadMergedInspections(),
        window.FG_STORAGE.getPendingSyncCount(),
      ]);

      const completedEl = document.getElementById("fg-stat-completed");
      const pendingEl = document.getElementById("fg-stat-pending");
      const recentEl = document.getElementById("fg-recent-activity");

      if (completedEl) completedEl.textContent = String(inspections.length);
      if (pendingEl) pendingEl.textContent = String(pendingCount);

      if (!recentEl) return;

      if (inspections.length === 0) {
        recentEl.innerHTML = `
          <div class="welcome-empty">
            <div class="welcome-empty-eyebrow">${escapeHtml(tr("dash.welcome_eyebrow", "READY FOR FIRST FIELD LOG"))}</div>
            <h3 class="welcome-empty-title">${escapeHtml(tr("dash.welcome_title", "Begin your plant's inspection memory"))}</h3>
            <p class="lead-copy" style="font-size:0.88rem;margin-bottom:14px;">${escapeHtml(tr("dash.recent_empty", "No inspections have been logged yet."))}</p>
            <a href="/inspect" class="btn btn-primary btn-sm">${escapeHtml(tr("dash.cta_first_inspection", "Begin First Inspection"))}</a>
          </div>
        `;
        return;
      }

      recentEl.innerHTML = inspections
        .slice(0, 5)
        .map((item) => {
          const thumbUrl =
            item.image_blob instanceof Blob
              ? URL.createObjectURL(item.image_blob)
              : item.image_url || "";
          const dt = item.captured_at ? new Date(item.captured_at).toLocaleString() : "";
          const note =
            item.manual_notes ||
            item.voice_transcript ||
            item.ocr_text ||
            tr("dash.photo_logged", "Photograph logged");
          const syncBadge =
            item.sync_status === "synced"
              ? `<span class="badge badge--active">${escapeHtml(tr("history.sync_synced", "Synced"))}</span>`
              : `<span class="badge badge--signal">${escapeHtml(tr("history.sync_pending", "Pending Sync"))}</span>`;

          const obsLangCode = (item.observation_language || "en").toLowerCase();
          const obsLangMeta = window.FG_I18N ? window.FG_I18N.getLangMeta(obsLangCode) : null;
          const obsLangDisplay = obsLangMeta
            ? `${obsLangMeta.name} (${obsLangCode.toUpperCase()})`
            : obsLangCode.toUpperCase();

          const isSample = window.FG_STORAGE && window.FG_STORAGE.isSampleRecord(item);

          return `
            <div class="activity-row">
              <div class="thumb-plate">
                ${thumbUrl ? `<img src="${thumbUrl}" alt="${escapeHtml(item.asset_tag)}" style="width:100%;height:100%;object-fit:cover;">` : escapeHtml(tr("history.no_photo", "NO PHOTO"))}
              </div>
              <div>
                <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;">
                  <div style="display:flex;align-items:center;gap:6px;flex-wrap:wrap;">
                    <span class="tag-code">${escapeHtml(item.asset_tag)}</span>
                    ${syncBadge}
                    <span class="badge badge--muted">${escapeHtml(obsLangCode.toUpperCase())}</span>
                    ${isSample ? `<span class="badge badge--warn">${escapeHtml(tr("badge.demo_sample", "Demo / Sample"))}</span>` : ""}
                  </div>
                  <span class="mono muted" style="font-size:0.74rem;">${escapeHtml(dt)}</span>
                </div>
                <div class="obs-quote-block">
                  <div class="obs-quote-meta">${escapeHtml(tr("obs.original_note_prefix", "Original Technician Note — Recorded in"))} ${escapeHtml(obsLangDisplay)}</div>
                  <p class="obs-quote-text">${escapeHtml(note)}</p>
                </div>
                ${window.FG_TRANSLATIONS ? window.FG_TRANSLATIONS.renderControls(item) : ""}
                <div style="display:flex;gap:12px;font-size:0.78rem;margin-top:6px;">
                  <span class="muted">${escapeHtml(tr("dash.decision_label", "Decision"))}: <strong>${escapeHtml(fmtAssess(item.inspector_assessment))}</strong></span>
                  <a href="/knowledge?asset=${encodeURIComponent(item.asset_tag)}" class="mono" style="color:var(--orange);font-weight:700;">${escapeHtml(tr("dash.btn_timeline", "Timeline"))} &rarr;</a>
                </div>
              </div>
            </div>
          `;
        })
        .join("");

      if (window.FG_TRANSLATIONS) {
        window.FG_TRANSLATIONS.bindEvents(recentEl, renderDashboardData);
      }
    } catch (err) {
      console.error("Dashboard hydration error:", err);
    }
  }

  document.addEventListener("DOMContentLoaded", renderDashboardData);
  window.addEventListener("fg:storage-updated", renderDashboardData);
  window.addEventListener("fg:language-changed", renderDashboardData);
})();

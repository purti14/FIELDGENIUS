/**
 * FIELDGENIUS Interactive Previous-vs-Current Image Comparison Component
 * Fully localized via FG_I18N.t(...) while keeping original technician notes untouched.
 */

window.FG_COMPARE = (function () {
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

  function resolvePhotoUrl(record) {
    if (!record) return "";
    if (record.image_blob instanceof Blob) {
      return URL.createObjectURL(record.image_blob);
    }
    return record.image_url || "";
  }

  function render(container, options) {
    if (!container) return;
    const { previous, current, diffImageUrl, opencvComparison, assetTag } = options || {};

    if (!previous || !current) {
      container.innerHTML = `<div class="instrument-status" style="margin-bottom:0;">
        ${escapeHtml(tr("compare.need_two", "Record at least two inspections for this component to compare previous and current photographs side by side."))}
      </div>`;
      return;
    }

    const prevUrl = resolvePhotoUrl(previous);
    const currUrl = resolvePhotoUrl(current);
    const hasDiff = Boolean(diffImageUrl);
    const prevDate = previous.captured_at ? new Date(previous.captured_at).toLocaleString() : "";
    const currDate = current.captured_at ? new Date(current.captured_at).toLocaleString() : "";
    const prevNote = previous.manual_notes || previous.voice_transcript || tr("history.no_obs_text", "No written observation recorded.");
    const currNote = current.manual_notes || current.voice_transcript || tr("history.no_obs_text", "No written observation recorded.");

    const uid = "cmp-" + Math.random().toString(36).slice(2, 8);

    container.innerHTML = `
      <div class="compare-tabs" role="tablist">
        <button type="button" class="compare-tab active" data-mode="side">${escapeHtml(tr("compare.tab_side", "Side-by-Side"))}</button>
        <button type="button" class="compare-tab" data-mode="slider" ${prevUrl && currUrl ? "" : "disabled"}>${escapeHtml(tr("compare.tab_slider", "Interactive Slider"))}</button>
        <button type="button" class="compare-tab" data-mode="diff" ${hasDiff ? "" : "disabled"}>${escapeHtml(hasDiff ? tr("compare.tab_diff", "OpenCV Visual Diff") : tr("compare.tab_diff_pending", "OpenCV Visual Diff (Pending)"))}</button>
      </div>

      <div class="compare-pane" data-pane="side">
        <div class="compare-grid">
          <div class="photo-plate">
            <div class="photo-plate-caption">
              <span>${escapeHtml(tr("compare.prev_label", "Previous Inspection"))}</span>
              <span class="muted">${escapeHtml(prevDate)}</span>
            </div>
            ${
              prevUrl
                ? `<img src="${prevUrl}" alt="Previous inspection of ${escapeHtml(assetTag)}">`
                : `<div style="aspect-ratio:4/3;display:grid;place-items:center;font-family:var(--font-mono);font-size:0.78rem;color:var(--olive);border:1px solid var(--grey);">${escapeHtml(tr("history.no_photo", "NO PHOTO"))}</div>`
            }
            <p style="margin:8px 0 0;font-size:0.82rem;">
              <span class="badge badge--muted">${escapeHtml((previous.observation_language || "en").toUpperCase())}</span>
              ${escapeHtml(prevNote)}
            </p>
          </div>

          <div class="photo-plate" style="border-color:var(--orange);">
            <div class="photo-plate-caption">
              <span style="color:var(--orange);">${escapeHtml(tr("compare.curr_label", "Current Inspection"))}</span>
              <span class="muted">${escapeHtml(currDate)}</span>
            </div>
            ${
              currUrl
                ? `<img src="${currUrl}" alt="Current inspection of ${escapeHtml(assetTag)}">`
                : `<div style="aspect-ratio:4/3;display:grid;place-items:center;font-family:var(--font-mono);font-size:0.78rem;color:var(--olive);border:1px solid var(--grey);">${escapeHtml(tr("history.no_photo", "NO PHOTO"))}</div>`
            }
            <p style="margin:8px 0 0;font-size:0.82rem;">
              <span class="badge badge--muted">${escapeHtml((current.observation_language || "en").toUpperCase())}</span>
              ${escapeHtml(currNote)}
            </p>
          </div>
        </div>
      </div>

      <div class="compare-pane" data-pane="slider" hidden>
        ${
          prevUrl && currUrl
            ? `
          <div class="slider-stage" id="${uid}-stage">
            <img src="${currUrl}" alt="Current photograph">
            <div class="slider-overlay" id="${uid}-overlay">
              <img src="${prevUrl}" alt="Previous photograph" id="${uid}-prev-img">
            </div>
            <span class="slider-label slider-label--left">${escapeHtml(tr("compare.slider_prev", "Previous"))}</span>
            <span class="slider-label slider-label--right">${escapeHtml(tr("compare.slider_curr", "Current"))}</span>
          </div>
          <div class="slider-range-wrap">
            <span class="mono muted" style="font-size:0.74rem;">${escapeHtml(tr("compare.slider_prev", "Previous"))}</span>
            <input type="range" min="0" max="100" value="50" id="${uid}-range">
            <span class="mono" style="font-size:0.74rem;color:var(--orange);font-weight:700;">${escapeHtml(tr("compare.slider_curr", "Current"))}</span>
          </div>
        `
            : `<div class="instrument-status">${escapeHtml(tr("compare.need_both_photos", "Both inspections need photographs to use the slider comparison."))}</div>`
        }
      </div>

      <div class="compare-pane" data-pane="diff" hidden>
        ${
          hasDiff
            ? `
          <div class="photo-plate" style="max-width:760px;border-color:var(--orange);">
            <div class="photo-plate-caption">
              <span style="color:var(--orange);">${escapeHtml(tr("compare.diff_overlay_title", "OpenCV Visual Difference Overlay"))}</span>
              <span class="muted">${escapeHtml(opencvComparison?.alignment_method || "aligned")}</span>
            </div>
            <img src="${escapeHtml(diffImageUrl)}" alt="OpenCV visual difference overlay">
          </div>
        `
            : `<div class="instrument-status">${escapeHtml(tr("compare.diff_unavailable", "OpenCV difference overlay is generated when synced with the local server."))}</div>`
        }
      </div>

      ${
        opencvComparison
          ? `
        <div class="cv-metrics-grid" style="margin-top:12px;">
          <div class="cv-metric-box">
            <div class="cv-metric-val">${escapeHtml(opencvComparison.changed_area_pct)}%</div>
            <div class="cv-metric-lbl">${escapeHtml(tr("compare.metric_diff_area", "Visual Diff Area"))}</div>
          </div>
          <div class="cv-metric-box">
            <div class="cv-metric-val">${escapeHtml(opencvComparison.change_region_count)}</div>
            <div class="cv-metric-lbl">${escapeHtml(tr("compare.metric_regions", "Highlighted Regions"))}</div>
          </div>
          <div class="cv-metric-box">
            <div class="cv-metric-val">${escapeHtml(opencvComparison.alignment_method)}</div>
            <div class="cv-metric-lbl">${escapeHtml(tr("compare.metric_alignment", "Alignment Method"))}</div>
          </div>
        </div>
        <div class="instrument-status instrument-status--signal" style="margin-bottom:0;">
          <strong>${escapeHtml(tr("compare.human_review_label", "Human Review Indicator:"))}</strong> ${escapeHtml(opencvComparison.human_review_note)}
        </div>
      `
          : `
        <div class="instrument-status" style="margin-top:12px;margin-bottom:0;">
          ${escapeHtml(tr("compare.direct_note", "Compare previous and current photographs directly."))}
        </div>
      `
      }
    `;

    const tabs = container.querySelectorAll(".compare-tab");
    const panes = container.querySelectorAll(".compare-pane");
    tabs.forEach((tab) => {
      tab.addEventListener("click", () => {
        if (tab.disabled) return;
        const mode = tab.getAttribute("data-mode");
        tabs.forEach((t) => t.classList.toggle("active", t === tab));
        panes.forEach((p) => {
          p.hidden = p.getAttribute("data-pane") !== mode;
        });
        if (mode === "slider") syncSliderWidth();
      });
    });

    const range = container.querySelector(`#${uid}-range`);
    const overlay = container.querySelector(`#${uid}-overlay`);
    const stage = container.querySelector(`#${uid}-stage`);
    const prevImg = container.querySelector(`#${uid}-prev-img`);

    function syncSliderWidth() {
      if (!stage || !prevImg) return;
      prevImg.style.width = `${stage.clientWidth}px`;
    }

    if (range && overlay) {
      range.addEventListener("input", () => {
        overlay.style.width = `${range.value}%`;
      });
      window.addEventListener("resize", syncSliderWidth);
      setTimeout(syncSliderWidth, 60);
    }
  }

  return { render };
})();

/**
 * FIELDGENIUS Industrial Knowledge Memory Timeline (/knowledge)
 * Fully localized interface labels via FG_I18N.t(...) while keeping all recorded
 * technician observations untouched in their original languages.
 */

(function () {
  let lastPlaybooks = null;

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

  function renderPlaybookCards(entries, activeAssetTag) {
    lastPlaybooks = entries;
    const grid = document.getElementById("fg-playbooks-grid");
    const countEl = document.getElementById("fg-playbook-count");
    if (!grid) return;

    if (countEl) countEl.textContent = `${entries.length} ${tr("memory.playbooks_suffix", "PLAYBOOKS")}`;

    if (!entries.length) {
      grid.innerHTML = `<div class="journal-panel"><p class="muted" style="margin:0;">${escapeHtml(tr("memory.pb_none", "No matching playbooks found."))}</p></div>`;
      return;
    }

    const upper = (activeAssetTag || "").toUpperCase();
    grid.innerHTML = entries
      .map((entry) => {
        const isMatch = (entry.asset_tag || "").toUpperCase() === upper;
        return `
          <article class="playbook-card" data-asset-tag="${escapeHtml(entry.asset_tag || "")}"
                   style="border-top-color:${isMatch ? "var(--orange)" : "var(--olive)"};border-top-width:${isMatch ? "3px" : "2px"};">
            <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;margin-bottom:8px;">
              <span class="tag-code">${escapeHtml(entry.asset_tag || entry.asset_category || "GENERAL")}</span>
              <span class="section-meta">${escapeHtml(entry.asset_category || "Playbook")}</span>
            </div>
            <h3 class="step-title" style="margin-bottom:8px;">${escapeHtml(entry.title)}</h3>
            <p style="margin:0 0 6px;font-size:0.86rem;"><strong>${escapeHtml(tr("memory.probable_cause", "Probable Cause"))}:</strong> ${escapeHtml(entry.probable_cause)}</p>
            <p style="margin:0;font-size:0.86rem;"><strong>${escapeHtml(tr("memory.recommended_action", "Recommended Action"))}:</strong> ${escapeHtml(entry.recommended_action)}</p>
            ${
              entry.safety_precautions
                ? `<div class="safety-callout"><strong>${escapeHtml(tr("memory.safety_precaution", "Safety Precaution"))}:</strong> ${escapeHtml(entry.safety_precautions)}</div>`
                : ""
            }
          </article>
        `;
      })
      .join("");
  }

  function renderSeparateTranslations(translatedNotes) {
    if (!translatedNotes || typeof translatedNotes !== "object") return "";
    const pairs = Object.entries(translatedNotes);
    if (!pairs.length) return "";
    return `
      <div style="margin:8px 0;padding:8px 10px;background:var(--ivory);border-left:3px solid var(--olive);font-size:0.8rem;">
        <div class="mono muted" style="font-size:0.68rem;font-weight:700;margin-bottom:4px;">${escapeHtml(tr("history.trans_header", "SEPARATE TRANSLATION NOTE (ORIGINAL PRESERVED)"))}</div>
        ${pairs
          .map(
            ([lang, v]) =>
              `<div><strong>${escapeHtml(lang.toUpperCase())}:</strong> ${escapeHtml(typeof v === "string" ? v : v.text || "")}</div>`
          )
          .join("")}
      </div>
    `;
  }

  async function renderComponentTimeline(assetTag) {
    if (window.FG_I18N && window.FG_I18N.ready) await window.FG_I18N.ready;

    const normalized = (assetTag || "").trim().toUpperCase();
    const tagPill = document.getElementById("fg-compare-component-tag");
    const countEl = document.getElementById("fg-timeline-count");
    const compareContainer = document.getElementById("fg-compare-container");
    const timelineContainer = document.getElementById("fg-timeline-container");
    const inspectLink = document.getElementById("fg-memory-inspect-link");

    if (tagPill) tagPill.textContent = normalized || tr("memory.all_components", "ALL");
    if (inspectLink && normalized) {
      inspectLink.href = `/inspect?asset=${encodeURIComponent(normalized)}`;
    }

    const localRecords = window.FG_STORAGE
      ? await window.FG_STORAGE.getInspectionsByAsset(normalized)
      : [];

    let serverMemory = null;
    try {
      const resp = await fetch(`/api/knowledge/component/${encodeURIComponent(normalized)}`, {
        cache: "no-store",
      });
      if (resp.ok) serverMemory = await resp.json();
    } catch (_err) {
      // Offline — use IndexedDB records seamlessly
    }

    const merged = new Map();
    (serverMemory?.timeline || []).forEach((rec) => merged.set(rec.client_uuid, rec));
    localRecords.forEach((rec) => {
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

    const recordsDesc = Array.from(merged.values()).sort((a, b) =>
      String(b.captured_at || "").localeCompare(String(a.captured_at || ""))
    );

    if (countEl) countEl.textContent = `${recordsDesc.length} ${tr("memory.records_suffix", "RECORDS")}`;

    if (compareContainer && window.FG_COMPARE) {
      if (recordsDesc.length >= 2) {
        const current = recordsDesc[0];
        const previous = recordsDesc[1];
        const cvComp =
          current.local_cv_indicators?.comparison_vs_previous ||
          serverMemory?.comparison?.opencv_comparison ||
          null;
        const diffUrl =
          current.comparison_diff_url || serverMemory?.comparison?.diff_image_url || "";

        window.FG_COMPARE.render(compareContainer, {
          assetTag: normalized,
          previous,
          current,
          diffImageUrl: diffUrl,
          opencvComparison: cvComp,
        });
      } else {
        window.FG_COMPARE.render(compareContainer, { assetTag: normalized });
      }
    }

    if (!timelineContainer) return;

    if (recordsDesc.length === 0) {
      timelineContainer.innerHTML = `<div class="journal-panel" style="margin-bottom:24px;"><p class="muted" style="margin:0;">${escapeHtml(
        tr("memory.timeline_empty", "No inspections recorded yet for this component. Maintenance playbooks are shown below.")
      )}</p></div>`;
      return;
    }

    const total = recordsDesc.length;
    const nodesHtml = recordsDesc
      .map((rec, idx) => {
        let stageBadge = "";
        if (idx === 0 && total === 1) {
          stageBadge = `<span class="badge badge--signal">${escapeHtml(tr("memory.first_inspection", "First Inspection"))} &middot; ${escapeHtml(tr("memory.current_inspection", "Current Inspection"))}</span>`;
        } else if (idx === 0) {
          stageBadge = `<span class="badge badge--signal">${escapeHtml(tr("memory.current_inspection", "Current Inspection"))}</span>`;
        } else if (idx === total - 1) {
          stageBadge = `<span class="badge badge--active">${escapeHtml(tr("memory.first_inspection", "First Inspection"))}</span>`;
        } else {
          stageBadge = `<span class="badge badge--info">${escapeHtml(tr("memory.previous_inspection", "Previous Inspection"))} #${total - idx}</span>`;
        }

        const photoUrl =
          rec.image_blob instanceof Blob
            ? URL.createObjectURL(rec.image_blob)
            : rec.image_url || "";
        const audioUrl =
          rec.audio_blob instanceof Blob
            ? URL.createObjectURL(rec.audio_blob)
            : rec.audio_url || "";
        const isCurrent = idx === 0;
        const cv = rec.local_cv_indicators;
        const gem = rec.gemini_observations;
        const isSample = window.FG_STORAGE && window.FG_STORAGE.isSampleRecord(rec);

        return `
          <article class="timeline-node ${isCurrent ? "timeline-node--current" : ""}">
            <div class="timeline-node-head">
              <div style="display:flex;gap:6px;align-items:center;flex-wrap:wrap;">
                ${stageBadge}
                <span class="badge badge--muted">${escapeHtml(tr("history.orig_lang_prefix", "ORIG:"))} ${escapeHtml((rec.observation_language || "en").toUpperCase())}</span>
                <span class="badge badge--info">${escapeHtml(fmtAssess(rec.inspector_assessment))}</span>
                ${isSample ? `<span class="badge badge--warn">${escapeHtml(tr("badge.demo_sample", "Demo / Sample"))}</span>` : ""}
                ${audioUrl ? `<span class="badge badge--active">${escapeHtml(tr("history.badge_audio", "Audio Recorded"))}</span>` : ""}
              </div>
              <span class="mono muted" style="font-size:0.78rem;">${escapeHtml(new Date(rec.captured_at).toLocaleString())}</span>
            </div>

            <div class="timeline-body-grid">
              <div>
                ${
                  photoUrl
                    ? `<img src="${photoUrl}" alt="${escapeHtml(normalized)}" style="width:100%;aspect-ratio:4/3;object-fit:cover;border:1px solid var(--grey);">`
                    : `<div style="aspect-ratio:4/3;display:grid;place-items:center;background:var(--ivory);border:1px solid var(--grey);font-family:var(--font-mono);font-size:0.74rem;color:var(--olive);">${escapeHtml(tr("history.no_photo", "NO PHOTO"))}</div>`
                }
                ${
                  rec.annotated_image_url
                    ? `<a href="${escapeHtml(rec.annotated_image_url)}" target="_blank" rel="noopener" class="mono" style="display:inline-block;margin-top:6px;font-size:0.72rem;color:var(--orange);font-weight:700;">${escapeHtml(tr("history.view_overlay", "View OpenCV Overlay"))} &rarr;</a>`
                    : ""
                }
              </div>

              <div>
                <div class="muted" style="font-size:0.78rem;margin-bottom:6px;">
                  ${escapeHtml(tr("history.technician_label", "Technician:"))} <strong>${escapeHtml(rec.inspector_name || "Field Technician")}</strong>
                </div>
                <div class="obs-quote-block">
                  <div class="obs-quote-meta">${escapeHtml(tr("obs.original_note_prefix", "Original Technician Note — Recorded in"))} ${escapeHtml((window.FG_I18N && window.FG_I18N.getLangMeta(rec.observation_language || "en")?.name) || (rec.observation_language || "en").toUpperCase())} (${escapeHtml((rec.observation_language || "en").toUpperCase())})</div>
                  <p class="obs-quote-text">${escapeHtml(rec.manual_notes || rec.voice_transcript || tr("history.no_obs_text", "No written observation recorded."))}</p>
                </div>
                ${window.FG_TRANSLATIONS ? window.FG_TRANSLATIONS.renderControls(rec) : renderSeparateTranslations(rec.translated_notes)}
                ${
                  rec.ocr_text
                    ? `<p class="mono muted" style="margin:0 0 8px;font-size:0.78rem;"><strong>OCR (${escapeHtml(rec.ocr_language || "eng")}):</strong> ${escapeHtml(rec.ocr_text)}</p>`
                    : ""
                }
                ${
                  audioUrl
                    ? `<div style="margin:8px 0;"><audio controls src="${audioUrl}"></audio></div>`
                    : ""
                }
                ${
                  cv && cv.indicators
                    ? `<div style="margin:8px 0;padding:8px 10px;background:var(--ivory);border:1px solid var(--grey);font-size:0.78rem;">
                        <strong>${escapeHtml(tr("memory.cv_indicators_label", "OpenCV Baseline Indicators (Human Review):"))}</strong>
                        ${escapeHtml(tr("history.cv_warm", "Warm hue"))} ${escapeHtml(cv.indicators.warm_hue_coverage_pct)}% &middot;
                        ${escapeHtml(tr("memory.cv_dark", "Dark contrast"))} ${escapeHtml(cv.indicators.dark_contrast_coverage_pct)}% &middot;
                        ${escapeHtml(tr("history.cv_edge", "Edge density"))} ${escapeHtml(cv.indicators.edge_density_pct)}%
                        ${
                          cv.comparison_vs_previous
                            ? `<div style="margin-top:4px;color:var(--ink-signal);"><strong>${escapeHtml(tr("history.cv_diff_label", "Visual Diff vs Prev:"))}</strong> ${escapeHtml(cv.comparison_vs_previous.changed_area_pct)}% (${escapeHtml(cv.comparison_vs_previous.alignment_method)})</div>`
                            : ""
                        }
                      </div>`
                    : ""
                }
                ${
                  gem && gem.summary
                    ? `<div style="margin:8px 0;padding:8px 10px;background:var(--surface-signal);border:1px solid var(--grey);border-left:3px solid var(--orange);font-size:0.78rem;">
                        <strong>${escapeHtml(tr("inspect.ai_gemini_title", "Gemini Vision Observations (Optional Online)"))}:</strong>
                        ${escapeHtml(gem.summary)}
                      </div>`
                    : ""
                }
                ${
                  rec.corrective_action
                    ? `<p style="margin:8px 0 0;font-size:0.84rem;"><strong>${escapeHtml(tr("memory.decision_action_label", "Decision / Corrective Action:"))}</strong> ${escapeHtml(rec.corrective_action)}</p>`
                    : ""
                }
                <div style="display:flex;gap:6px;flex-wrap:wrap;margin-top:10px;">
                  <button type="button" class="btn btn-sm fg-tl-pdf-btn" data-uuid="${escapeHtml(rec.client_uuid)}">${escapeHtml(tr("pdf.download_offline", "PDF Report (Offline)"))}</button>
                  ${
                    rec.sync_status === "synced"
                      ? `<a href="/api/reports/${encodeURIComponent(rec.client_uuid)}/pdf" class="btn btn-sm btn-ghost">${escapeHtml(tr("pdf.download_server", "Archival PDF"))}</a>`
                      : ""
                  }
                </div>
              </div>
            </div>
          </article>
        `;
      })
      .join("");

    timelineContainer.innerHTML = `<div class="timeline">${nodesHtml}</div>`;
    if (window.FG_TRANSLATIONS) {
      window.FG_TRANSLATIONS.bindEvents(timelineContainer, () => renderComponentTimeline(normalized));
    }
    timelineContainer.querySelectorAll(".fg-tl-pdf-btn").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const uuid = btn.getAttribute("data-uuid");
        const idx = recordsDesc.findIndex((r) => r.client_uuid === uuid);
        if (idx < 0 || !window.FG_PDF_LOCAL) return;
        const prev = idx + 1 < recordsDesc.length ? recordsDesc[idx + 1] : null;
        try {
          const fn = await window.FG_PDF_LOCAL.generateAndDownload(recordsDesc[idx], prev);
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

  async function runPlaybookSearch(query, activeTag) {
    try {
      const resp = await fetch(
        `/api/knowledge/search?q=${encodeURIComponent(query)}&asset_tag=${encodeURIComponent(query ? "" : activeTag)}`,
        { cache: "no-store" }
      );
      if (resp.ok) {
        const data = await resp.json();
        renderPlaybookCards(data.entries || [], activeTag);
        return;
      }
    } catch (_err) {
      // Offline fallback
    }
    if (window.FG_STORAGE) {
      const cached = await window.FG_STORAGE.getCachedKnowledge();
      const q = (query || "").trim().toLowerCase();
      const filtered = q
        ? cached.filter((e) =>
            [e.title, e.asset_tag, e.symptom_keywords, e.probable_cause, e.recommended_action]
              .join(" ")
              .toLowerCase()
              .includes(q)
          )
        : cached;
      renderPlaybookCards(filtered, activeTag);
    }
  }

  async function init() {
    const select = document.getElementById("fg-memory-asset-select");
    if (!select) return;

    if (window.FG_I18N && window.FG_I18N.ready) await window.FG_I18N.ready;

    const existingValues = new Set(Array.from(select.options).map((o) => o.value.toUpperCase()));
    const addOptionIfMissing = (tag) => {
      const clean = (tag || "").toUpperCase();
      if (clean && !existingValues.has(clean)) {
        existingValues.add(clean);
        const opt = document.createElement("option");
        opt.value = clean;
        opt.textContent = `${clean} — ${tr("memory.field_component", "Field Component")}`;
        select.appendChild(opt);
      }
    };

    if (window.FG_STORAGE) {
      const localAll = await window.FG_STORAGE.getAllInspections();
      localAll.forEach((r) => addOptionIfMissing(r.asset_tag));
    }
    try {
      const resp = await fetch("/api/inspections", { cache: "no-store" });
      if (resp.ok) {
        const data = await resp.json();
        (data.inspections || []).forEach((r) => addOptionIfMissing(r.asset_tag));
      }
    } catch (_err) {
      // Offline
    }

    const params = new URLSearchParams(window.location.search);
    const requested = (params.get("asset") || "").toUpperCase();
    if (requested && Array.from(select.options).some((o) => o.value.toUpperCase() === requested)) {
      select.value = requested;
    }

    select.addEventListener("change", () => {
      renderComponentTimeline(select.value);
      const searchEl = document.getElementById("fg-playbook-search");
      runPlaybookSearch(searchEl ? searchEl.value : "", select.value);
    });

    const searchInput = document.getElementById("fg-playbook-search");
    if (searchInput) {
      let timer = null;
      searchInput.addEventListener("input", () => {
        clearTimeout(timer);
        timer = setTimeout(() => runPlaybookSearch(searchInput.value, select.value), 200);
      });
    }

    const toggleBtn = document.getElementById("fg-btn-toggle-playbook-form");
    const cancelBtn = document.getElementById("fg-btn-cancel-playbook");
    const pbForm = document.getElementById("fg-playbook-form");

    if (toggleBtn && pbForm) {
      toggleBtn.addEventListener("click", () => {
        pbForm.hidden = !pbForm.hidden;
        const tagField = document.getElementById("fg-pb-tag");
        if (tagField && !tagField.value) tagField.value = select.value;
      });
    }
    if (cancelBtn && pbForm) {
      cancelBtn.addEventListener("click", () => {
        pbForm.hidden = true;
      });
    }
    if (pbForm) {
      pbForm.addEventListener("submit", async (e) => {
        e.preventDefault();
        const payload = {
          title: document.getElementById("fg-pb-title")?.value || "",
          asset_tag: document.getElementById("fg-pb-tag")?.value || "",
          probable_cause: document.getElementById("fg-pb-cause")?.value || "",
          recommended_action: document.getElementById("fg-pb-action")?.value || "",
        };
        try {
          const resp = await fetch("/api/knowledge/entries", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(payload),
          });
          const data = await resp.json();
          if (!resp.ok) throw new Error(data.error || `HTTP ${resp.status}`);
          pbForm.reset();
          pbForm.hidden = true;
          if (window.FG_STORAGE) {
            window.FG_STORAGE.showToast(tr("memory.pb_saved_toast", "Playbook saved to Industrial Knowledge Memory."));
          }
          await runPlaybookSearch("", select.value);
        } catch (err) {
          if (window.FG_STORAGE) {
            window.FG_STORAGE.showToast(`${tr("memory.pb_error", "Unable to save playbook:")} ${err.message}`);
          }
        }
      });
    }

    renderComponentTimeline(select.value);
  }

  document.addEventListener("DOMContentLoaded", init);
  window.addEventListener("fg:storage-updated", () => {
    const select = document.getElementById("fg-memory-asset-select");
    if (select) renderComponentTimeline(select.value);
  });
  window.addEventListener("fg:language-changed", () => {
    const select = document.getElementById("fg-memory-asset-select");
    if (select) {
      renderComponentTimeline(select.value);
      if (lastPlaybooks) {
        renderPlaybookCards(lastPlaybooks, select.value);
      } else {
        const countEl = document.getElementById("fg-playbook-count");
        const cards = document.querySelectorAll("#fg-playbooks-grid .playbook-card");
        if (countEl) countEl.textContent = `${cards.length} ${tr("memory.playbooks_suffix", "PLAYBOOKS")}`;
      }
    }
  });
})();

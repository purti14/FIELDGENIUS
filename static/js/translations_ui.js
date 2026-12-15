/**
 * FIELDGENIUS Optional Separate Translation UI Helper
 * Renders View Translation / Hide Translation toggle, Remove Translation button,
 * and + Add Translation button on inspection records across Dashboard, History,
 * and Knowledge Memory WITHOUT ever modifying original technician observations.
 */

window.FG_TRANSLATIONS = (function () {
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

  function renderControls(item) {
    const uuid = item.client_uuid || "";
    const notes = item.translated_notes && typeof item.translated_notes === "object"
      ? item.translated_notes
      : {};
    const entries = Object.entries(notes);
    const hasTranslations = entries.length > 0;

    const drawerHtml = hasTranslations
      ? `
        <div class="translation-drawer" data-trans-drawer="${escapeHtml(uuid)}" hidden>
          <div class="mono muted" style="font-size:0.68rem;font-weight:700;margin-bottom:5px;">
            ${escapeHtml(tr("history.trans_header", "SEPARATE TRANSLATION NOTE (ORIGINAL PRESERVED)"))}
          </div>
          ${entries
            .map(([lang, val]) => {
              const text = typeof val === "string" ? val : val?.text || "";
              return `
                <div class="translation-entry">
                  <div>
                    <strong>${escapeHtml(lang.toUpperCase())}:</strong> ${escapeHtml(text)}
                  </div>
                  <button type="button" class="btn-link-danger fg-remove-trans-btn"
                          data-uuid="${escapeHtml(uuid)}" data-lang="${escapeHtml(lang)}">
                    ${escapeHtml(tr("trans.remove", "Remove"))}
                  </button>
                </div>
              `;
            })
            .join("")}
        </div>
      `
      : "";

    const toggleBtnHtml = hasTranslations
      ? `
        <button type="button" class="btn btn-sm fg-toggle-trans-btn" data-uuid="${escapeHtml(uuid)}" aria-expanded="false">
          ${escapeHtml(tr("trans.view", "View Translation"))} (${entries.length})
        </button>
      `
      : "";

    const addBtnHtml = `
      <button type="button" class="btn btn-sm btn-ghost fg-add-trans-btn" data-uuid="${escapeHtml(uuid)}">
        ${escapeHtml(tr("history.btn_add_translation", "+ Add Translation"))}
      </button>
    `;

    return `
      ${drawerHtml}
      <div class="translation-toggle-row">
        ${toggleBtnHtml}
        ${addBtnHtml}
      </div>
    `;
  }

  function bindEvents(root, onChanged) {
    if (!root) return;

    root.querySelectorAll(".fg-toggle-trans-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        const uuid = btn.getAttribute("data-uuid");
        const drawer = root.querySelector(`[data-trans-drawer="${CSS.escape(uuid)}"]`);
        if (!drawer) return;
        const willShow = drawer.hidden;
        drawer.hidden = !willShow;
        btn.setAttribute("aria-expanded", willShow ? "true" : "false");
        const count = drawer.querySelectorAll(".translation-entry").length;
        btn.textContent = willShow
          ? tr("trans.hide", "Hide Translation")
          : `${tr("trans.view", "View Translation")} (${count})`;
      });
    });

    root.querySelectorAll(".fg-add-trans-btn").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const uuid = btn.getAttribute("data-uuid");
        const defaultTarget = window.FG_I18N && window.FG_I18N.getLanguage() === "hi" ? "hi" : "en";
        const targetLang = window.prompt(
          tr("history.trans_prompt_lang", "Target translation language code (e.g. en, hi, mr, ta):"),
          defaultTarget
        );
        if (!targetLang || !targetLang.trim()) return;
        const text = window.prompt(
          tr("history.trans_prompt_text", "Enter separate translation note (original observation will NOT be modified):")
        );
        if (!text || !text.trim()) return;

        const cleanLang = targetLang.trim().toLowerCase();
        const cleanText = text.trim();

        if (window.FG_STORAGE) {
          await window.FG_STORAGE.addSeparateTranslation(uuid, cleanLang, cleanText);
        }
        try {
          await fetch(`/api/inspections/${encodeURIComponent(uuid)}/translations`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ lang: cleanLang, text: cleanText, source: "technician_translation" }),
          });
        } catch (_err) {
          // Stored locally in IndexedDB when offline
        }
        if (window.FG_STORAGE) {
          window.FG_STORAGE.showToast(
            `${tr("history.trans_saved_toast", "Saved separate translation note.")} (${cleanLang.toUpperCase()})`
          );
        }
        if (typeof onChanged === "function") await onChanged();
      });
    });

    root.querySelectorAll(".fg-remove-trans-btn").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const uuid = btn.getAttribute("data-uuid");
        const lang = btn.getAttribute("data-lang");
        if (!uuid || !lang) return;

        if (window.FG_STORAGE) {
          await window.FG_STORAGE.removeSeparateTranslation(uuid, lang);
        }
        try {
          await fetch(
            `/api/inspections/${encodeURIComponent(uuid)}/translations/${encodeURIComponent(lang)}`,
            { method: "DELETE" }
          );
        } catch (_err) {
          // Removed locally in IndexedDB
        }
        if (window.FG_STORAGE) {
          window.FG_STORAGE.showToast(
            tr("trans.removed_toast", "Removed optional translation note. Original observation preserved.")
          );
        }
        if (typeof onChanged === "function") await onChanged();
      });
    });
  }

  return {
    renderControls,
    bindEvents,
  };
})();

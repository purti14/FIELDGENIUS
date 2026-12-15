/**
 * FIELDGENIUS Global Multilingual Engine (22 Scheduled Indian Languages + English)
 *
 * Key Architectural Guarantees:
 *  - Original English DOM defaults are snapshotted ONCE into data-i18n-default so
 *    fallback ALWAYS resolves to English — never to a previously rendered Hindi string.
 *  - Dictionaries are fetched fresh when online (network-first via SW) and served from
 *    cache when offline.
 *  - Exposes FG_I18N.ready Promise so dynamic JS modules render in the active language
 *    with zero startup race conditions.
 *  - Controls UI interface language ONLY (fg_ui_language); never overwrites recorded
 *    observations or the technician's chosen observation language.
 */

window.FG_I18N = (function () {
  const STORAGE_KEY = "fg_ui_language";

  let registry = [];
  let enDict = {};
  let activeDict = {};
  let currentLang = localStorage.getItem(STORAGE_KEY) || "en";
  let initialized = false;
  let switchSeq = 0;
  let resolveReady;

  const assetVersion =
    document.querySelector('meta[name="fg-asset-version"]')?.getAttribute("content") || "v6";

  const ready = new Promise((resolve) => {
    resolveReady = resolve;
  });

  function versionedUrl(url) {
    const sep = url.includes("?") ? "&" : "?";
    return `${url}${sep}v=${encodeURIComponent(assetVersion)}`;
  }

  async function fetchJson(url) {
    const resp = await fetch(url, { cache: "no-store" });
    if (!resp.ok) throw new Error(`Failed loading ${url}: ${resp.status}`);
    return resp.json();
  }

  function getLangMeta(code) {
    return (
      registry.find((l) => l.code === code) ||
      registry[0] || {
        code: "en",
        name: "English",
        native_name: "English",
        dir: "ltr",
        ui_status: "implemented",
        ocr_code: "eng",
        ocr_status: "cached",
        asr_status: "audio_record_manual",
      }
    );
  }

  function t(key, fallback) {
    if (activeDict && Object.prototype.hasOwnProperty.call(activeDict, key)) {
      return activeDict[key];
    }
    if (enDict && Object.prototype.hasOwnProperty.call(enDict, key)) {
      return enDict[key];
    }
    return fallback !== undefined ? fallback : key;
  }

  function formatAssessment(code) {
    const clean = (code || "monitor").toLowerCase();
    return t(`assess.${clean}`, clean.replace(/_/g, " "));
  }

  function applyTranslations(root = document) {
    const meta = getLangMeta(currentLang);
    document.documentElement.lang = meta.code;
    document.documentElement.dir = meta.dir || "ltr";

    root.querySelectorAll("[data-i18n]").forEach((el) => {
      const key = el.getAttribute("data-i18n");
      if (!key) return;
      if (el.dataset.i18nDefault === undefined) {
        el.dataset.i18nDefault = el.textContent.trim();
      }
      el.textContent = t(key, el.dataset.i18nDefault);
    });

    root.querySelectorAll("[data-i18n-placeholder]").forEach((el) => {
      const key = el.getAttribute("data-i18n-placeholder");
      if (!key) return;
      if (el.dataset.i18nPlaceholderDefault === undefined) {
        el.dataset.i18nPlaceholderDefault = el.getAttribute("placeholder") || "";
      }
      el.setAttribute("placeholder", t(key, el.dataset.i18nPlaceholderDefault));
    });

    root.querySelectorAll("[data-i18n-title]").forEach((el) => {
      const key = el.getAttribute("data-i18n-title");
      if (!key) return;
      if (el.dataset.i18nTitleDefault === undefined) {
        el.dataset.i18nTitleDefault = el.getAttribute("title") || "";
      }
      el.setAttribute("title", t(key, el.dataset.i18nTitleDefault));
    });

    const selector = document.getElementById("fg-lang-select");
    if (selector) {
      selector.setAttribute("aria-label", t("lang.selector_aria", "Select Interface Language"));
    }

    const fallbackBanner = document.getElementById("fg-lang-fallback-banner");
    if (fallbackBanner) {
      fallbackBanner.hidden = meta.ui_status === "implemented";
    }
  }

  function populateHeaderSelector() {
    const selector = document.getElementById("fg-lang-select");
    if (!selector) return;

    selector.innerHTML = "";

    const implementedGroup = document.createElement("optgroup");
    implementedGroup.label = t("lang.group_active", "Active Interface");

    const plannedGroup = document.createElement("optgroup");
    plannedGroup.label = t("lang.group_registry", "Scheduled Indian Languages");

    registry.forEach((lang) => {
      const opt = document.createElement("option");
      opt.value = lang.code;
      opt.textContent =
        lang.ui_status === "implemented"
          ? `${lang.native_name} (${lang.code.toUpperCase()})`
          : `${lang.native_name} — ${lang.name}`;
      if (lang.code === currentLang) opt.selected = true;

      if (lang.ui_status === "implemented") {
        implementedGroup.appendChild(opt);
      } else {
        plannedGroup.appendChild(opt);
      }
    });

    selector.appendChild(implementedGroup);
    selector.appendChild(plannedGroup);

    selector.onchange = (e) => {
      setLanguage(e.target.value);
    };
  }

  async function downloadOcrPack(ocrCode, btn) {
    const feedback = document.getElementById("fg-lang-pack-feedback");
    if (btn) {
      btn.disabled = true;
      btn.textContent = t("lang.btn_downloading", "Downloading...");
    }
    try {
      const resp = await fetch("/api/languages/download-ocr", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ ocr_code: ocrCode }),
      });
      const data = await resp.json();
      if (!resp.ok) throw new Error(data.error || `HTTP ${resp.status}`);

      registry.forEach((lang) => {
        if (lang.ocr_code === ocrCode && lang.ocr_status === "downloadable") {
          lang.ocr_status = "cached";
        }
      });

      if (feedback) {
        feedback.hidden = false;
        feedback.className = "instrument-status instrument-status--signal";
        feedback.textContent = `${t("lang.download_ok", "Cached OCR pack locally for offline use:")} ${ocrCode}`;
      }
      renderLanguagePackTable();
      window.dispatchEvent(new CustomEvent("fg:ocr-packs-updated"));
    } catch (err) {
      if (feedback) {
        feedback.hidden = false;
        feedback.className = "instrument-status instrument-status--error";
        feedback.textContent = `${t("lang.download_err", "Download unavailable:")} ${err.message}`;
      }
      if (btn) {
        btn.disabled = false;
        btn.textContent = t("lang.btn_download", "Download");
      }
    }
  }

  function renderLanguagePackTable() {
    const tbody = document.getElementById("fg-lang-pack-tbody");
    if (!tbody) return;

    tbody.innerHTML = registry
      .map((lang) => {
        const uiBadge =
          lang.ui_status === "implemented"
            ? `<span class="badge badge--active">${t("lang.badge_implemented")}</span>`
            : `<span class="badge badge--muted">${t("lang.badge_planned")}</span>`;

        let ocrCell = "";
        if (lang.ocr_status === "cached") {
          ocrCell = `<span class="badge badge--active">${t("lang.badge_cached")} (${lang.ocr_code})</span>`;
        } else if (lang.ocr_status === "downloadable") {
          ocrCell = `
            <div style="display:flex;gap:6px;align-items:center;flex-wrap:wrap;">
              <span class="badge badge--info">${t("lang.badge_downloadable")} (${lang.ocr_code})</span>
              <button type="button" class="btn btn-sm btn-ghost fg-dl-ocr-btn" data-ocr-code="${lang.ocr_code}">${t("lang.btn_download")}</button>
            </div>
          `;
        } else if (lang.ocr_status === "script_fallback") {
          ocrCell = `<span class="badge badge--warn">${t("lang.badge_script_fallback")}</span>`;
        } else {
          ocrCell = `<span class="badge badge--muted">${t("lang.badge_unavailable")}</span>`;
        }

        const asrBadge =
          lang.asr_status === "local_asr_ready"
            ? `<span class="badge badge--active">${t("lang.badge_local_asr_ready")}</span>`
            : lang.asr_status === "optional_addon"
              ? `<span class="badge badge--info">${t("lang.badge_optional_addon")}</span>`
              : `<span class="badge badge--muted">${t("lang.badge_audio_only")}</span>`;

        return `
          <tr>
            <td>
              <strong>${lang.native_name}</strong>
              <span class="table-sub">${lang.name} &middot; ${lang.script} (${lang.code})</span>
            </td>
            <td>${uiBadge}</td>
            <td>${ocrCell}</td>
            <td>${asrBadge}</td>
          </tr>
        `;
      })
      .join("");

    tbody.querySelectorAll(".fg-dl-ocr-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        downloadOcrPack(btn.getAttribute("data-ocr-code"), btn);
      });
    });
  }

  async function refreshLivePackStatus() {
    try {
      const live = await fetchJson("/api/languages");
      if (live && Array.isArray(live.languages) && live.languages.length > 0) {
        registry = live.languages;
      }
    } catch (_err) {
      // Offline — keep static cached languages.json
    }
  }

  function wireLanguageModal() {
    const modal = document.getElementById("fg-lang-modal");
    const openBtns = document.querySelectorAll("[data-open-lang-modal]");
    const closeBtns = document.querySelectorAll("[data-close-lang-modal]");

    if (!modal) return;

    openBtns.forEach((btn) => {
      btn.addEventListener("click", async () => {
        await refreshLivePackStatus();
        renderLanguagePackTable();
        modal.hidden = false;
      });
    });

    closeBtns.forEach((btn) => {
      btn.addEventListener("click", () => {
        modal.hidden = true;
      });
    });

    modal.addEventListener("click", (e) => {
      if (e.target === modal) modal.hidden = true;
    });
  }

  async function setLanguage(code) {
    const seq = ++switchSeq;
    const meta = getLangMeta(code);
    currentLang = meta.code;
    localStorage.setItem(STORAGE_KEY, currentLang);

    let nextDict = enDict;
    if (meta.ui_status === "implemented" && currentLang !== "en") {
      try {
        nextDict = await fetchJson(versionedUrl(`/static/i18n/${currentLang}.json`));
      } catch (_err) {
        nextDict = enDict;
      }
    }

    // Drop stale async response if user already switched languages again
    if (seq !== switchSeq) return;
    activeDict = nextDict;

    const feedback = document.getElementById("fg-lang-pack-feedback");
    if (feedback) feedback.hidden = true;

    populateHeaderSelector();
    applyTranslations();
    renderLanguagePackTable();

    window.dispatchEvent(
      new CustomEvent("fg:language-changed", {
        detail: { code: currentLang, meta },
      })
    );
  }

  async function init() {
    if (initialized) return;
    initialized = true;

    try {
      const [regData, enData] = await Promise.all([
        fetchJson(versionedUrl("/static/i18n/languages.json")),
        fetchJson(versionedUrl("/static/i18n/en.json")),
      ]);
      registry = regData.languages || [];
      enDict = enData || {};
    } catch (err) {
      console.error("Failed to load local i18n assets:", err);
      resolveReady();
      return;
    }

    await refreshLivePackStatus();
    wireLanguageModal();
    await setLanguage(currentLang);
    resolveReady();
  }

  document.addEventListener("DOMContentLoaded", init);

  return {
    ready,
    init,
    t,
    formatAssessment,
    setLanguage,
    applyTranslations,
    getLanguage: () => currentLang,
    getRegistry: () => registry,
    getLangMeta,
  };
})();

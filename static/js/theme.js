/**
 * FIELDGENIUS Theme Engine (Light / Dark / System)
 * - Persists preference in localStorage under `fg_theme` ("light" | "dark" | "system").
 * - Syncs with OS `prefers-color-scheme: dark` when set to "system".
 * - Works 100% offline, updates `<meta name="theme-color">`, and avoids FOUC together
 *   with the synchronous boot snippet in templates/base.html.
 */

window.FG_THEME = (function () {
  const STORAGE_KEY = "fg_theme";
  const VALID_PREFS = ["light", "dark", "system"];
  const mql =
    typeof window.matchMedia === "function"
      ? window.matchMedia("(prefers-color-scheme: dark)")
      : null;

  function tr(key, fallback) {
    return window.FG_I18N ? window.FG_I18N.t(key, fallback) : fallback;
  }

  function getPreference() {
    try {
      const saved = localStorage.getItem(STORAGE_KEY);
      if (VALID_PREFS.includes(saved)) return saved;
    } catch (_err) {
      // Ignore storage restrictions
    }
    return "light";
  }

  function resolveTheme(pref) {
    if (pref === "system") {
      return mql && mql.matches ? "dark" : "light";
    }
    return pref === "dark" ? "dark" : "light";
  }

  function iconSvgFor(pref, resolved) {
    if (pref === "system") {
      return '<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="3" y="4" width="18" height="12" rx="1.5"/><path d="M8 20h8M12 16v4"/></svg>';
    }
    if (resolved === "dark") {
      return '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M20.5 14.5A8.5 8.5 0 1 1 9.5 3.5a7 7 0 0 0 11 11Z"/></svg>';
    }
    return '<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="4"/><path d="M12 2.5v2.2M12 19.3v2.2M4.9 4.9l1.6 1.6M17.5 17.5l1.6 1.6M2.5 12h2.2M19.3 12h2.2M4.9 19.1l1.6-1.6M17.5 6.5l1.6-1.6"/></svg>';
  }

  function labelFor(pref) {
    if (pref === "dark") return tr("theme.dark", "Dark");
    if (pref === "system") return tr("theme.system", "Auto");
    return tr("theme.light", "Light");
  }

  function updateToggleUI(pref, resolved) {
    const btns = document.querySelectorAll("[data-theme-toggle]");
    const label = labelFor(pref);
    const nextPref = VALID_PREFS[(VALID_PREFS.indexOf(pref) + 1) % VALID_PREFS.length];
    const nextLabel = labelFor(nextPref);
    const titlePrefix = tr("theme.toggle_title", "Theme");

    btns.forEach((btn) => {
      const iconHost = btn.querySelector(".fg-theme-icon");
      const textHost = btn.querySelector(".fg-theme-label");
      if (iconHost) iconHost.innerHTML = iconSvgFor(pref, resolved);
      if (textHost) textHost.textContent = label;
      btn.setAttribute("data-theme-state", pref);
      btn.setAttribute("aria-label", `${titlePrefix}: ${label} -> ${nextLabel}`);
      btn.title = `${titlePrefix}: ${label} (${nextLabel})`;
    });
  }

  function applyTheme(pref, persist) {
    const safePref = VALID_PREFS.includes(pref) ? pref : "light";
    const resolved = resolveTheme(safePref);

    document.documentElement.setAttribute("data-theme", resolved);
    document.documentElement.setAttribute("data-theme-pref", safePref);
    document.documentElement.style.colorScheme = resolved;

    const metaTheme = document.querySelector('meta[name="theme-color"]');
    if (metaTheme) {
      metaTheme.setAttribute("content", resolved === "dark" ? "#151714" : "#252824");
    }

    if (persist) {
      try {
        localStorage.setItem(STORAGE_KEY, safePref);
      } catch (_err) {
        // Ignore storage restrictions
      }
    }

    updateToggleUI(safePref, resolved);
    window.dispatchEvent(
      new CustomEvent("fg:theme-changed", {
        detail: { preference: safePref, resolved },
      })
    );
    return { preference: safePref, resolved };
  }

  function cycleTheme() {
    const current = getPreference();
    const next = VALID_PREFS[(VALID_PREFS.indexOf(current) + 1) % VALID_PREFS.length];
    return applyTheme(next, true);
  }

  function setTheme(pref) {
    return applyTheme(pref, true);
  }

  function init() {
    const pref = getPreference();
    applyTheme(pref, false);

    document.querySelectorAll("[data-theme-toggle]").forEach((btn) => {
      btn.addEventListener("click", cycleTheme);
    });

    if (mql) {
      const onSystemChange = () => {
        if (getPreference() === "system") {
          applyTheme("system", false);
        }
      };
      if (typeof mql.addEventListener === "function") {
        mql.addEventListener("change", onSystemChange);
      } else if (typeof mql.addListener === "function") {
        mql.addListener(onSystemChange);
      }
    }

    window.addEventListener("fg:language-changed", () => {
      const cur = getPreference();
      updateToggleUI(cur, resolveTheme(cur));
    });
  }

  document.addEventListener("DOMContentLoaded", init);

  return {
    getPreference,
    getResolvedTheme: () => resolveTheme(getPreference()),
    setTheme,
    cycleTheme,
  };
})();

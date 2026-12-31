(() => {
  const THEME_KEY = "agy-docs-theme";
  const root = document.documentElement;
  const mediaDark = window.matchMedia("(prefers-color-scheme: dark)");

  // Theme toggle
  const themeBtn = document.getElementById("theme-toggle");

  function effectiveTheme() {
    const explicit = root.dataset.theme;
    if (explicit === "dark" || explicit === "light") return explicit;
    return mediaDark.matches ? "dark" : "light";
  }

  function applyTheme(theme) {
    if (theme === "dark" || theme === "light") {
      root.dataset.theme = theme;
    } else {
      delete root.dataset.theme;
    }
    if (!themeBtn) return;
    const isDark = effectiveTheme() === "dark";
    themeBtn.setAttribute("aria-pressed", String(isDark));
    const label = isDark
      ? themeBtn.dataset.labelLight || "Light mode"
      : themeBtn.dataset.labelDark || "Dark mode";
    themeBtn.setAttribute("aria-label", label);
    themeBtn.setAttribute("title", label);
    const sun = themeBtn.querySelector("[data-icon-sun]");
    const moon = themeBtn.querySelector("[data-icon-moon]");
    if (sun && moon) {
      sun.hidden = !isDark;
      moon.hidden = isDark;
    }
  }

  try {
    const saved = localStorage.getItem(THEME_KEY);
    if (saved === "dark" || saved === "light") {
      applyTheme(saved);
    } else {
      applyTheme(null);
    }
  } catch {
    applyTheme(null);
  }

  if (themeBtn) {
    themeBtn.addEventListener("click", () => {
      const next = effectiveTheme() === "dark" ? "light" : "dark";
      applyTheme(next);
      try {
        localStorage.setItem(THEME_KEY, next);
      } catch {
        // Ignore storage errors in restricted contexts.
      }
    });
  }

  mediaDark.addEventListener("change", () => {
    try {
      if (!localStorage.getItem(THEME_KEY)) applyTheme(null);
    } catch {
      applyTheme(null);
    }
  });

  // Mobile navigation toggle
  const navToggle = document.getElementById("nav-toggle");
  const siteNav = document.getElementById("site-nav");

  function setNavOpen(open) {
    if (!navToggle || !siteNav) return;
    siteNav.classList.toggle("open", open);
    navToggle.setAttribute("aria-expanded", String(open));
    const label = open
      ? navToggle.dataset.labelClose || "Close menu"
      : navToggle.dataset.labelOpen || "Open menu";
    navToggle.setAttribute("aria-label", label);
  }

  if (navToggle && siteNav) {
    navToggle.addEventListener("click", () => {
      setNavOpen(!siteNav.classList.contains("open"));
    });

    siteNav.querySelectorAll("a").forEach((link) => {
      link.addEventListener("click", () => setNavOpen(false));
    });

    document.addEventListener("keydown", (event) => {
      if (event.key === "Escape" && siteNav.classList.contains("open")) {
        setNavOpen(false);
        navToggle.focus();
      }
    });
  }

  // Generic accessible tab wiring
  function wireTabs(tabSelector, panelSelector, attrName) {
    const tabs = Array.from(document.querySelectorAll(tabSelector));
    const panels = Array.from(document.querySelectorAll(panelSelector));
    if (!tabs.length || !panels.length) return;

    function activate(value) {
      tabs.forEach((tab) => {
        const selected = tab.getAttribute(attrName) === value;
        tab.setAttribute("aria-selected", String(selected));
        tab.setAttribute("tabindex", selected ? "0" : "-1");
      });
      panels.forEach((panel) => {
        const match = panel.getAttribute(panelSelector.replace(/[\[\]]/g, "")) === value;
        panel.hidden = !match;
      });
    }

    tabs.forEach((tab, index) => {
      tab.addEventListener("click", () => activate(tab.getAttribute(attrName)));
      tab.addEventListener("keydown", (event) => {
        let nextIndex = null;
        if (event.key === "ArrowRight") nextIndex = (index + 1) % tabs.length;
        if (event.key === "ArrowLeft") nextIndex = (index - 1 + tabs.length) % tabs.length;
        if (nextIndex !== null) {
          event.preventDefault();
          const nextTab = tabs[nextIndex];
          activate(nextTab.getAttribute(attrName));
          nextTab.focus();
        }
      });
    });
  }

  wireTabs("[data-demo-tab]", "[data-demo-panel]", "data-demo-tab");
  wireTabs("[data-install-tab]", "[data-install-panel]", "data-install-tab");

  // Interactive Restore demo inside automation scenario
  const restoreBtn = document.getElementById("demo-restore-btn");
  const restoreStatus = document.getElementById("demo-restore-status");
  const diffCard = document.getElementById("demo-diff-card");

  if (restoreBtn && restoreStatus && diffCard) {
    let restored = false;
    restoreBtn.addEventListener("click", () => {
      restored = !restored;
      diffCard.classList.toggle("is-restored", restored);
      restoreBtn.setAttribute("aria-pressed", String(restored));
      if (restored) {
        restoreBtn.textContent = restoreBtn.dataset.labelReapply || "Show edited diff again";
        restoreStatus.textContent = restoreStatus.dataset.msgRestored || "";
        restoreStatus.hidden = false;
      } else {
        restoreBtn.textContent = restoreBtn.dataset.labelRestore || "Restore before this task";
        restoreStatus.textContent = "";
        restoreStatus.hidden = true;
      }
    });
  }

  // Copy repository URL button
  const copyBtn = document.getElementById("copy-repo-btn");
  const copyStatus = document.getElementById("copy-repo-status");
  const repoUrlEl = document.getElementById("repo-url-text");

  if (copyBtn && repoUrlEl) {
    let timer = null;
    copyBtn.addEventListener("click", async () => {
      const value = repoUrlEl.textContent.trim();
      let ok = false;
      if (navigator.clipboard && window.isSecureContext) {
        try {
          await navigator.clipboard.writeText(value);
          ok = true;
        } catch {
          ok = false;
        }
      }
      if (!ok) {
        const temp = document.createElement("textarea");
        temp.value = value;
        temp.setAttribute("readonly", "");
        temp.style.position = "fixed";
        temp.style.left = "-9999px";
        document.body.appendChild(temp);
        temp.select();
        try {
          ok = document.execCommand("copy");
        } catch {
          ok = false;
        }
        document.body.removeChild(temp);
      }
      if (!copyStatus) return;
      if (ok) {
        copyStatus.textContent = copyBtn.dataset.labelCopied || "Copied";
        copyStatus.hidden = false;
        copyBtn.textContent = copyBtn.dataset.labelCopied || "Copied";
        clearTimeout(timer);
        timer = setTimeout(() => {
          copyStatus.hidden = true;
          copyStatus.textContent = "";
          copyBtn.textContent = copyBtn.dataset.labelCopy || "Copy";
        }, 2500);
      }
    });
  }
})();

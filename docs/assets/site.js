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
    applyTheme(saved === "dark" || saved === "light" ? saved : null);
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
        // Ignore restricted storage errors.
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

  // Accessible install menu tabs
  const installTabs = Array.from(document.querySelectorAll("[data-install-tab]"));
  const installPanels = Array.from(document.querySelectorAll("[data-install-panel]"));

  function activateInstallTab(value) {
    installTabs.forEach((tab) => {
      const selected = tab.getAttribute("data-install-tab") === value;
      tab.setAttribute("aria-selected", String(selected));
      tab.setAttribute("tabindex", selected ? "0" : "-1");
    });
    installPanels.forEach((panel) => {
      panel.hidden = panel.getAttribute("data-install-panel") !== value;
    });
  }

  installTabs.forEach((tab, index) => {
    tab.addEventListener("click", () => activateInstallTab(tab.getAttribute("data-install-tab")));
    tab.addEventListener("keydown", (event) => {
      let nextIndex = null;
      if (event.key === "ArrowRight") nextIndex = (index + 1) % installTabs.length;
      if (event.key === "ArrowLeft") nextIndex = (index - 1 + installTabs.length) % installTabs.length;
      if (nextIndex !== null) {
        event.preventDefault();
        const nextTab = installTabs[nextIndex];
        activateInstallTab(nextTab.getAttribute("data-install-tab"));
        nextTab.focus();
      }
    });
  });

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
      if (!copyStatus || !ok) return;
      const copied = copyBtn.dataset.labelCopied || "Copied";
      copyStatus.textContent = copied;
      copyStatus.hidden = false;
      copyBtn.textContent = copied;
      clearTimeout(timer);
      timer = setTimeout(() => {
        copyStatus.hidden = true;
        copyStatus.textContent = "";
        copyBtn.textContent = copyBtn.dataset.labelCopy || "Copy";
      }, 2500);
    });
  }

  // Screenshot zoom lightbox
  const lightbox = document.getElementById("lightbox");
  const lightboxImg = document.getElementById("lightbox-img");
  const lightboxCaption = document.getElementById("lightbox-caption");
  const lightboxClose = document.getElementById("lightbox-close");

  if (lightbox && lightboxImg && lightboxCaption && lightboxClose) {
    document.querySelectorAll("[data-lightbox-src]").forEach((btn) => {
      btn.addEventListener("click", () => {
        lightboxImg.src = btn.getAttribute("data-lightbox-src") || "";
        lightboxImg.alt = btn.getAttribute("data-lightbox-alt") || "";
        lightboxCaption.textContent = btn.getAttribute("data-lightbox-caption") || "";
        lightbox.showModal();
      });
    });

    lightboxClose.addEventListener("click", () => lightbox.close());

    lightbox.addEventListener("click", (event) => {
      if (event.target === lightbox) lightbox.close();
    });

    lightbox.addEventListener("close", () => {
      lightboxImg.removeAttribute("src");
    });
  }
})();

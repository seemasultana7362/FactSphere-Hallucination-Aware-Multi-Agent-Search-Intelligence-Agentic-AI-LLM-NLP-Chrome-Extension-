/**
 * FactSphere 2.0 — Google Search Intelligence Helper (Preserved Feature)
 *
 * Privacy-first & user-initiated by default:
 * - Renders a lightweight floating FactSphere badge on Google Search pages when enabled.
 * - Does NOT automatically send search queries unless the user clicks "Verify Query"
 *   (or explicitly opts into auto-check in Options).
 * - Uses strictly safe DOM creation (textContent) with zero untrusted innerHTML sinks.
 * - Requires NO user Groq API key; communicates through the background service worker.
 */

(function initGoogleSearchHelper() {
  const WIDGET_ID = "factsphere-google-widget";
  const DEFAULT_PREFS = {
    backendUrl: "https://factsphere-api-lblm.onrender.com",
    model: "openai/gpt-oss-120b",
    googleSearchHelperEnabled: true,
    googleSearchAutoVerify: false,
  };

  let lastQuery = "";
  let currentState = {
    query: "",
    loading: false,
    verdict: "",
    confidence: null,
    avgRisk: null,
    explanation: "",
    error: "",
    verificationId: "",
  };

  function getSearchQuery() {
    try {
      const u = new URL(window.location.href);
      return (u.searchParams.get("q") || "").trim();
    } catch {
      return "";
    }
  }

  async function loadPrefs() {
    return new Promise((resolve) => {
      chrome.storage.sync.get(DEFAULT_PREFS, resolve);
    });
  }

  function removeWidget() {
    const existing = document.getElementById(WIDGET_ID);
    if (existing) existing.remove();
  }

  function verdictStyleClass(verdict) {
    switch ((verdict || "").toUpperCase()) {
      case "SUPPORTED":
        return "reliable";
      case "CONTRADICTED":
        return "danger";
      case "MISLEADING":
      case "MIXED":
        return "uncertain";
      default:
        return "idle";
    }
  }

  function createEl(tag, className, text) {
    const el = document.createElement(tag);
    if (className) el.className = className;
    if (text !== undefined) el.textContent = String(text);
    return el;
  }

  function renderWidget(prefs) {
    removeWidget();
    if (!prefs.googleSearchHelperEnabled) return;
    if (!currentState.query) return;

    const root = createEl("div");
    root.id = WIDGET_ID;

    const stateClass = currentState.verdict
      ? verdictStyleClass(currentState.verdict)
      : "idle";

    const fab = createEl("button", `fs-fab fs-fab--${stateClass}`);
    fab.type = "button";
    fab.setAttribute("aria-label", "Open FactSphere Search Intelligence");

    const ring = createEl("span", "fs-fab__ring");
    const badgeVal = currentState.loading
      ? "…"
      : currentState.verdict
        ? `${currentState.confidence ?? "?"}%`
        : "FS";
    const pct = createEl("span", "fs-fab__pct", badgeVal);
    const hint = createEl(
      "span",
      "fs-fab__hint",
      currentState.verdict ? currentState.verdict.slice(0, 6) : "verify"
    );
    fab.append(ring, pct, hint);

    const panel = createEl("div", "fs-panel");
    panel.hidden = true;

    const head = createEl("div", "fs-panel__head");
    head.append(
      createEl("strong", "", "FactSphere Search Intelligence"),
      createEl("span", "fs-panel__sub", `Query: "${currentState.query.slice(0, 70)}"`)
    );
    panel.append(head);

    if (currentState.error) {
      panel.append(createEl("p", "fs-panel__msg fs-panel__msg--err", currentState.error));
    } else if (currentState.loading) {
      panel.append(createEl("p", "fs-panel__msg", "Running 4-agent verification across live sources…"));
    } else if (currentState.verdict) {
      const scoreP = createEl("p", "fs-panel__score");
      scoreP.append(
        createEl("span", `fs-tag fs-tag--${stateClass}`, currentState.verdict),
        document.createTextNode(` · ${currentState.confidence}% est. confidence`)
      );
      panel.append(scoreP);
      if (currentState.explanation) {
        panel.append(createEl("p", "fs-panel__msg", currentState.explanation.slice(0, 220)));
      }
    } else {
      panel.append(
        createEl(
          "p",
          "fs-panel__msg",
          "Click below to verify this search query using FactSphere's multi-agent pipeline. Nothing is sent until you click."
        )
      );
    }

    const actions = createEl("div", "fs-type-btns");
    const verifyBtn = createEl(
      "button",
      "fs-action-btn",
      currentState.loading ? "Verifying…" : "Verify Query with FactSphere"
    );
    verifyBtn.type = "button";
    verifyBtn.disabled = currentState.loading;
    verifyBtn.addEventListener("click", () => runVerification(prefs, true));
    actions.append(verifyBtn);

    if (currentState.verificationId) {
      const openBtn = createEl("button", "fs-action-btn fs-action-btn--secondary", "Open Full Evidence Report ↗");
      openBtn.type = "button";
      openBtn.addEventListener("click", () => {
        window.open(
          chrome.runtime.getURL(`results.html?id=${encodeURIComponent(currentState.verificationId)}`),
          "_blank",
          "noopener"
        );
      });
      actions.append(openBtn);
    }

    panel.append(actions);
    root.append(fab, panel);
    document.documentElement.appendChild(root);

    fab.addEventListener("click", (e) => {
      e.preventDefault();
      e.stopPropagation();
      panel.hidden = !panel.hidden;
    });
    document.addEventListener("click", (e) => {
      if (!root.contains(e.target)) panel.hidden = true;
    });
  }

  async function runVerification(prefs, openReport) {
    const q = getSearchQuery();
    if (!q) return;

    currentState = {
      ...currentState,
      query: q,
      loading: true,
      error: "",
    };
    renderWidget(prefs);

    try {
      const res = await chrome.runtime.sendMessage({
        type: "VERIFY_CLAIM",
        payload: {
          claim: q,
          model: prefs.model,
          pageUrl: window.location.href,
          pageTitle: document.title,
          openResults: Boolean(openReport),
        },
      });

      if (!res?.ok || !res.data) {
        currentState = {
          ...currentState,
          loading: false,
          error: res?.error || "Verification failed. Please retry.",
        };
      } else {
        currentState = {
          ...currentState,
          loading: false,
          verdict: res.data.verdict || "UNVERIFIED",
          confidence: res.data.confidence ?? 0,
          explanation: res.data.explanation || "",
          verificationId: res.verificationId || res.data.verification_id || "",
          error: "",
        };
      }
    } catch (err) {
      currentState = {
        ...currentState,
        loading: false,
        error: err instanceof Error ? err.message : "Extension communication error.",
      };
    }
    renderWidget(prefs);
  }

  async function syncPage() {
    const q = getSearchQuery();
    if (!q) {
      removeWidget();
      return;
    }
    if (q === lastQuery && document.getElementById(WIDGET_ID)) return;
    lastQuery = q;

    const prefs = await loadPrefs();
    currentState = {
      query: q,
      loading: false,
      verdict: "",
      confidence: null,
      avgRisk: null,
      explanation: "",
      error: "",
      verificationId: "",
    };
    renderWidget(prefs);

    // Only auto-run if the user explicitly enabled auto-verify in Options
    if (prefs.googleSearchHelperEnabled && prefs.googleSearchAutoVerify) {
      await runVerification(prefs, false);
    }
  }

  let debounceTimer = null;
  function scheduleSync() {
    clearTimeout(debounceTimer);
    debounceTimer = setTimeout(syncPage, 350);
  }

  syncPage();
  window.addEventListener("popstate", scheduleSync);
  chrome.storage.onChanged.addListener(() => {
    lastQuery = "";
    scheduleSync();
  });
})();

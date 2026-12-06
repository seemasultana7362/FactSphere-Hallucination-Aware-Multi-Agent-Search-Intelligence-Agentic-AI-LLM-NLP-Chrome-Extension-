import {
  AVAILABLE_MODELS,
  DEFAULT_SETTINGS,
  normalizeBackendUrl,
} from "./config.js";

const els = {
  form: document.getElementById("options-form"),
  backendUrl: document.getElementById("backend-url"),
  btnTest: document.getElementById("btn-test-connection"),
  connStatus: document.getElementById("connection-status"),
  modelSelect: document.getElementById("model-select"),
  maxPageClaims: document.getElementById("max-page-claims"),
  googleHelper: document.getElementById("google-helper-enabled"),
  googleAuto: document.getElementById("google-auto-verify"),
  historyEnabled: document.getElementById("history-enabled"),
  btnClearHistory: document.getElementById("btn-clear-history"),
  historyStatus: document.getElementById("history-status"),
  btnReset: document.getElementById("btn-reset"),
  saveStatus: document.getElementById("save-status"),
};

function populateModels() {
  els.modelSelect.textContent = "";
  for (const m of AVAILABLE_MODELS) {
    const opt = document.createElement("option");
    opt.value = m.id;
    opt.textContent = m.label;
    els.modelSelect.append(opt);
  }
}

async function loadSettings() {
  const settings = await chrome.storage.sync.get(DEFAULT_SETTINGS);
  els.backendUrl.value = settings.backendUrl || DEFAULT_SETTINGS.backendUrl;
  const validModelIds = AVAILABLE_MODELS.map((m) => m.id);
  els.modelSelect.value = validModelIds.includes(settings.model)
    ? settings.model
    : DEFAULT_SETTINGS.model;
  els.maxPageClaims.value = String(settings.maxPageClaims ?? DEFAULT_SETTINGS.maxPageClaims);
  els.googleHelper.checked = settings.googleSearchHelperEnabled ?? DEFAULT_SETTINGS.googleSearchHelperEnabled;
  els.googleAuto.checked = settings.googleSearchAutoVerify ?? DEFAULT_SETTINGS.googleSearchAutoVerify;
  els.historyEnabled.checked = settings.historyEnabled ?? DEFAULT_SETTINGS.historyEnabled;
}

async function saveSettings(e) {
  e.preventDefault();
  const rawUrl = els.backendUrl.value.trim();
  const normalized = normalizeBackendUrl(rawUrl);
  const maxClaims = Math.max(2, Math.min(6, Number(els.maxPageClaims.value) || 5));

  await chrome.storage.sync.set({
    backendUrl: normalized,
    model: els.modelSelect.value,
    maxPageClaims: maxClaims,
    googleSearchHelperEnabled: els.googleHelper.checked,
    googleSearchAutoVerify: els.googleAuto.checked,
    historyEnabled: els.historyEnabled.checked,
  });

  els.backendUrl.value = normalized;
  els.maxPageClaims.value = String(maxClaims);
  els.saveStatus.textContent = "Settings saved.";
  setTimeout(() => {
    els.saveStatus.textContent = "";
  }, 2500);
}

els.btnTest.addEventListener("click", async () => {
  const normalized = normalizeBackendUrl(els.backendUrl.value.trim());
  els.connStatus.textContent = `Testing ${normalized}/api/health…`;
  els.connStatus.className = "status-text";

  // Save URL briefly or test directly via fetch
  try {
    const res = await fetch(`${normalized}/api/health`, {
      headers: { "X-FactSphere-Client": "chrome-extension-v2" },
    });
    const data = await res.json().catch(() => null);
    if (res.ok && data?.status === "ok") {
      els.connStatus.textContent = data.groq_configured
        ? `Connected (v${data.version}) · Providers: ${(data.search_providers || []).join(", ")}`
        : `Connected (v${data.version}), but backend GROQ_API_KEY is not configured yet.`;
      els.connStatus.className = data.groq_configured ? "status-text status-ok" : "status-text status-err";
    } else {
      els.connStatus.textContent = `Backend returned HTTP ${res.status}.`;
      els.connStatus.className = "status-text status-err";
    }
  } catch {
    els.connStatus.textContent = `Could not reach ${normalized}. Verify the URL and ensure the backend is running.`;
    els.connStatus.className = "status-text status-err";
  }
});

els.btnClearHistory.addEventListener("click", async () => {
  const res = await chrome.runtime.sendMessage({ type: "CLEAR_VERIFICATION_HISTORY" });
  if (res?.ok) {
    els.historyStatus.textContent = "Local verification history cleared.";
    setTimeout(() => {
      els.historyStatus.textContent = "";
    }, 2500);
  }
});

els.btnReset.addEventListener("click", async () => {
  await chrome.storage.sync.set(DEFAULT_SETTINGS);
  await loadSettings();
  els.saveStatus.textContent = "Reset to defaults.";
  setTimeout(() => {
    els.saveStatus.textContent = "";
  }, 2500);
});

els.form.addEventListener("submit", saveSettings);

populateModels();
await loadSettings();

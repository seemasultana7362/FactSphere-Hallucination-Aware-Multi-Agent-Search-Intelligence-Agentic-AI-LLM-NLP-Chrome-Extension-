import { LIMITS } from "./config.js";

const els = {
  healthDot: document.getElementById("health-dot"),
  btnOptions: document.getElementById("btn-options"),
  pageTitle: document.getElementById("page-title"),
  pageDomain: document.getElementById("page-domain"),
  restrictedNote: document.getElementById("restricted-note"),
  btnVerifySelected: document.getElementById("btn-verify-selected"),
  btnVerifyPage: document.getElementById("btn-verify-page"),
  claimInput: document.getElementById("claim-input"),
  charCount: document.getElementById("char-count"),
  btnVerifyClaim: document.getElementById("btn-verify-claim"),
  loadingPanel: document.getElementById("loading-panel"),
  loadingText: document.getElementById("loading-text"),
  errorBox: document.getElementById("error-box"),
  historyList: document.getElementById("history-list"),
  btnClearHistory: document.getElementById("btn-clear-history"),
};

let activeTabInfo = null;
let stepTimer = null;

function showError(message) {
  if (!message) {
    els.errorBox.hidden = true;
    els.errorBox.textContent = "";
    return;
  }
  els.errorBox.textContent = String(message);
  els.errorBox.hidden = false;
}

function setLoading(isLoading, statusMessage = "Running 4-agent verification…") {
  els.loadingPanel.hidden = !isLoading;
  els.loadingText.textContent = statusMessage;
  els.btnVerifyClaim.disabled = isLoading;
  els.btnVerifySelected.disabled = isLoading || Boolean(activeTabInfo?.restricted);
  els.btnVerifyPage.disabled = isLoading || Boolean(activeTabInfo?.restricted);

  clearInterval(stepTimer);
  const chips = document.querySelectorAll(".agent-chip");
  chips.forEach((chip) => chip.classList.remove("active"));

  if (isLoading) {
    let idx = 0;
    if (chips[0]) chips[0].classList.add("active");
    stepTimer = setInterval(() => {
      idx = Math.min(idx + 1, chips.length - 1);
      chips.forEach((c, i) => c.classList.toggle("active", i <= idx));
    }, 1800);
  }
}

async function checkBackendHealth() {
  try {
    const res = await chrome.runtime.sendMessage({ type: "CHECK_BACKEND_HEALTH" });
    if (res?.ok && res.data?.status === "ok") {
      els.healthDot.textContent = res.data.groq_configured ? "API Ready" : "API Missing Key";
      els.healthDot.className = res.data.groq_configured
        ? "status-pill status-online"
        : "status-pill status-offline";
    } else {
      els.healthDot.textContent = "API Offline";
      els.healthDot.className = "status-pill status-offline";
    }
  } catch {
    els.healthDot.textContent = "API Offline";
    els.healthDot.className = "status-pill status-offline";
  }
}

async function loadActiveTab() {
  try {
    const info = await chrome.runtime.sendMessage({ type: "GET_ACTIVE_TAB_INFO" });
    activeTabInfo = info;
    if (!info?.ok) {
      els.pageTitle.textContent = "No active tab";
      els.pageDomain.textContent = "";
      els.restrictedNote.hidden = false;
      els.btnVerifySelected.disabled = true;
      els.btnVerifyPage.disabled = true;
      return;
    }
    els.pageTitle.textContent = info.title || "Untitled Tab";
    els.pageDomain.textContent = info.domain || info.url || "";
    if (info.restricted) {
      els.restrictedNote.hidden = false;
      els.btnVerifySelected.disabled = true;
      els.btnVerifyPage.disabled = true;
    } else {
      els.restrictedNote.hidden = true;
      els.btnVerifySelected.disabled = false;
      els.btnVerifyPage.disabled = false;
    }
  } catch {
    els.pageTitle.textContent = "Tab info unavailable";
  }
}

function formatShortTime(iso) {
  if (!iso) return "";
  try {
    return new Date(iso).toLocaleDateString(undefined, { month: "short", day: "numeric" });
  } catch {
    return "";
  }
}

function renderHistory(items) {
  els.historyList.textContent = "";
  if (!items || items.length === 0) {
    const p = document.createElement("p");
    p.className = "empty-history";
    p.textContent = "No verifications yet. Highlight text on any page or enter a claim above.";
    els.historyList.append(p);
    return;
  }

  for (const item of items.slice(0, 8)) {
    const row = document.createElement("div");
    row.className = "history-item";

    const openBtn = document.createElement("button");
    openBtn.type = "button";
    openBtn.className = "history-open";
    openBtn.addEventListener("click", () => {
      chrome.tabs.create({
        url: chrome.runtime.getURL(`results.html?id=${encodeURIComponent(item.verification_id)}`),
      });
    });

    const claimSpan = document.createElement("span");
    claimSpan.className = "history-claim";
    claimSpan.textContent = item.claim || item.page_title || "Verification report";

    const meta = document.createElement("span");
    meta.className = "history-meta";

    const badge = document.createElement("span");
    const verdict = item.verdict || "UNVERIFIED";
    badge.className = `verdict-badge verdict-${verdict}`;
    badge.textContent = verdict;

    const infoText = document.createElement("span");
    infoText.textContent = `${item.confidence ?? 0}% · ${formatShortTime(item.timestamp)}`;

    meta.append(badge, infoText);
    openBtn.append(claimSpan, meta);

    const delBtn = document.createElement("button");
    delBtn.type = "button";
    delBtn.className = "history-del";
    delBtn.setAttribute("aria-label", `Delete verification: ${(item.claim || "").slice(0, 40)}`);
    delBtn.textContent = "×";
    delBtn.addEventListener("click", async () => {
      const res = await chrome.runtime.sendMessage({
        type: "DELETE_VERIFICATION_ITEM",
        verificationId: item.verification_id,
      });
      if (res?.ok) renderHistory(res.history);
    });

    row.append(openBtn, delBtn);
    els.historyList.append(row);
  }
}

async function loadHistory() {
  const res = await chrome.runtime.sendMessage({ type: "GET_VERIFICATION_HISTORY" });
  if (res?.ok) {
    renderHistory(res.history);
  }
}

async function handleVerifySelected() {
  showError("");
  setLoading(true, "Extracting selection and checking live sources…");
  try {
    const res = await chrome.runtime.sendMessage({
      type: "VERIFY_SELECTED_TEXT",
      payload: {
        tabId: activeTabInfo?.tabId,
        pageUrl: activeTabInfo?.url,
        pageTitle: activeTabInfo?.title,
        openResults: true,
      },
    });
    if (!res?.ok) {
      showError(res?.error || "Could not verify selected text.");
    } else {
      await loadHistory();
    }
  } catch (err) {
    showError(err instanceof Error ? err.message : "Failed to verify selection.");
  } finally {
    setLoading(false);
  }
}

async function handleVerifyPage() {
  showError("");
  setLoading(true, "Extracting webpage claims and verifying across sources…");
  try {
    const res = await chrome.runtime.sendMessage({
      type: "VERIFY_PAGE",
      payload: {
        tabId: activeTabInfo?.tabId,
        pageUrl: activeTabInfo?.url,
        pageTitle: activeTabInfo?.title,
        openResults: true,
      },
    });
    if (!res?.ok) {
      showError(res?.error || "Could not verify this webpage.");
    } else {
      await loadHistory();
    }
  } catch (err) {
    showError(err instanceof Error ? err.message : "Failed to verify webpage.");
  } finally {
    setLoading(false);
  }
}

async function handleVerifyClaim() {
  showError("");
  const claim = els.claimInput.value.trim();
  if (claim.length < LIMITS.MIN_CLAIM_CHARS) {
    showError("Please enter a factual claim (at least 5 characters).");
    els.claimInput.focus();
    return;
  }
  setLoading(true, "Running 4-agent verification on your claim…");
  try {
    const res = await chrome.runtime.sendMessage({
      type: "VERIFY_CLAIM",
      payload: {
        claim,
        pageUrl: activeTabInfo?.restricted ? "" : activeTabInfo?.url || "",
        pageTitle: activeTabInfo?.restricted ? "" : activeTabInfo?.title || "",
        openResults: true,
      },
    });
    if (!res?.ok) {
      showError(res?.error || "Claim verification failed.");
    } else {
      els.claimInput.value = "";
      els.charCount.textContent = `0 / ${LIMITS.MAX_CLAIM_CHARS}`;
      await loadHistory();
    }
  } catch (err) {
    showError(err instanceof Error ? err.message : "Failed to verify claim.");
  } finally {
    setLoading(false);
  }
}

// Event Listeners
els.btnOptions.addEventListener("click", () => {
  chrome.runtime.openOptionsPage();
});

els.btnVerifySelected.addEventListener("click", handleVerifySelected);
els.btnVerifyPage.addEventListener("click", handleVerifyPage);
els.btnVerifyClaim.addEventListener("click", handleVerifyClaim);

els.claimInput.addEventListener("input", () => {
  els.charCount.textContent = `${els.claimInput.value.length} / ${LIMITS.MAX_CLAIM_CHARS}`;
});

els.claimInput.addEventListener("keydown", (e) => {
  if ((e.metaKey || e.ctrlKey) && e.key === "Enter") {
    handleVerifyClaim();
  }
});

els.btnClearHistory.addEventListener("click", async () => {
  const res = await chrome.runtime.sendMessage({ type: "CLEAR_VERIFICATION_HISTORY" });
  if (res?.ok) renderHistory([]);
});

// Initialize Popup
await Promise.all([loadActiveTab(), loadHistory(), checkBackendHealth()]);

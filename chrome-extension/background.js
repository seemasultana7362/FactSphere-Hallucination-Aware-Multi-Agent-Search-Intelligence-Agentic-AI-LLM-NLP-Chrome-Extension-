/**
 * FactSphere 2.0 — Manifest V3 Background Service Worker
 *
 * Responsibilities:
 * - Registers "Verify with FactSphere" context menu for selected text
 * - Handles popup, context menu, and Google Search helper messages
 * - Programmatically injects page-reader.js on activeTab when requested
 * - Communicates with the deployed FactSphere backend with timeouts & error handling
 * - Stores optional local verification history in chrome.storage.local
 * - Uses chrome.storage.session for in-flight deduplication across SW suspensions
 */

import {
  CONTEXT_MENU_ID,
  DEFAULT_SETTINGS,
  LIMITS,
  extractDomainFromUrl,
  isRestrictedUrl,
  normalizeBackendUrl,
} from "./config.js";

const STORAGE_KEYS = {
  HISTORY: "factsphere_history",
  LAST_RESULT: "factsphere_last_result",
  IN_FLIGHT: "factsphere_in_flight",
  TEMP_RESULTS: "factsphere_temp_results",
};

// ── Settings & Storage Helpers ──────────────────────────────────────────────

async function getSettings() {
  const stored = await chrome.storage.sync.get(DEFAULT_SETTINGS);
  return {
    ...DEFAULT_SETTINGS,
    ...stored,
    backendUrl: normalizeBackendUrl(stored.backendUrl),
  };
}

async function getLocalHistory() {
  const { [STORAGE_KEYS.HISTORY]: history = [] } = await chrome.storage.local.get(
    STORAGE_KEYS.HISTORY
  );
  return Array.isArray(history) ? history : [];
}

async function saveVerificationResult(report, historyEnabled) {
  const id = report?.verification_id || `fs_${Date.now()}`;

  // Store transiently in session storage so results.html can always open it,
  // even when persistent history is disabled.
  const sessionStore = chrome.storage.session || chrome.storage.local;
  const existingTemp = (await sessionStore.get(STORAGE_KEYS.TEMP_RESULTS))[STORAGE_KEYS.TEMP_RESULTS] || {};
  existingTemp[id] = report;
  // Cap transient cache to last 15 reports
  const keys = Object.keys(existingTemp);
  if (keys.length > 15) {
    delete existingTemp[keys[0]];
  }
  await sessionStore.set({
    [STORAGE_KEYS.TEMP_RESULTS]: existingTemp,
    [STORAGE_KEYS.LAST_RESULT]: report,
  });

  if (!historyEnabled) {
    return id;
  }

  // Persist only compact report metadata + structured verdict (never raw page HTML)
  const history = await getLocalHistory();
  const filtered = history.filter((item) => item.verification_id !== id);
  filtered.unshift(report);
  const capped = filtered.slice(0, LIMITS.MAX_HISTORY_ITEMS);
  await chrome.storage.local.set({ [STORAGE_KEYS.HISTORY]: capped });
  return id;
}

async function acquireInFlightLock(signature) {
  const sessionStore = chrome.storage.session || chrome.storage.local;
  const data = await sessionStore.get(STORAGE_KEYS.IN_FLIGHT);
  const map = data[STORAGE_KEYS.IN_FLIGHT] || {};
  const now = Date.now();
  // Expire stale locks older than 2 minutes (e.g., if SW was killed mid-request)
  for (const [k, ts] of Object.entries(map)) {
    if (now - ts > 120000) delete map[k];
  }
  if (map[signature]) {
    return false;
  }
  map[signature] = now;
  await sessionStore.set({ [STORAGE_KEYS.IN_FLIGHT]: map });
  return true;
}

async function releaseInFlightLock(signature) {
  const sessionStore = chrome.storage.session || chrome.storage.local;
  const data = await sessionStore.get(STORAGE_KEYS.IN_FLIGHT);
  const map = data[STORAGE_KEYS.IN_FLIGHT] || {};
  delete map[signature];
  await sessionStore.set({ [STORAGE_KEYS.IN_FLIGHT]: map });
}

// ── Badge Visual Feedback ───────────────────────────────────────────────────

async function setBadge(text, color) {
  try {
    if (!chrome.action) return;
    await chrome.action.setBadgeText({ text: String(text || "") });
    if (color) {
      await chrome.action.setBadgeBackgroundColor({ color });
    }
  } catch {
    // Non-fatal in test/headless contexts
  }
}

function badgeForVerdict(verdict) {
  switch ((verdict || "").toUpperCase()) {
    case "SUPPORTED":
      return { text: "OK", color: "#16a34a" };
    case "CONTRADICTED":
      return { text: "NO", color: "#dc2626" };
    case "MISLEADING":
      return { text: "!", color: "#d97706" };
    case "MIXED":
      return { text: "MIX", color: "#7c3aed" };
    default:
      return { text: "?", color: "#475569" };
  }
}

// ── Backend Fetch with Timeout & Structured Errors ──────────────────────────

async function callBackend(endpoint, options = {}, timeoutMs = LIMITS.CLAIM_TIMEOUT_MS) {
  const settings = await getSettings();
  const baseUrl = settings.backendUrl;
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);

  try {
    const response = await fetch(`${baseUrl}${endpoint}`, {
      method: options.method || "POST",
      headers: {
        "Content-Type": "application/json",
        "X-FactSphere-Client": "chrome-extension-v2",
        ...(options.headers || {}),
      },
      body: options.body !== undefined ? JSON.stringify(options.body) : undefined,
      signal: controller.signal,
    });

    const data = await response.json().catch(() => null);
    if (!response.ok) {
      let friendly = data?.error || `Backend responded with HTTP ${response.status}.`;
      if (response.status === 429) {
        friendly = data?.error || "Rate limit reached. Please wait a moment and try again.";
      } else if (response.status === 503) {
        friendly =
          data?.error ||
          "The FactSphere server is waking up or missing API configuration. Please retry in a few seconds.";
      } else if (response.status === 413) {
        friendly = data?.error || "Submitted text is too large. Please select a shorter passage.";
      }
      return { ok: false, status: response.status, error: friendly, data };
    }
    return { ok: true, status: response.status, data };
  } catch (err) {
    if (err && err.name === "AbortError") {
      return {
        ok: false,
        status: 0,
        error:
          "Request timed out. If the server is hosted on Render's free tier, it may be waking from a cold start—please retry.",
        data: null,
      };
    }
    return {
      ok: false,
      status: 0,
      error: `Could not reach FactSphere backend (${baseUrl}). Check your connection or backend URL in Settings.`,
      data: null,
    };
  } finally {
    clearTimeout(timer);
  }
}

// ── Page Extraction via Programmatic Injection ──────────────────────────────

async function getActiveTab() {
  const tabs = await chrome.tabs.query({ active: true, currentWindow: true });
  return tabs && tabs.length > 0 ? tabs[0] : null;
}

async function extractFromTab(tabId, tabUrl) {
  if (!tabId) {
    return { ok: false, error: "No active browser tab found." };
  }
  if (isRestrictedUrl(tabUrl)) {
    return {
      ok: false,
      error:
        "FactSphere cannot read Chrome internal pages, Chrome Web Store pages, or restricted browser tabs. Navigate to an ordinary webpage or use Manual Claim Verification.",
    };
  }
  try {
    const results = await chrome.scripting.executeScript({
      target: { tabId },
      files: ["page-reader.js"],
    });
    const extracted = results && results[0] ? results[0].result : null;
    if (!extracted) {
      return { ok: false, error: "Could not extract readable content from this tab." };
    }
    return extracted;
  } catch (err) {
    return {
      ok: false,
      error: `Unable to access this page: ${err instanceof Error ? err.message : String(err)}`,
    };
  }
}

async function openResultsPage(verificationId) {
  const url = chrome.runtime.getURL(`results.html?id=${encodeURIComponent(verificationId)}`);
  await chrome.tabs.create({ url });
}

// ── Core Verification Handlers ──────────────────────────────────────────────

async function handleVerifyClaim(payload) {
  const claim = String(payload?.claim || "").trim();
  if (claim.length < LIMITS.MIN_CLAIM_CHARS) {
    return { ok: false, error: "Please enter a factual claim of at least 5 characters." };
  }
  if (claim.length > LIMITS.MAX_CLAIM_CHARS) {
    return { ok: false, error: `Claim is too long (maximum ${LIMITS.MAX_CLAIM_CHARS} characters).` };
  }

  const lockKey = `claim:${claim.slice(0, 120)}`;
  if (!(await acquireInFlightLock(lockKey))) {
    return { ok: false, error: "This claim is already being verified. Please wait." };
  }

  try {
    const settings = await getSettings();
    await setBadge("...", "#6366f1");
    const res = await callBackend(
      "/api/verify/claim",
      {
        method: "POST",
        body: {
          claim,
          model: payload?.model || settings.model,
          page_url: payload?.pageUrl || "",
          page_title: payload?.pageTitle || "",
          save_history: settings.historyEnabled,
        },
      },
      LIMITS.CLAIM_TIMEOUT_MS
    );

    if (!res.ok || !res.data?.success) {
      await setBadge("ERR", "#dc2626");
      return { ok: false, error: res.error || "Verification failed." };
    }

    const id = await saveVerificationResult(res.data, settings.historyEnabled);
    const badge = badgeForVerdict(res.data.verdict);
    await setBadge(badge.text, badge.color);

    if (payload?.openResults !== false) {
      await openResultsPage(id);
    }
    return { ok: true, data: res.data, verificationId: id };
  } finally {
    await releaseInFlightLock(lockKey);
  }
}

async function handleVerifySelectedText(payload) {
  let selectedText = String(payload?.selectedText || "").trim();
  let pageUrl = String(payload?.pageUrl || "");
  let pageTitle = String(payload?.pageTitle || "");
  let context = String(payload?.context || "");

  // If triggered from popup without pre-captured selection, extract from active tab
  if (!selectedText) {
    const tab = payload?.tabId ? { id: payload.tabId, url: payload.pageUrl, title: payload.pageTitle } : await getActiveTab();
    if (!tab) {
      return { ok: false, error: "No active tab available." };
    }
    const extracted = await extractFromTab(tab.id, tab.url);
    if (!extracted.ok && !extracted.selectedText) {
      return { ok: false, error: extracted.error || "Could not read selected text from this page." };
    }
    selectedText = (extracted.selectedText || "").trim();
    pageUrl = extracted.url || tab.url || "";
    pageTitle = extracted.title || tab.title || "";
    context = extracted.metaDescription || "";
  }

  if (selectedText.length < LIMITS.MIN_CLAIM_CHARS) {
    return {
      ok: false,
      error: "No text is selected on this page. Highlight at least 5 characters and try again.",
    };
  }
  if (selectedText.length > LIMITS.MAX_SELECTED_CHARS) {
    selectedText = selectedText.slice(0, LIMITS.MAX_SELECTED_CHARS);
  }

  const lockKey = `selected:${selectedText.slice(0, 120)}`;
  if (!(await acquireInFlightLock(lockKey))) {
    return { ok: false, error: "Already verifying this selection. Please wait." };
  }

  try {
    const settings = await getSettings();
    await setBadge("...", "#6366f1");
    const res = await callBackend(
      "/api/verify/selected",
      {
        method: "POST",
        body: {
          selected_text: selectedText,
          page_url: pageUrl,
          page_title: pageTitle,
          context,
          model: payload?.model || settings.model,
          save_history: settings.historyEnabled,
        },
      },
      LIMITS.CLAIM_TIMEOUT_MS
    );

    if (!res.ok || !res.data?.success) {
      await setBadge("ERR", "#dc2626");
      return { ok: false, error: res.error || "Selected text verification failed." };
    }

    const id = await saveVerificationResult(res.data, settings.historyEnabled);
    const badge = badgeForVerdict(res.data.verdict);
    await setBadge(badge.text, badge.color);

    if (payload?.openResults !== false) {
      await openResultsPage(id);
    }
    return { ok: true, data: res.data, verificationId: id };
  } finally {
    await releaseInFlightLock(lockKey);
  }
}

async function handleVerifyPage(payload) {
  const tab = payload?.tabId
    ? { id: payload.tabId, url: payload.pageUrl, title: payload.pageTitle }
    : await getActiveTab();
  if (!tab) {
    return { ok: false, error: "No active browser tab found." };
  }

  const extracted = await extractFromTab(tab.id, tab.url);
  if (!extracted.ok) {
    return { ok: false, error: extracted.error || "Could not extract readable content from this page." };
  }

  const pageUrl = extracted.url || tab.url || "";
  const lockKey = `page:${pageUrl.slice(0, 180)}`;
  if (!(await acquireInFlightLock(lockKey))) {
    return { ok: false, error: "This page is already being verified. Please wait." };
  }

  try {
    const settings = await getSettings();
    await setBadge("...", "#6366f1");
    const res = await callBackend(
      "/api/verify/page",
      {
        method: "POST",
        body: {
          title: extracted.title,
          url: pageUrl,
          content: extracted.articleText,
          meta_description: extracted.metaDescription || "",
          publication_date: extracted.publicationDate || "",
          max_claims: payload?.maxClaims || settings.maxPageClaims,
          model: payload?.model || settings.model,
          save_history: settings.historyEnabled,
        },
      },
      LIMITS.PAGE_TIMEOUT_MS
    );

    if (!res.ok || !res.data?.success) {
      await setBadge("ERR", "#dc2626");
      return { ok: false, error: res.error || "Full-page verification failed." };
    }

    const enriched = {
      ...res.data,
      content_type: extracted.contentType || "webpage",
      youtube: extracted.youtube || null,
    };

    const id = await saveVerificationResult(enriched, settings.historyEnabled);
    const badge = badgeForVerdict(enriched.verdict);
    await setBadge(badge.text, badge.color);

    if (payload?.openResults !== false) {
      await openResultsPage(id);
    }
    return { ok: true, data: enriched, verificationId: id };
  } finally {
    await releaseInFlightLock(lockKey);
  }
}

async function handleVerifyGoogleSearch(payload) {
  const query = String(payload?.query || "").trim();
  if (!query) {
    return { ok: false, error: "No search query provided." };
  }
  const settings = await getSettings();
  const res = await callBackend(
    "/search",
    {
      method: "POST",
      body: {
        query,
        model: payload?.model || settings.model,
      },
    },
    LIMITS.CLAIM_TIMEOUT_MS
  );
  return res;
}

// ── Context Menu Registration ───────────────────────────────────────────────

export async function registerContextMenus() {
  if (!chrome.contextMenus) return;
  await new Promise((resolve) => {
    chrome.contextMenus.removeAll(() => {
      chrome.contextMenus.create(
        {
          id: CONTEXT_MENU_ID,
          title: "Verify with FactSphere",
          contexts: ["selection"],
        },
        () => resolve()
      );
    });
  });
}

if (chrome?.runtime?.onInstalled) {
  chrome.runtime.onInstalled.addListener(() => {
    registerContextMenus();
  });
}

if (chrome?.runtime?.onStartup) {
  chrome.runtime.onStartup.addListener(() => {
    registerContextMenus();
  });
}

if (chrome?.contextMenus?.onClicked) {
  chrome.contextMenus.onClicked.addListener(async (info, tab) => {
    if (info.menuItemId !== CONTEXT_MENU_ID) return;
    const selectedText = String(info.selectionText || "").trim();
    if (selectedText.length < LIMITS.MIN_CLAIM_CHARS) {
      await setBadge("!", "#d97706");
      return;
    }

    const result = await handleVerifySelectedText({
      selectedText,
      pageUrl: tab?.url || info.pageUrl || "",
      pageTitle: tab?.title || "",
      openResults: true,
    });

    if (!result.ok) {
      // Open results page with the structured error so user gets clear feedback
      const errId = `fs_err_${Date.now()}`;
      const sessionStore = chrome.storage.session || chrome.storage.local;
      const existingTemp = (await sessionStore.get(STORAGE_KEYS.TEMP_RESULTS))[STORAGE_KEYS.TEMP_RESULTS] || {};
      existingTemp[errId] = {
        success: false,
        verification_id: errId,
        mode: "selected",
        claim: selectedText,
        verdict: "UNVERIFIED",
        confidence: 0,
        error: result.error,
        page_url: tab?.url || info.pageUrl || "",
        page_title: tab?.title || "",
        timestamp: new Date().toISOString(),
      };
      await sessionStore.set({ [STORAGE_KEYS.TEMP_RESULTS]: existingTemp });
      await openResultsPage(errId);
    }
  });
}

// ── Message Dispatcher ──────────────────────────────────────────────────────

export async function dispatchMessage(message) {
  const type = message?.type;
  switch (type) {
    case "VERIFY_SELECTED_TEXT":
      return handleVerifySelectedText(message.payload || message);

    case "VERIFY_PAGE":
      return handleVerifyPage(message.payload || message);

    case "VERIFY_CLAIM":
      return handleVerifyClaim(message.payload || message);

    case "VERIFY_GOOGLE_SEARCH":
    case "FACTSPHERE_SEARCH":
      return handleVerifyGoogleSearch(message.payload || message);

    case "GET_VERIFICATION_HISTORY": {
      const history = await getLocalHistory();
      return { ok: true, history };
    }

    case "DELETE_VERIFICATION_ITEM": {
      const id = String(message?.verificationId || message?.payload?.verificationId || "").trim();
      const history = await getLocalHistory();
      const updated = history.filter((item) => item.verification_id !== id);
      await chrome.storage.local.set({ [STORAGE_KEYS.HISTORY]: updated });
      return { ok: true, history: updated };
    }

    case "CLEAR_VERIFICATION_HISTORY": {
      await chrome.storage.local.set({ [STORAGE_KEYS.HISTORY]: [] });
      const sessionStore = chrome.storage.session || chrome.storage.local;
      await sessionStore.remove([STORAGE_KEYS.TEMP_RESULTS, STORAGE_KEYS.LAST_RESULT]);
      return { ok: true, history: [] };
    }

    case "CHECK_BACKEND_HEALTH": {
      const res = await callBackend("/api/health", { method: "GET" }, LIMITS.HEALTH_TIMEOUT_MS);
      return res;
    }

    case "GET_ACTIVE_TAB_INFO": {
      const tab = await getActiveTab();
      if (!tab) {
        return { ok: false, restricted: true, title: "", url: "", domain: "" };
      }
      const restricted = isRestrictedUrl(tab.url);
      return {
        ok: true,
        tabId: tab.id,
        restricted,
        title: tab.title || "",
        url: tab.url || "",
        domain: extractDomainFromUrl(tab.url || ""),
      };
    }

    default:
      return { ok: false, error: `Unknown message type: ${String(type)}` };
  }
}

if (chrome?.runtime?.onMessage) {
  chrome.runtime.onMessage.addListener((message, _sender, sendResponse) => {
    (async () => {
      try {
        const result = await dispatchMessage(message);
        sendResponse(result);
      } catch (err) {
        sendResponse({
          ok: false,
          error: err instanceof Error ? err.message : String(err),
        });
      }
    })();
    return true;
  });
}

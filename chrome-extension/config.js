/**
 * Shared configuration constants for FactSphere 2.0 Chrome Extension.
 * Never store private API keys in this file or in extension storage.
 */

export const DEFAULT_BACKEND_URL = "https://factsphere-api.onrender.com";

export const DEFAULT_SETTINGS = {
  backendUrl: DEFAULT_BACKEND_URL,
  model: "llama-3.3-70b-versatile",
  historyEnabled: true,
  googleSearchHelperEnabled: true,
  googleSearchAutoVerify: false,
  maxPageClaims: 5,
};

export const AVAILABLE_MODELS = [
  { id: "llama-3.3-70b-versatile", label: "Llama 3.3 70B Versatile (Recommended)" },
  { id: "llama-3.1-8b-instant", label: "Llama 3.1 8B Instant (Fastest)" },
  { id: "meta-llama/llama-4-scout-17b-16e-instruct", label: "Llama 4 Scout 17B" },
  { id: "qwen/qwen3-32b", label: "Qwen3 32B" },
];

export const LIMITS = {
  MIN_CLAIM_CHARS: 5,
  MAX_CLAIM_CHARS: 2000,
  MAX_SELECTED_CHARS: 4000,
  MAX_PAGE_CHARS: 15000,
  MAX_HISTORY_ITEMS: 50,
  CLAIM_TIMEOUT_MS: 55000,
  PAGE_TIMEOUT_MS: 110000,
  HEALTH_TIMEOUT_MS: 12000,
};

export const CONTEXT_MENU_ID = "factsphere-verify-selection";

const RESTRICTED_PREFIXES = [
  "chrome://",
  "chrome-extension://",
  "chrome-search://",
  "devtools://",
  "edge://",
  "brave://",
  "opera://",
  "about:",
  "view-source:",
  "data:",
  "javascript:",
];

const RESTRICTED_HOSTS = [
  "chrome.google.com/webstore",
  "chromewebstore.google.com",
  "microsoftedge.microsoft.com/addons",
];

/**
 * Determine whether Chrome permits script injection on a given URL.
 */
export function isRestrictedUrl(rawUrl) {
  if (!rawUrl || typeof rawUrl !== "string") return true;
  const lower = rawUrl.trim().toLowerCase();
  if (!lower) return true;
  if (RESTRICTED_PREFIXES.some((prefix) => lower.startsWith(prefix))) {
    return true;
  }
  if (!lower.startsWith("http://") && !lower.startsWith("https://")) {
    return true;
  }
  return RESTRICTED_HOSTS.some((blocked) => lower.includes(blocked));
}

/**
 * Normalize and validate a backend URL configured in settings.
 * Allows https:// URLs in production and http://localhost or http://127.0.0.1 for local dev.
 */
export function normalizeBackendUrl(rawUrl) {
  const candidate = (rawUrl || "").trim() || DEFAULT_BACKEND_URL;
  try {
    const parsed = new URL(candidate);
    const isHttps = parsed.protocol === "https:";
    const isLocalHttp =
      parsed.protocol === "http:" &&
      (parsed.hostname === "localhost" || parsed.hostname === "127.0.0.1");
    if (!isHttps && !isLocalHttp) {
      return DEFAULT_BACKEND_URL;
    }
    return parsed.origin + parsed.pathname.replace(/\/+$/, "");
  } catch {
    return DEFAULT_BACKEND_URL;
  }
}

export function extractDomainFromUrl(rawUrl) {
  if (!rawUrl) return "";
  try {
    return new URL(rawUrl).hostname.replace(/^www\./i, "");
  } catch {
    return "";
  }
}

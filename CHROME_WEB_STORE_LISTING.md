# Chrome Web Store Listing — FactSphere — AI Fact Verification

> Last Updated: 2026-12-06

## Store Listing

**Extension Name** [REQUIRED]
FactSphere — AI Fact Verification

**Short Description** [REQUIRED]
Verify selected text, webpages, and claims on any accessible site using live external sources and transparent AI verdicts.

*(121 characters — within the 132-character limit.)*

**Detailed Description** [REQUIRED]
FactSphere helps you verify factual claims on almost any webpage using live external search evidence and clear, source-cited reports.

Key Features
Verify Selected Text: Highlight any statement on a news article, blog, encyclopedia, social post, or webpage, right-click, and choose "Verify with FactSphere" to see supporting and contradicting evidence.
Verify Entire Page: Click the FactSphere toolbar icon and select "Verify Entire Page" to extract key factual claims from readable articles, search results, or accessible YouTube video metadata and transcripts, then review a structured report for each claim.
Manual Claim Check: Type or paste any statement directly into the extension popup to check it against live external sources without leaving your current tab.
Transparent Evidence Reports: Every report shows a clear verdict (Supported, Contradicted, Misleading, Mixed, or Unverified), a model confidence estimate, plain-English reasoning, supporting and contradicting excerpts, and clickable source links so you can inspect primary evidence yourself.
Optional Google Search Helper: Trigger fact verification directly from Google Search pages whenever you choose.
Local Verification History: Reopen recent reports anytime, delete individual items, clear all history, or disable history storage completely in Settings.

How to Use
1. Pin FactSphere to your Chrome toolbar.
2. Highlight text on any webpage, right-click, and click "Verify with FactSphere" — or open the popup to verify the current page or type a claim manually.
3. Review the opened verification report, including cited source links, supporting and contradicting evidence, and missing-context notes.

Privacy First
FactSphere only reads webpage content when you explicitly click Verify or use the right-click menu. It never collects cookies, passwords, form values, private messages, or background browsing history, and it never requires you to enter a personal AI API key.

Support & Feedback
Report issues or share feedback at: https://github.com/seemasultana7362/FactSphere-Hallucination-Aware-Multi-Agent-Search-Intelligence-Agentic-AI-LLM-NLP-Chrome-Extension-/issues

**Category** [REQUIRED]
Search Tools *(or Productivity)*

**Single Purpose** [REQUIRED]
Verify user-selected text, readable webpage claims, and manually entered statements against live external web sources and display explainable evidence reports.

**Primary Language** [REQUIRED]
English

---

## Graphics & Assets

| Asset | Dimensions | Status | Filename |
|-------|-----------|--------|----------|
| Store Icon [REQUIRED] | 128×128 PNG | ✅ Ready | `chrome-extension/icons/icon-128.png` |
| Toolbar Icon (16px) | 16×16 PNG | ✅ Ready | `chrome-extension/icons/icon-16.png` |
| Extension Icon (48px) | 48×48 PNG | ✅ Ready | `chrome-extension/icons/icon-48.png` |
| Screenshot 1 [REQUIRED] | 1280×800 PNG | ⬜ Capture before upload | Popup open on a news article showing Verify Selected Text, Verify Entire Page, and Manual Claim input |
| Screenshot 2 [RECOMMENDED] | 1280×800 PNG | ⬜ Capture before upload | Right-click context menu ("Verify with FactSphere") on highlighted Wikipedia text |
| Screenshot 3 [RECOMMENDED] | 1280×800 PNG | ⬜ Capture before upload | Full `results.html` Verification Report showing Verdict, Model Confidence Estimate, Supporting/Contradicting Evidence, and Source URLs |
| Screenshot 4 [RECOMMENDED] | 1280×800 PNG | ⬜ Capture before upload | Full-page multi-claim breakdown report |
| Small Promo Tile [RECOMMENDED] | 440×280 PNG | ⬜ Create before upload | Dark navy FactSphere brand tile |

---

## Permissions Justification

| Permission | Type | Justification |
|------------|------|---------------|
| `activeTab` | `permissions` | Grants temporary access to the currently active tab ONLY when the user clicks the FactSphere toolbar icon or clicks the "Verify with FactSphere" context menu item. Used to read the page title, URL, selected text, or readable article text without requesting permanent access to all websites. |
| `scripting` | `permissions` | Programmatically injects `page-reader.js` into the user's active tab on demand when the user clicks "Verify Selected Text" or "Verify Entire Page" to extract readable article text, headings, or accessible YouTube metadata/transcripts while excluding ads, forms, and hidden elements. |
| `storage` | `permissions` | Persists user preferences (selected model, backend URL, history toggle, Google Search helper toggle) in `chrome.storage.sync`, optional user-controlled verification history in `chrome.storage.local`, and transient report handoff state in `chrome.storage.session`. |
| `contextMenus` | `permissions` | Registers the right-click context menu item "Verify with FactSphere" on selected text so users can verify highlighted statements on any accessible webpage in one click. |
| `https://factsphere-api-lblm.onrender.com/*` | `host_permissions` | Allows the extension to send user-initiated verification requests over HTTPS to the deployed FactSphere backend API and receive structured evidence-backed verification reports. |
| Google Search content script matches (`https://www.google.*/search*`) | `content_scripts` | Renders the optional, user-initiated FactSphere floating verification helper on Google Search results pages (can be disabled in Settings; does not automatically transmit queries by default). |

---

## Privacy & Data Use

### Data Collection

**Does the extension collect user data?** Yes (only user-initiated webpage text/claims submitted for verification, plus user settings).

| Data Type | Collected? | Transmitted Off-Device? | Purpose | Shared with Third Parties? |
|-----------|-----------|------------------------|---------|---------------------------|
| Personally identifiable info | No | No | — | No |
| Health info | No | No | — | No |
| Financial info | No | No | — | No |
| Authentication info | No | No | — | No |
| Personal communications | No | No | — | No |
| Location | No | No | — | No |
| Web history | No | No | — | No |
| User activity | No | No | — | No |
| Website content | Yes (only when user clicks Verify) | Yes (to FactSphere HTTPS API for evidence retrieval & verdict generation) | Core fact-verification functionality | Sent only to inference/search providers (Groq, DuckDuckGo, Wikipedia) strictly to verify the user's submitted text; never sold or used for ads. |

### Data Use Certification
- [x] Data is NOT sold to third parties
- [x] Data is NOT used for purposes unrelated to the extension's core functionality
- [x] Data is NOT used for creditworthiness or lending purposes

---

## Privacy Policy

**Privacy Policy URL** [REQUIRED]
Host `PRIVACY_POLICY.md` at a stable public URL before submission — for example via GitHub Pages or raw/blob GitHub URL:
`https://github.com/seemasultana7362/FactSphere-Hallucination-Aware-Multi-Agent-Search-Intelligence-Agentic-AI-LLM-NLP-Chrome-Extension-/blob/main/PRIVACY_POLICY.md`

---

## Distribution & Developer Info

- **Visibility:** Public
- **Regions:** All regions
- **Publisher Name:** Seema Sultana
- **Contact Email:** sultanaseema385@gmail.com
- **Homepage URL:** https://github.com/seemasultana7362/FactSphere-Hallucination-Aware-Multi-Agent-Search-Intelligence-Agentic-AI-LLM-NLP-Chrome-Extension-
- **Support URL:** https://github.com/seemasultana7362/FactSphere-Hallucination-Aware-Multi-Agent-Search-Intelligence-Agentic-AI-LLM-NLP-Chrome-Extension-/issues

---

## Version History

| Version | Date | Changes | Status |
|---------|------|---------|--------|
| 2.0.0 | 2026-12-06 | Universal webpage extraction, right-click verification, full-page multi-claim check, dedicated results report UI, backend-managed API keys, privacy-first defaults, Manifest V3 icons & ZIP build. | Ready for manual submission |

---

## Pre-Submission Checklist (Manual Steps Required by Publisher)

1. Deploy the backend on Render (see `DEPLOYMENT_GUIDE.md`) and verify `https://<your-render-service>.onrender.com/api/health` returns `groq_configured: true`.
2. If your Render URL differs from `https://factsphere-api.onrender.com`, update `chrome-extension/config.js` (`DEFAULT_BACKEND_URL`) and `chrome-extension/manifest.json` (`host_permissions`), then rebuild `dist/factsphere-chrome-extension.zip` with `python scripts/build_extension.py`.
3. Capture at least one 1280×800 screenshot of the live extension popup and `results.html` report.
4. Register / sign in to the [Chrome Web Store Developer Dashboard](https://chrome.google.com/webstore/devconsole) (requires your Google account and one-time \$5 developer registration fee if not already paid).
5. Upload `dist/factsphere-chrome-extension.zip`, paste the fields above, attach screenshots, verify the Privacy Policy URL is live, and click **Submit for Review**.

# Privacy Policy — FactSphere Chrome Extension

**Last Updated:** December 6, 2026  
**Contact:** sultanaseema385@gmail.com  
**Project Repository:** https://github.com/seemasultana7362/FactSphere-Hallucination-Aware-Multi-Agent-Search-Intelligence-Agentic-AI-LLM-NLP-Chrome-Extension-

---

## 1. Summary

FactSphere is a user-initiated AI fact-verification assistant. It is designed around data minimization:

- **No passive browsing tracking:** FactSphere does **not** automatically monitor, record, or transmit your browsing history or webpage content in the background.
- **User-initiated only:** Webpage text or selected text is read **only** when you explicitly trigger a verification (via right-click **"Verify with FactSphere"**, clicking **Verify Selected Text**, clicking **Verify Entire Page**, or clicking **Verify Query** on the optional Google Search helper).
- **No sensitive fields collected:** FactSphere never collects or transmits cookies, authentication tokens, passwords, form field inputs, private messages, financial data, or health records.
- **No data sales or advertising:** We never sell, rent, or transfer user data to data brokers, advertisers, or unrelated third parties.

---

## 2. What Data Is Processed & Why

| Data Type | Collected / Processed? | When Processed | Purpose |
|-----------|------------------------|----------------|---------|
| Selected text or manually entered claim | Yes (user-initiated) | Only when you click Verify or use the context menu | Sent over HTTPS to the FactSphere verification backend to retrieve external evidence and generate a verdict report. |
| Readable webpage text, title, URL, publication date | Yes (user-initiated) | Only when you click **Verify Entire Page** (or page URL/title as citation context on selected-text checks) | Extract factual claims and avoid citing the originating page as its own independent proof. Navigation, ads, forms, and password fields are excluded. |
| Extension preferences (backend URL, model choice, history toggle, Google helper toggle) | Yes (stored in Chrome) | When you change Settings | Remember your preferences via `chrome.storage.sync`. |
| Optional verification history (claim, verdict, confidence estimate, source links, timestamp) | Optional (enabled by default; can be disabled in Settings) | After a user-initiated verification completes | Allow you to reopen or delete past reports from the popup. Full webpage HTML is **not** stored. |
| Passwords, cookies, form inputs, auth tokens, location, payment info, background browsing history | **No** | Never | Not accessed or collected. |

---

## 3. How Data Is Stored

1. **In Your Browser (`chrome.storage`):**
   - Settings are stored in `chrome.storage.sync` (synced across your signed-in Chrome browsers by Google Chrome if Chrome Sync is enabled).
   - Optional verification history (up to 50 recent summaries) is stored locally on your device in `chrome.storage.local`.
   - Active report handoff state is stored temporarily in `chrome.storage.session` and cleared when the browser closes.
2. **On the FactSphere Backend Server:**
   - Submitted text is processed in memory by the four-agent verification pipeline.
   - When server history storage is enabled (`HISTORY_ENABLED=true`), only compact verification summaries (report ID, claim, verdict, confidence estimate, source URLs, page URL/title, timestamp) are persisted in the backend database—never raw webpage HTML or browser cookies.
   - Server logs redact API keys and credentials and do not intentionally log personal information.

---

## 4. Third-Party Services

To verify a claim you submit, the FactSphere backend sends derived search queries and/or claim text to third-party search and AI inference providers:

- **Groq Cloud API** (AI reasoning & verdict synthesis): https://groq.com/privacy-policy/
- **DuckDuckGo** (web search evidence retrieval): https://duckduckgo.com/privacy
- **Wikimedia / Wikipedia API** (encyclopedic reference retrieval): https://foundation.wikimedia.org/wiki/Policy:Privacy_policy
- **Bing Search** (fallback web search retrieval): https://privacy.microsoft.com/
- **Optional search providers** (only if configured by the backend operator via environment variables): Google Programmable Search, Tavily, or Serper.

You should avoid submitting confidential, private, or personally identifiable information inside claims sent for public web fact-checking.

---

## 5. User Controls & Data Deletion

You remain in full control of your data at all times:

- **Disable History Storage:** Open FactSphere **Settings** (`options.html`) and uncheck *"Save recent verification reports locally in Chrome storage"*.
- **Delete Individual Records:** Click the `×` button next to any report in the popup's **Recent Verifications** list.
- **Clear All History:** Click **Clear all** in the popup or **Clear Saved Verification History** in Settings.
- **Disable Google Search Helper:** Uncheck *"Show floating FactSphere helper button on Google Search pages"* in Settings.
- **Uninstall:** Removing the extension from `chrome://extensions` immediately deletes all local extension storage.

---

## 6. Children's Privacy

FactSphere is not directed at children under 13 and does not knowingly collect personal information from children.

---

## 7. Changes to This Policy

We may update this Privacy Policy as FactSphere evolves. Updates will be posted in the project repository with an updated "Last Updated" date before publishing extension updates that materially change data practices.

---

## 8. Contact

For privacy questions or data deletion inquiries regarding the hosted backend, contact:  
**Seema Sultana** — `sultanaseema385@gmail.com`

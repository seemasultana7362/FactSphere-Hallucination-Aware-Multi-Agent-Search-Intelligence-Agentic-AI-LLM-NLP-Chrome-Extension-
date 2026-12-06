<div align="center">

# FactSphere 2.0

### Universal AI-Powered Browser Fact-Verification Assistant

**Hallucination-Aware Multi-Agent Search Intelligence — Chrome Extension (Manifest V3) + Flask Multi-Agent Backend**

*"Verify claims across any webpage using live external evidence and transparent multi-agent reasoning."*

![License](https://img.shields.io/badge/License-MIT-blue?style=for-the-badge)
![Python](https://img.shields.io/badge/Python-3.10+-3776AB?style=for-the-badge&logo=python&logoColor=white)
![Flask](https://img.shields.io/badge/Flask-3.x-000000?style=for-the-badge&logo=flask)
![Manifest V3](https://img.shields.io/badge/Chrome-Manifest%20V3-4285F4?style=for-the-badge&logo=googlechrome&logoColor=white)
![Groq](https://img.shields.io/badge/Groq-Llama%203.3%2070B-orange?style=for-the-badge)

</div>

---

## Overview

**FactSphere 2.0** upgrades the original Google Search-focused FactSphere prototype into a **universal, privacy-first Chrome Extension** and production-ready Python backend. Users can fact-check information from news sites, blogs, Wikipedia, educational pages, search engines (Google, Bing, DuckDuckGo), YouTube titles/descriptions/accessible transcripts, and accessible public posts on social platforms—only when the user explicitly initiates a check.

### Three Primary Verification Modes

1. **Selected Text Verification** — Highlight any passage on a webpage, right-click **"Verify with FactSphere"** (or click **Verify Selected Text** in the popup), and open a full evidence-backed report.
2. **Full Webpage Verification** — Click the FactSphere toolbar icon and select **Verify Entire Page**. FactSphere extracts readable content, identifies individual checkable factual claims, verifies each claim through the 4-agent pipeline, and aggregates a structured report.
3. **Manual Claim Verification** — Enter any statement directly in the extension popup and verify it against live external sources.

**Preserved Feature:** Google Search Intelligence remains available as an optional, user-initiated floating helper on Google Search pages, and legacy `/search`, `/models`, and web frontend routes remain backward-compatible.

---

## System Architecture

```text
┌─────────────────────────────────────────────────────────────────────────┐
│                    Chrome Extension (Manifest V3)                       │
│  popup.html/js   │  results.html/js  │  options.html/js  │  content.js  │
│  page-reader.js (injected on demand via activeTab + scripting)          │
│  background.js (MV3 service worker, context menu, local history)        │
└───────────────────────────────────┬─────────────────────────────────────┘
                                    │ HTTPS JSON (No client API key)
                                    ▼
┌─────────────────────────────────────────────────────────────────────────┐
│                    FactSphere Flask Backend (Render)                    │
│  Security Layer: CORS validation · Sliding-window rate limit · Guards   │
│  Endpoints: /api/health · /api/verify/{claim,selected,page} · /history  │
└───────────────────────────────────┬─────────────────────────────────────┘
                                    │
                                    ▼
┌─────────────────────────────────────────────────────────────────────────┐
│                     4-Agent Verification Pipeline                       │
│  1. Perception Agent  ──► Live search (DuckDuckGo, Wikipedia, Bing,     │
│                           optional Google CSE / Tavily / Serper)        │
│  2. Cleaning Agent    ──► URL & Jaccard deduplication, relevance rank   │
│  3. Reasoning Agent   ──► Groq Llama stance analysis & contradiction    │
│                           detection with prompt-injection isolation     │
│  4. Verdict Agent     ──► Grounded verdict (SUPPORTED / CONTRADICTED /  │
│                           MISLEADING / MIXED / UNVERIFIED) + citations  │
└───────────────────────────────────┬─────────────────────────────────────┘
                                    │
                                    ▼
                 SQLite History Store (metadata & verdicts only)
```

---

## Verdict Categories

| Verdict | Meaning |
|---------|---------|
| **SUPPORTED** | Corroborated by independent retrieved sources with no major contradiction. |
| **CONTRADICTED** | Directly refuted by independent retrieved evidence. |
| **MISLEADING** | Partially true or selectively framed while omitting critical context. |
| **MIXED** | Credible retrieved sources conflict or parts of the claim are contradicted. |
| **UNVERIFIED** | Insufficient, off-topic, or inconclusive evidence. FactSphere never guesses `SUPPORTED` when evidence is missing. |

Confidence scores (`0–100%`) are explicitly labeled as **model confidence estimates**, not statistically calibrated probabilities.

---

## Technology Stack

- **Chrome Extension:** Manifest V3, Vanilla ES Modules (JavaScript), HTML5, CSS3 (Dark Navy Glassmorphism UI), `activeTab`, `scripting`, `storage`, `contextMenus`.
- **Backend API:** Python 3.12+, Flask 3, Gunicorn, SQLite (`factsphere_history.db`), BeautifulSoup4, `requests`, `python-dotenv`.
- **AI & Search:** Groq Cloud SDK (`llama-3.3-70b-versatile` default, plus `llama-3.1-8b-instant`, `llama-4-scout-17b`, `qwen3-32b`), DuckDuckGo (`ddgs`), Wikipedia API (`wikipedia-api`), Bing fallback, plus optional Google Programmable Search, Tavily, and Serper APIs via environment variables.
- **Testing & Packaging:** `pytest` (backend), Node.js built-in test runner `node --test` (extension & page reader), pure-Python icon generator and Chrome Web Store ZIP packager.

---

## Project Structure

```text
FactSphere/
├── backend/
│   ├── app.py                     # Production Flask app factory & routes
│   ├── config.py                  # Environment-driven settings
│   ├── agents/
│   │   ├── perception_agent.py    # Agent 1: Live multi-engine evidence retrieval
│   │   ├── cleaning_agent.py      # Agent 2: Deduplication, filtering, ranking
│   │   ├── reasoning_agent.py     # Agent 3: Stance, context & contradiction analysis
│   │   └── verdict_agent.py       # Agent 4: Grounded verdict & strict citation binding
│   ├── services/
│   │   ├── search_service.py      # DuckDuckGo, Wikipedia, Bing, Google/Tavily/Serper
│   │   ├── evidence_service.py    # Domain credibility context & relevance scoring
│   │   ├── claim_extractor.py     # Atomic factual claim extractor + fallback
│   │   ├── history_service.py     # SQLite verification history store
│   │   └── verification_service.py# 4-agent pipeline orchestrator
│   └── utils/
│       ├── validators.py          # Request, URL/SSRF, model & JSON validation
│       └── security.py            # Rate limiting, CORS, headers, secret redaction
├── chrome-extension/
│   ├── manifest.json              # Production Manifest V3 manifest (v2.0.0)
│   ├── config.js                  # Defaults, restricted URL rules, URL normalizer
│   ├── background.js              # MV3 service worker, context menu & router
│   ├── page-reader.js             # Universal Readability-style & YouTube extractor
│   ├── popup.html / .css / .js    # Extension popup UI
│   ├── results.html / .css / .js  # Full verification report dashboard
│   ├── options.html / .css / .js  # Settings, history toggle & privacy page
│   ├── content.js / .css          # Optional user-initiated Google Search helper
│   ├── styles/theme.css           # Shared dark-navy glassmorphism design system
│   └── icons/                     # 16x16, 48x48, 128x128 PNG icons
├── scripts/
│   ├── generate_icons.py          # Pure-Python PNG icon generator
│   └── build_extension.py         # Validates & builds dist/factsphere-chrome-extension.zip
├── tests/
│   ├── test_backend_api.py        # 14 automated backend pytest tests
│   ├── test_extension.mjs         # 12 automated extension & extractor tests
│   └── dom_fixture.mjs            # Lightweight HTML DOM parser for extractor tests
├── search_backend.py              # Backward-compatible Flask entry point
├── search_frontend.html           # Legacy web UI (served at /)
├── app.py                         # Legacy Streamlit LangGraph QA app (course artifact)
├── requirements.txt               # Lightweight production backend dependencies
├── requirements-streamlit.txt     # Optional dependencies for legacy app.py
├── render.yaml                    # Render Blueprint deployment config
├── .env.example                   # Environment variable template (placeholders only)
├── PRIVACY_POLICY.md              # Public privacy policy for Chrome Web Store
├── CHROME_WEB_STORE_LISTING.md    # Ready-to-submit CWS listing & justifications
├── INSTALLATION_GUIDE.md          # End-user & developer installation steps
└── DEPLOYMENT_GUIDE.md            # Render deployment & CWS packaging guide
```

---

## Local Development Setup

### 1. Backend

```bash
git clone https://github.com/seemasultana7362/FactSphere-Hallucination-Aware-Multi-Agent-Search-Intelligence-Agentic-AI-LLM-NLP-Chrome-Extension-.git
cd FactSphere-Hallucination-Aware-Multi-Agent-Search-Intelligence-Agentic-AI-LLM-NLP-Chrome-Extension-

python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

cp .env.example .env
# Edit .env and set GROQ_API_KEY=your_real_groq_key

python search_backend.py
```

Verify the server is running:

```bash
curl http://localhost:5050/api/health
```

### 2. Chrome Extension (Unpacked Local Testing)

1. Open `chrome://extensions` in Google Chrome.
2. Enable **Developer mode** (top-right).
3. Click **Load unpacked** and select the `chrome-extension/` folder.
4. Click the FactSphere icon → click the gear icon (**Settings**) → set **Backend API URL** to `http://localhost:5050` → click **Test Connection** → **Save Settings**.

See [INSTALLATION_GUIDE.md](INSTALLATION_GUIDE.md) for full instructions.

---

## Environment Variables

Configure these in `.env` locally or in the **Render Dashboard → Environment** in production (never commit secrets):

| Variable | Required | Default | Description |
|----------|----------|---------|-------------|
| `GROQ_API_KEY` | **Yes** | — | Groq Cloud API key from [console.groq.com](https://console.groq.com) |
| `GROQ_DEFAULT_MODEL` | No | `llama-3.3-70b-versatile` | Default Groq model |
| `APP_ENV` | No | `production` | Set `development` locally to permit `localhost` CORS |
| `PORT` | No | `5050` | HTTP bind port (Render injects `$PORT` automatically) |
| `SECRET_KEY` | Recommended | — | Random Flask secret key |
| `GOOGLE_API_KEY` | No | — | Optional Google Custom Search JSON API key |
| `GOOGLE_CX` | No | — | Optional Google Programmable Search Engine ID |
| `TAVILY_API_KEY` | No | — | Optional Tavily Search API key |
| `SERPER_API_KEY` | No | — | Optional Serper.dev Google Search API key |
| `ALLOWED_ORIGINS` | No | — | Comma-separated allowed web origins |
| `ALLOWED_EXTENSION_IDS` | No | — | Optional comma-separated Chrome extension IDs to restrict CORS |
| `FACTSPHERE_CLIENT_TOKEN` | No | — | Optional shared token checked via `X-FactSphere-Token` |
| `RATE_LIMIT_PER_MINUTE` | No | `25` | Sliding-window max verification requests per client/min |
| `DATABASE_URL` | No | `factsphere_history.db` | SQLite path (`sqlite:///path/to/file.db`) |
| `HISTORY_ENABLED` | No | `true` | Enable/disable server-side verification record storage |

---

## API Documentation

### `GET /api/health`
Returns server status, version, whether `GROQ_API_KEY` is configured (boolean only—never reveals keys), and active search providers.

### `POST /api/verify/claim`
Verify a standalone factual statement.

```json
{
  "claim": "Pure water boils at 100 degrees Celsius at standard atmospheric pressure.",
  "model": "llama-3.3-70b-versatile"
}
```

### `POST /api/verify/selected`
Verify text highlighted by the user on a webpage.

```json
{
  "selected_text": "Global solar capacity surpassed 2 terawatts in 2025.",
  "page_url": "https://example.com/article",
  "page_title": "Energy Report 2025",
  "context": "Optional meta description"
}
```

### `POST /api/verify/page`
Extract up to `max_claims` (1–6) factual claims from readable webpage text and verify each.

```json
{
  "title": "Article Title",
  "url": "https://example.com/article",
  "content": "Extracted readable article text...",
  "publication_date": "2025-11-12",
  "max_claims": 5
}
```

### `GET /api/verification/<verification_id>`
Retrieve a previously generated verification report by ID.

### `GET /api/history` · `DELETE /api/history` · `DELETE /api/history/<verification_id>`
List recent verification metadata, clear all server history, or delete a single record.

### Legacy Endpoints (Preserved)
- `GET /models` & `GET /api/models` — List available Groq models.
- `POST /search` — Original multi-engine search & hallucination risk scoring endpoint.
- `GET /` — Serves `search_frontend.html`.

---

## Testing

```bash
# Backend test suite (14 tests)
.venv/bin/pytest -v

# Chrome extension & universal page-reader test suite (12 tests)
node --test tests/test_extension.mjs

# Build & validate Chrome Web Store ZIP
.venv/bin/python scripts/build_extension.py
```

---

## Deployment & Chrome Web Store Publishing

- **Backend (Render):** Full instructions in [DEPLOYMENT_GUIDE.md](DEPLOYMENT_GUIDE.md) using `render.yaml`.
- **Chrome Web Store:** Store listing copy, permission justifications, and privacy disclosures are ready in [CHROME_WEB_STORE_LISTING.md](CHROME_WEB_STORE_LISTING.md) and [PRIVACY_POLICY.md](PRIVACY_POLICY.md). Packaging generates `dist/factsphere-chrome-extension.zip` with `manifest.json` at the ZIP root.

---

## Screenshots

Existing FactSphere project visuals are located in `screenshots/`:

- `screenshots/home.jpeg` — FactSphere Search Intelligence web interface
- `screenshots/pipeline.png` — Multi-agent verification pipeline view
- `screenshots/result.png` — Evidence-backed verification output

*(Before Chrome Web Store submission, capture fresh 1280×800 screenshots of the v2.0 extension popup, right-click menu, and `results.html` report page as noted in [CHROME_WEB_STORE_LISTING.md](CHROME_WEB_STORE_LISTING.md).)*

---

## Privacy & Security

- **User-initiated by default:** FactSphere never passively monitors browsing history or transmits pages automatically.
- **No client-side API keys:** Groq and search provider secrets live solely in backend environment variables.
- **Strict DOM hygiene:** `page-reader.js` ignores cookies, auth tokens, password fields, form values, hidden elements, ads, and cookie banners.
- **Prompt-injection isolation:** Extracted webpage text is delimited as untrusted data (`<UNTRUSTED_CLAIM>`, `<RETRIEVED_EVIDENCE>`) and never executed as instructions.
- **Zero citation fabrication:** All returned source URLs are strictly bound to actual retrieved search items.

Read the full policy in [PRIVACY_POLICY.md](PRIVACY_POLICY.md).

---

## Known Limitations

- **Render Free Tier Cold Starts:** Free-tier Render web services spin down after ~15 minutes of inactivity; the first verification after idle may take 30–50 seconds.
- **Protected / Paywalled Pages:** Pages behind login walls, DRM/canvas renderers, or browser-restricted schemes (`chrome://`, Chrome Web Store) cannot be extracted automatically; users can paste claims manually in the popup.
- **YouTube Transcripts:** Transcript extraction reads accessible transcript segments when available in the page DOM; if a video has no captions or the transcript panel is unavailable, FactSphere falls back to title, channel, and description metadata.
- **AI Confidence Scores:** Confidence values represent heuristic LLM estimates rather than statistically calibrated probabilities and should be used alongside the cited primary sources.

---

## Author

**Seema Sultana** — Computer Science Engineering  
GitHub: [seemasultana7362](https://github.com/seemasultana7362) · Email: sultanaseema385@gmail.com

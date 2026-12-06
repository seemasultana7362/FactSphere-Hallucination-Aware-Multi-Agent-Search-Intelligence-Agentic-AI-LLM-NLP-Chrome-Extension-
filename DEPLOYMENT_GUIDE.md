# FactSphere 2.0 — Deployment & Publishing Guide

This guide covers deploying the FactSphere backend on **Render** (free-tier compatible) and packaging the Chrome Extension for the **Chrome Web Store**.

---

## Part 1: Deploy Backend on Render

### Method A: One-Click Render Blueprint (`render.yaml`)

1. Push your updated branch to GitHub.
2. Sign in to [render.com](https://render.com).
3. Click **New +** → **Blueprint** and connect your GitHub repository.
4. Render automatically reads `render.yaml`:
   - **Runtime:** Python 3.12
   - **Build Command:** `pip install --upgrade pip && pip install -r requirements.txt`
   - **Start Command:** `gunicorn backend.app:app --bind 0.0.0.0:$PORT --workers 2 --threads 4 --timeout 120`
   - **Health Check Path:** `/api/health`
   - **Plan:** `free`
5. When prompted for unsynced secrets, add:
   - `GROQ_API_KEY` *(Required)* — your Groq Cloud API key from [console.groq.com](https://console.groq.com)
   - Optional search provider keys: `GOOGLE_API_KEY`, `GOOGLE_CX`, `TAVILY_API_KEY`, `SERPER_API_KEY`
   - Optional CORS pinning: `ALLOWED_ORIGINS` (e.g. `https://factsphere-api.onrender.com`), `ALLOWED_EXTENSION_IDS` (after publishing to Chrome Web Store)
6. Click **Apply** and wait for the build to complete.
7. Test the deployed health endpoint:
   ```bash
   curl https://<your-service-name>.onrender.com/api/health
   ```
   Confirm `"status": "ok"` and `"groq_configured": true`.

### Method B: Manual Render Web Service

1. In Render, click **New +** → **Web Service** → select your repository.
2. Configure:
   - **Environment:** Python 3
   - **Build Command:** `pip install --upgrade pip && pip install -r requirements.txt`
   - **Start Command:** `gunicorn backend.app:app --bind 0.0.0.0:$PORT --workers 2 --threads 4 --timeout 120`
   - **Health Check Path:** `/api/health`
   - **Instance Type:** Free
3. Add environment variables (`APP_ENV=production`, `GROQ_API_KEY`, `SECRET_KEY`, `RATE_LIMIT_PER_MINUTE=25`).

### Render Free-Tier Limitations to Know

- **Cold Starts:** Free instances sleep after ~15 minutes of inactivity. The first request after sleep can take 30–50 seconds. The extension uses 55s (claim) and 110s (page) timeouts to tolerate cold starts gracefully.
- **Ephemeral Filesystem:** On Render's free tier, local SQLite files (`factsphere_history.db`) reset on redeploy/restart. The Chrome extension stores user history locally in `chrome.storage.local` so users do not lose their browser history during Render restarts. For persistent server-side history, upgrade to a Render Disk or managed database later.
- **RAM Budget (512 MB):** `requirements.txt` intentionally excludes heavy ML libraries (`sentence-transformers`, `chromadb`, `torch`, `streamlit`) so the backend fits comfortably inside Render's 512 MB free-tier memory limit.

---

## Part 2: Point Extension to Your Deployed Backend URL

If your Render service URL is `https://factsphere-api.onrender.com`, no changes are needed.

If Render assigns a different URL (e.g. `https://factsphere-api-xxxx.onrender.com`):
1. Update `DEFAULT_BACKEND_URL` in `chrome-extension/config.js`.
2. Update `host_permissions` in `chrome-extension/manifest.json` to `["https://factsphere-api-xxxx.onrender.com/*"]`.
3. Update `DEFAULT_PREFS.backendUrl` in `chrome-extension/content.js`.
4. Re-run tests and rebuild the ZIP:
   ```bash
   node --test tests/test_extension.mjs
   .venv/bin/python scripts/build_extension.py
   ```

---

## Part 3: Package & Publish to the Chrome Web Store

1. Run the validation and packaging script:
   ```bash
   .venv/bin/python scripts/build_extension.py
   ```
   This verifies:
   - Valid Manifest V3
   - Exact PNG icon dimensions (`16x16`, `48x48`, `128x128`)
   - Zero `localhost` / `127.0.0.1` URLs
   - Zero exposed API keys or inline scripts
   - `manifest.json` directly inside the ZIP root
   - Clean archive at `dist/factsphere-chrome-extension.zip` (excluding `.env`, backend code, tests, git metadata)

2. Open the [Chrome Web Store Developer Dashboard](https://chrome.google.com/webstore/devconsole).
3. Click **New Item** and upload `dist/factsphere-chrome-extension.zip`.
4. Copy the store listing text, permission justifications, and privacy disclosures from [CHROME_WEB_STORE_LISTING.md](CHROME_WEB_STORE_LISTING.md).
5. Upload at least one 1280×800 screenshot and link your hosted `PRIVACY_POLICY.md` URL.
6. Submit for Chrome Web Store review.
7. *(Optional post-approval hardening)*: Once Google assigns your permanent 32-character Extension ID, add it to `ALLOWED_EXTENSION_IDS` in Render Environment settings to pin CORS exclusively to your published extension.

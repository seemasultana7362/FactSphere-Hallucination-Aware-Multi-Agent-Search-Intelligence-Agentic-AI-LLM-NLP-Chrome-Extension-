# FactSphere 2.0 — Run & Usage Instructions

This guide matches the current **FactSphere 2.0** architecture described in [README.md](README.md).

---

## 1. Run the FactSphere 2.0 Backend Locally

### Prerequisites
- Python 3.10+ (tested on Python 3.12 / 3.14)
- A free Groq API key from [console.groq.com](https://console.groq.com)

### Setup & Start

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

cp .env.example .env
# Open .env and set:
#   APP_ENV=development
#   GROQ_API_KEY=gsk_your_actual_key_here

python search_backend.py
```

The API server listens on `http://localhost:5050` (check `http://localhost:5050/api/health`).

---

## 2. Load and Test the Chrome Extension Locally

1. Open Google Chrome and navigate to `chrome://extensions`.
2. Turn on **Developer mode** in the top-right corner.
3. Click **Load unpacked** and choose the `chrome-extension/` directory.
4. Click the **FactSphere** icon in the toolbar → click **⚙** (Settings).
5. Change **FactSphere Backend API URL** to `http://localhost:5050` and click **Test Connection** → **Save Settings**.
6. Try all three modes:
   - **Right-click Selected Text:** Highlight any factual sentence on Wikipedia or a news site → right-click → **Verify with FactSphere**.
   - **Verify Entire Page:** Open any article or YouTube video → click FactSphere icon → **Verify Entire Page**.
   - **Manual Claim:** Type a claim in the popup textarea → click **Verify Claim**.

---

## 3. Run Automated Tests

```bash
# Backend API & 4-agent pipeline tests
.venv/bin/pytest -v

# Chrome extension, manifest, service worker & page-reader tests
node --test tests/test_extension.mjs
```

---

## 4. Package for Chrome Web Store

```bash
.venv/bin/python scripts/build_extension.py
```

Outputs `dist/factsphere-chrome-extension.zip` with `manifest.json` at the root. See [DEPLOYMENT_GUIDE.md](DEPLOYMENT_GUIDE.md) and [CHROME_WEB_STORE_LISTING.md](CHROME_WEB_STORE_LISTING.md) for deployment and store submission steps.

---

## 5. Legacy Course Components (Optional / Archived)

The repository also retains the original course prototypes for reference:
- `app.py` — Standalone Streamlit 5-agent LangGraph QA demo (requires `pip install -r requirements-streamlit.txt`, run via `streamlit run app.py` using your Groq API key).
- `FactSphere.ipynb` / `FactSphere_Colab.ipynb` — Original Google Colab assessment notebooks.

These legacy files are **not required** for the FactSphere 2.0 Chrome Extension or Render backend deployment.

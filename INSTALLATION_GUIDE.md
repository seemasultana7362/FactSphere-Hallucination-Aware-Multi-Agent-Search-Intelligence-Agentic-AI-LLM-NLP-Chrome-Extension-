# FactSphere 2.0 — Installation Guide

## Option A: Install Unpacked in Chrome (Developer / Testing)

1. Download or clone the repository:
   ```bash
   git clone https://github.com/seemasultana7362/FactSphere-Hallucination-Aware-Multi-Agent-Search-Intelligence-Agentic-AI-LLM-NLP-Chrome-Extension-.git
   cd FactSphere-Hallucination-Aware-Multi-Agent-Search-Intelligence-Agentic-AI-LLM-NLP-Chrome-Extension-
   ```
2. Open Chrome and go to `chrome://extensions`.
3. Toggle **Developer mode** ON (top-right).
4. Click **Load unpacked**.
5. Select the `chrome-extension` folder inside the repository.
6. Pin **FactSphere — AI Fact Verification** to your Chrome toolbar.

### Connecting to a Local Backend vs. Deployed Render Backend
- **Production (default):** Points to `https://factsphere-api.onrender.com` (once deployed). No API key is needed in the extension.
- **Local testing:** Start the backend locally (`python search_backend.py`), open FactSphere **Settings** (`⚙` icon in the popup), set **Backend API URL** to `http://localhost:5050`, click **Test Connection**, and click **Save Settings**.

---

## Option B: Install Backend Locally

1. Ensure **Python 3.10+** is installed (`python3 --version`).
2. Create and activate a virtual environment:
   ```bash
   python3 -m venv .venv
   source .venv/bin/activate   # Windows: .venv\Scripts\activate
   ```
3. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```
4. Create `.env` from `.env.example`:
   ```bash
   cp .env.example .env
   ```
5. Edit `.env` and add your Groq API key (`GROQ_API_KEY=gsk_...` from [console.groq.com](https://console.groq.com)). Optionally add `GOOGLE_API_KEY` + `GOOGLE_CX`, `TAVILY_API_KEY`, or `SERPER_API_KEY`.
6. Start the server:
   ```bash
   python search_backend.py
   ```
7. Confirm health:
   ```bash
   curl http://localhost:5050/api/health
   ```
   Expected response includes `"status": "ok"` and `"groq_configured": true`.

---

## Option C: End-User Installation (After Chrome Web Store Publication)

Once published and approved on the Chrome Web Store:
1. Open the FactSphere listing in the Chrome Web Store.
2. Click **Add to Chrome** → **Add extension**.
3. Highlight any text on any webpage, right-click, and select **Verify with FactSphere**—or click the toolbar icon to verify an entire page or enter a claim manually.

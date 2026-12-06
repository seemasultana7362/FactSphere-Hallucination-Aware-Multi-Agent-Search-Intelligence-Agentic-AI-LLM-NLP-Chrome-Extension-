"""
search_backend.py — FactSphere 2.0 Entry Point (Backward-Compatible)
====================================================================
Delegates to the modular `backend.app` Flask application so existing scripts,
local development commands (`python search_backend.py`), and Gunicorn commands
(`gunicorn search_backend:app`) continue to work seamlessly.
"""

from __future__ import annotations

from backend.app import app, create_app
from backend.config import GROQ_MODELS, load_settings

__all__ = ["app", "create_app", "GROQ_MODELS"]

if __name__ == "__main__":
    settings = load_settings()
    print("=" * 64)
    print(f"  FactSphere 2.0 Backend Server (env={settings.app_env})")
    print(f"  Listening on http://0.0.0.0:{settings.port}")
    print(f"  Groq API Key configured: {'YES' if settings.groq_api_key else 'NO (set GROQ_API_KEY)'}")
    print("=" * 64)
    app.run(host="0.0.0.0", port=settings.port, debug=not settings.is_production())

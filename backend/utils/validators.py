"""Request payload validation, safe URL validation, and LLM JSON validation."""

from __future__ import annotations

import ipaddress
import json
import re
from typing import Any
from urllib.parse import urlparse

from backend.config import GROQ_MODELS, LEGACY_MODEL_ALIASES, VALID_VERDICTS

BLOCKED_URL_SCHEMES = {"javascript", "data", "file", "chrome", "chrome-extension", "about", "vbscript"}
PRIVATE_HOSTNAMES = {"localhost", "127.0.0.1", "0.0.0.0", "::1", "metadata.google.internal"}


class ValidationError(ValueError):
    """Raised when incoming API payload fails validation."""

    def __init__(self, message: str, status_code: int = 400) -> None:
        super().__init__(message)
        self.status_code = status_code


def validate_http_url(url: str | None, *, allow_empty: bool = True) -> str:
    """Validate that a URL uses http/https and does not point to unsafe schemes or SSRF targets."""
    if not url:
        if allow_empty:
            return ""
        raise ValidationError("A valid http(s) URL is required.")
    if not isinstance(url, str):
        raise ValidationError("URL must be a string.")
    trimmed = url.strip()
    if not trimmed:
        if allow_empty:
            return ""
        raise ValidationError("URL cannot be empty.")
    if len(trimmed) > 2048:
        raise ValidationError("URL exceeds maximum allowed length (2048 characters).")

    parsed = urlparse(trimmed)
    scheme = (parsed.scheme or "").lower()
    if scheme in BLOCKED_URL_SCHEMES or scheme not in ("http", "https"):
        raise ValidationError("Only http:// and https:// URLs are permitted.")
    if not parsed.netloc or not parsed.hostname:
        raise ValidationError("URL must include a valid hostname.")

    host = parsed.hostname.lower()
    if host in PRIVATE_HOSTNAMES or host.endswith(".local") or host.endswith(".internal"):
        # For metadata reference fields (like page_url from a local test page), strip unsafe SSRF targets
        raise ValidationError("Private or internal network URLs are not permitted.")

    try:
        ip = ipaddress.ip_address(host)
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved:
            raise ValidationError("Private IP address URLs are not permitted.")
    except ValueError:
        pass  # Not an IP literal; standard domain name

    return trimmed


def sanitize_reference_url(url: str | None) -> str:
    """Sanitize a source/page URL for display metadata without raising on benign empty values."""
    if not url or not isinstance(url, str):
        return ""
    trimmed = url.strip()
    if not trimmed or len(trimmed) > 2048:
        return ""
    parsed = urlparse(trimmed)
    if (parsed.scheme or "").lower() not in ("http", "https") or not parsed.hostname:
        return ""
    return trimmed


def extract_domain(url: str) -> str:
    """Extract normalized domain from an http(s) URL."""
    if not url:
        return ""
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower()
    if host.startswith("www."):
        host = host[4:]
    return host


def validate_model(model: str | None, default_model: str) -> str:
    """Validate requested Groq model against allowlist, remapping retired legacy IDs."""
    if not model:
        return default_model
    if not isinstance(model, str):
        raise ValidationError("Model must be a string.")
    cleaned = model.strip()
    if not cleaned:
        return default_model
    cleaned = LEGACY_MODEL_ALIASES.get(cleaned, cleaned)
    if cleaned not in GROQ_MODELS:
        raise ValidationError(
            f"Unsupported model '{cleaned}'. Supported models: {', '.join(GROQ_MODELS)}."
        )
    return cleaned


def validate_text_field(
    value: Any,
    field_name: str,
    *,
    min_chars: int = 3,
    max_chars: int = 2000,
) -> str:
    """Validate required non-empty text input within length bounds."""
    if not isinstance(value, str):
        raise ValidationError(f"Field '{field_name}' must be a non-empty string.")
    cleaned = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", " ", value)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    if not cleaned:
        raise ValidationError(f"Field '{field_name}' cannot be empty.")
    if len(cleaned) < min_chars:
        raise ValidationError(
            f"Field '{field_name}' is too short (minimum {min_chars} characters)."
        )
    if len(cleaned) > max_chars:
        raise ValidationError(
            f"Field '{field_name}' exceeds the maximum allowed length of {max_chars} characters.",
            status_code=413,
        )
    return cleaned


def parse_json_object(raw_text: str) -> dict[str, Any] | None:
    """Safely extract and parse a JSON object from an LLM response."""
    if not raw_text or not isinstance(raw_text, str):
        return None
    text = raw_text.strip()
    # Strip markdown code fences if present
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    try:
        parsed = json.loads(text)
        if isinstance(parsed, dict):
            return parsed
    except json.JSONDecodeError:
        pass

    # Attempt balanced brace extraction
    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end != -1 and end > start:
        try:
            parsed = json.loads(text[start : end + 1])
            if isinstance(parsed, dict):
                return parsed
        except json.JSONDecodeError:
            return None
    return None


def normalize_verdict(verdict: Any) -> str:
    """Ensure verdict strictly conforms to allowed FactSphere 2.0 categories."""
    if not isinstance(verdict, str):
        return "UNVERIFIED"
    v = verdict.strip().upper().replace(" ", "_")
    mapping = {
        "SUPPORTED": "SUPPORTED",
        "TRUE": "SUPPORTED",
        "VERIFIED": "SUPPORTED",
        "RELIABLE": "SUPPORTED",
        "CONTRADICTED": "CONTRADICTED",
        "FALSE": "CONTRADICTED",
        "REFUTED": "CONTRADICTED",
        "DEBUNKED": "CONTRADICTED",
        "MISLEADING": "MISLEADING",
        "MOSTLY_FALSE": "MISLEADING",
        "PARTIALLY_FALSE": "MISLEADING",
        "OUT_OF_CONTEXT": "MISLEADING",
        "MIXED": "MIXED",
        "PARTIALLY_SUPPORTED": "MIXED",
        "DISPUTED": "MIXED",
        "CONFLICTING": "MIXED",
        "UNVERIFIED": "UNVERIFIED",
        "INSUFFICIENT": "UNVERIFIED",
        "UNCERTAIN": "UNVERIFIED",
        "NOT_ENOUGH_EVIDENCE": "UNVERIFIED",
    }
    normalized = mapping.get(v, "UNVERIFIED")
    return normalized if normalized in VALID_VERDICTS else "UNVERIFIED"


def normalize_stance(stance: Any) -> str:
    """Normalize per-source stance value."""
    if not isinstance(stance, str):
        return "NEUTRAL"
    s = stance.strip().upper()
    if s in ("SUPPORTS", "SUPPORTED", "SUPPORTING", "AGREES"):
        return "SUPPORTS"
    if s in ("CONTRADICTS", "CONTRADICTED", "CONTRADICTING", "REFUTES", "DISAGREES"):
        return "CONTRADICTS"
    if s in ("MIXED", "PARTIAL", "NUANCED", "CONTEXT"):
        return "MIXED"
    return "NEUTRAL"


def clamp_confidence(value: Any, default: int = 35) -> int:
    """Clamp confidence estimate to integer range 0..100."""
    try:
        num = int(round(float(value)))
    except (TypeError, ValueError):
        num = default
    return max(0, min(100, num))

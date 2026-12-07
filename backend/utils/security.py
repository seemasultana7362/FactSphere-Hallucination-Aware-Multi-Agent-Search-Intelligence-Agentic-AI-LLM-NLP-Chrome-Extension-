"""Security utilities: rate limiting, CORS validation, safe logging, prompt isolation."""

from __future__ import annotations

import logging
import re
import threading
import time
from collections import deque
from typing import Iterable

from flask import Request, Response

SECRET_PATTERNS = (
    re.compile(r"gsk_[A-Za-z0-9_-]{12,}"),
    re.compile(r"AIza[0-9A-Za-z_-]{20,}"),
    re.compile(r"sk-[A-Za-z0-9_-]{16,}"),
    re.compile(r"(?i)(api[_-]?key|authorization|bearer|token)\s*[:=]\s*['\"]?[^\s'\",;}{]+"),
)


def redact_secrets(text: str) -> str:
    """Mask potential API keys or bearer tokens before logging."""
    if not text:
        return ""
    sanitized = str(text)
    for pattern in SECRET_PATTERNS:
        sanitized = pattern.sub("[REDACTED]", sanitized)
    return sanitized


class SecretRedactingFilter(logging.Filter):
    """Logging filter that ensures secrets are never emitted to stdout/stderr."""

    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.msg, str):
            record.msg = redact_secrets(record.msg)
        if record.args:
            record.args = tuple(redact_secrets(str(a)) for a in record.args)
        return True


def configure_secure_logging() -> logging.Logger:
    """Configure application logger with secret redaction."""
    logger = logging.getLogger("factsphere")
    if not logger.handlers:
        handler = logging.StreamHandler()
        formatter = logging.Formatter(
            "%(asctime)s [%(levelname)s] %(name)s: %(message)s",
            datefmt="%Y-%m-%dT%H:%M:%S",
        )
        handler.setFormatter(formatter)
        handler.addFilter(SecretRedactingFilter())
        logger.addHandler(handler)
    logger.setLevel(logging.INFO)
    logger.propagate = False
    return logger


class SlidingWindowRateLimiter:
    """Thread-safe in-memory sliding-window rate limiter per client key."""

    def __init__(self, max_requests: int = 25, window_seconds: int = 60) -> None:
        self.max_requests = max(1, max_requests)
        self.window_seconds = max(1, window_seconds)
        self._buckets: dict[str, deque[float]] = {}
        self._lock = threading.Lock()

    def allow(self, key: str) -> tuple[bool, int, int]:
        """Return (allowed, remaining, retry_after_seconds)."""
        now = time.monotonic()
        cutoff = now - self.window_seconds
        with self._lock:
            bucket = self._buckets.setdefault(key, deque())
            while bucket and bucket[0] <= cutoff:
                bucket.popleft()
            if len(bucket) >= self.max_requests:
                retry_after = max(1, int(self.window_seconds - (now - bucket[0])) + 1)
                return False, 0, retry_after
            bucket.append(now)
            remaining = max(0, self.max_requests - len(bucket))
            # Prevent unbounded memory growth from stale keys
            if len(self._buckets) > 5000:
                stale = [k for k, v in self._buckets.items() if not v or v[-1] <= cutoff]
                for k in stale:
                    del self._buckets[k]
            return True, remaining, 0

    def reset(self) -> None:
        with self._lock:
            self._buckets.clear()


def extract_client_identifier(req: Request) -> str:
    """Derive a stable rate-limit key from proxy-aware client IP and client header."""
    forwarded = req.headers.get("X-Forwarded-For", "").split(",")[0].strip()
    ip = forwarded or req.remote_addr or "unknown"
    ext_client = req.headers.get("X-FactSphere-Client", "").strip()[:32]
    return f"{ip}:{ext_client}" if ext_client else ip


def is_origin_allowed(
    origin: str | None,
    allowed_origins: Iterable[str],
    allowed_extension_ids: Iterable[str],
    allow_localhost: bool = False,
    request_host: str | None = None,
) -> bool:
    """Validate incoming Origin header for CORS responses."""
    if not origin:
        return True
    origin = origin.strip()

    # Always permit same-origin requests from the backend's own hosted web UI
    if request_host:
        host_clean = request_host.strip().lower()
        if origin.lower() in (f"https://{host_clean}", f"http://{host_clean}"):
            return True

    ext_ids = {eid.strip() for eid in allowed_extension_ids if eid.strip()}
    if origin.startswith("chrome-extension://"):
        if not ext_ids:
            # Public extension mode: allow Chrome extension origins when no fixed ID list is pinned.
            # Note: CORS is never relied on alone for abuse control; rate limiting & payload checks apply.
            return bool(re.fullmatch(r"chrome-extension://[a-p]{32}", origin))
        ext_id = origin[len("chrome-extension://") :]
        return ext_id in ext_ids

    if origin in set(allowed_origins):
        return True

    if allow_localhost and re.fullmatch(
        r"http://(localhost|127\.0\.0\.1)(:\d{2,5})?", origin
    ):
        return True

    return False


def apply_security_headers(response: Response, is_https: bool = False) -> Response:
    """Attach standard defensive HTTP headers to every API response."""
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    response.headers.setdefault("Permissions-Policy", "camera=(), geolocation=(), microphone=()")
    if is_https:
        response.headers.setdefault(
            "Strict-Transport-Security", "max-age=31536000; includeSubDomains"
        )
    return response


def sanitize_untrusted_text(text: str, max_length: int) -> str:
    """Normalize untrusted webpage or user text and strip control chars."""
    if not isinstance(text, str):
        return ""
    cleaned = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", " ", text)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    if len(cleaned) > max_length:
        cleaned = cleaned[:max_length].rstrip()
    return cleaned


def wrap_untrusted_data(tag: str, content: str) -> str:
    """Wrap untrusted webpage/claim text in clear delimiters to mitigate prompt injection."""
    safe_tag = re.sub(r"[^A-Z0-9_]", "", tag.upper()) or "DATA"
    escaped = content.replace(f"</{safe_tag}>", f"[/{safe_tag}]")
    return f"<{safe_tag}>\n{escaped}\n</{safe_tag}>"

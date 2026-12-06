"""Chrome Web Store Extension Packaging & Validation Script.

Validates chrome-extension/ for Manifest V3 & Chrome Web Store readiness and
builds dist/factsphere-chrome-extension.zip with manifest.json at the ZIP root.
"""

from __future__ import annotations

import json
import os
import re
import struct
import sys
import zipfile

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EXT_DIR = os.path.join(REPO_ROOT, "chrome-extension")
DIST_DIR = os.path.join(REPO_ROOT, "dist")
ZIP_PATH = os.path.join(DIST_DIR, "factsphere-chrome-extension.zip")

EXCLUDED_NAMES = {
    ".DS_Store",
    "Thumbs.db",
    ".env",
    ".gitignore",
    "README.md",
    "CHROMEWEBSTORE.md",
}
EXCLUDED_EXTENSIONS = {".map", ".bak", ".tmp", ".log", ".py"}

SECRET_REGEX = re.compile(r"(gsk_[A-Za-z0-9_-]{12,}|AIza[0-9A-Za-z_-]{20,}|sk-[A-Za-z0-9_-]{16,})")
INLINE_HANDLER_REGEX = re.compile(r"\bon(?:click|change|input|submit|load|error)\s*=", re.IGNORECASE)
REMOTE_SCRIPT_REGEX = re.compile(r"<script[^>]+src\s*=\s*['\"]https?://", re.IGNORECASE)


def read_png_dimensions(path: str) -> tuple[int, int]:
    with open(path, "rb") as f:
        header = f.read(24)
    if len(header) < 24 or header[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError(f"{path} is not a valid PNG file.")
    width, height = struct.unpack(">II", header[16:24])
    return width, height


def validate_extension() -> list[str]:
    errors: list[str] = []
    manifest_path = os.path.join(EXT_DIR, "manifest.json")
    if not os.path.exists(manifest_path):
        return ["Missing chrome-extension/manifest.json"]

    with open(manifest_path, "r", encoding="utf-8") as f:
        manifest = json.load(f)

    if manifest.get("manifest_version") != 3:
        errors.append("manifest_version must be 3.")

    # Check no localhost in manifest permissions or matches
    manifest_str = json.dumps(manifest)
    if "localhost" in manifest_str or "127.0.0.1" in manifest_str:
        errors.append("manifest.json must not contain developer-only localhost/127.0.0.1 URLs.")

    # Verify icons exist with exact declared dimensions
    icons = manifest.get("icons", {})
    for size_key in ("16", "48", "128"):
        rel = icons.get(size_key)
        if not rel:
            errors.append(f"Missing icon entry for size {size_key} in manifest.json.")
            continue
        full = os.path.join(EXT_DIR, rel)
        if not os.path.exists(full):
            errors.append(f"Referenced icon file does not exist: {rel}")
            continue
        try:
            w, h = read_png_dimensions(full)
            expected = int(size_key)
            if (w, h) != (expected, expected):
                errors.append(f"Icon {rel} is {w}x{h}, expected {expected}x{expected}.")
        except Exception as exc:
            errors.append(str(exc))

    # Scan text files for hardcoded secrets, remote JS, or inline handlers
    for dirpath, _dirnames, filenames in os.walk(EXT_DIR):
        for fname in filenames:
            if fname in EXCLUDED_NAMES or os.path.splitext(fname)[1].lower() in EXCLUDED_EXTENSIONS:
                continue
            full = os.path.join(dirpath, fname)
            rel = os.path.relpath(full, EXT_DIR)
            ext = os.path.splitext(fname)[1].lower()
            if ext in (".js", ".html", ".css", ".json"):
                with open(full, "r", encoding="utf-8") as fh:
                    text = fh.read()
                if SECRET_REGEX.search(text):
                    errors.append(f"Potential hardcoded API secret detected in {rel}.")
                if ext == ".html":
                    if INLINE_HANDLER_REGEX.search(text):
                        errors.append(f"Inline HTML event handler detected in {rel} (violates MV3 CSP).")
                    if REMOTE_SCRIPT_REGEX.search(text):
                        errors.append(f"Remote executable <script> detected in {rel} (violates CWS policy).")

    return errors


def build_zip() -> str:
    errors = validate_extension()
    if errors:
        print("Extension validation failed:", file=sys.stderr)
        for err in errors:
            print(f"  - {err}", file=sys.stderr)
        sys.exit(1)

    os.makedirs(DIST_DIR, exist_ok=True)
    if os.path.exists(ZIP_PATH):
        os.remove(ZIP_PATH)

    included: list[str] = []
    with zipfile.ZipFile(ZIP_PATH, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for dirpath, dirnames, filenames in os.walk(EXT_DIR):
            dirnames[:] = sorted(d for d in dirnames if not d.startswith("."))
            for fname in sorted(filenames):
                if fname.startswith(".") or fname in EXCLUDED_NAMES:
                    continue
                if os.path.splitext(fname)[1].lower() in EXCLUDED_EXTENSIONS:
                    continue
                full = os.path.join(dirpath, fname)
                arcname = os.path.relpath(full, EXT_DIR).replace(os.sep, "/")
                zf.write(full, arcname)
                included.append(arcname)

    if "manifest.json" not in included:
        print("Error: manifest.json missing from ZIP root!", file=sys.stderr)
        sys.exit(1)

    size_kb = os.path.getsize(ZIP_PATH) / 1024.0
    print(f"Built {ZIP_PATH} ({size_kb:.1f} KB, {len(included)} files):")
    for f in included:
        print(f"  - {f}")
    return ZIP_PATH


if __name__ == "__main__":
    build_zip()

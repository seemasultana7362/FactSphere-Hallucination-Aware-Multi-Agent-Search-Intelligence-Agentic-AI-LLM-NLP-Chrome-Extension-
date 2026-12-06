"""Agent 2 — Cleaning Agent.

Removes duplicate evidence, filters low-relevance or malformed items, normalizes
text, prioritizes independent external domains over the originating page, and
strictly preserves original source URLs and attribution.
"""

from __future__ import annotations

import logging
from typing import Any
from urllib.parse import urlparse, urlunparse

from backend.services.evidence_service import enrich_evidence_item, tokenize_keywords
from backend.utils.validators import sanitize_reference_url

logger = logging.getLogger("factsphere")

CREDIBILITY_PRIORITY = {
    "institutional": 0.25,
    "reference": 0.18,
    "organization": 0.10,
    "web": 0.05,
    "social": -0.05,
    "unknown": 0.0,
}


def _canonical_url(url: str) -> str:
    parsed = urlparse(url)
    path = parsed.path.rstrip("/") or "/"
    return urlunparse((parsed.scheme.lower(), parsed.netloc.lower(), path, "", "", ""))


def _jaccard_similarity(a: set[str], b: set[str]) -> float:
    if not a or not b:
        return 0.0
    union = a | b
    return len(a & b) / len(union) if union else 0.0


class CleaningAgent:
    """Deduplicates, filters, and ranks retrieved evidence while preserving provenance."""

    def run(
        self,
        claim: str,
        raw_evidence: list[dict[str, Any]],
        *,
        max_items: int = 8,
    ) -> dict[str, Any]:
        if not raw_evidence:
            return {
                "status": "completed",
                "evidence": [],
                "removed_count": 0,
                "error": "",
            }

        seen_urls: set[str] = set()
        seen_token_sets: list[set[str]] = []
        cleaned: list[dict[str, Any]] = []
        removed = 0

        for raw in raw_evidence:
            url = sanitize_reference_url(raw.get("url", ""))
            if not url:
                removed += 1
                continue

            canon = _canonical_url(url)
            if canon in seen_urls:
                removed += 1
                continue

            enriched = enrich_evidence_item({**raw, "url": url}, claim)
            snippet = enriched["snippet"]
            if len(snippet) < 25:
                removed += 1
                continue

            tokens = tokenize_keywords(f"{enriched['title']} {snippet}")
            # Drop near-duplicate syndicated snippets
            if any(_jaccard_similarity(tokens, prev) >= 0.78 for prev in seen_token_sets):
                removed += 1
                continue

            seen_urls.add(canon)
            seen_token_sets.append(tokens)
            enriched["is_same_source_domain"] = bool(raw.get("is_same_source_domain", False))
            cleaned.append(enriched)

        # Filter out completely off-topic items when we have relevant alternatives
        relevant = [item for item in cleaned if item["relevance"] >= 0.12]
        selected_pool = relevant if relevant else cleaned
        removed += len(cleaned) - len(selected_pool)

        # Rank by relevance + independent-source preference + domain authority context
        def rank_key(item: dict[str, Any]) -> float:
            indep_bonus = -0.15 if item.get("is_same_source_domain") else 0.10
            cred_bonus = CREDIBILITY_PRIORITY.get(item.get("credibility_tier", "web"), 0.0)
            return float(item.get("relevance", 0.0)) + indep_bonus + cred_bonus

        selected_pool.sort(key=rank_key, reverse=True)
        final_items = selected_pool[:max_items]

        # Assign stable 1-based evidence IDs so downstream agents reference exact retrieved sources
        for idx, item in enumerate(final_items, start=1):
            item["source_id"] = idx

        return {
            "status": "completed",
            "evidence": final_items,
            "removed_count": removed + max(0, len(selected_pool) - len(final_items)),
            "error": "",
        }

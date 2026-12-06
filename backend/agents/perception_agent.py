"""Agent 1 — Perception Agent.

Formulates focused search queries for a factual claim, retrieves independent
supporting and contradicting evidence across live search providers, and returns
raw evidence items with authentic source URLs and metadata.
"""

from __future__ import annotations

import logging
import re
from typing import Any

from backend.services.search_service import SearchService
from backend.utils.validators import extract_domain

logger = logging.getLogger("factsphere")


class PerceptionAgent:
    """Retrieves real external web evidence for a given factual claim."""

    def __init__(self, search_service: SearchService) -> None:
        self.search_service = search_service

    def build_queries(self, claim: str, page_context: str = "") -> list[str]:
        """Generate focused primary and fact-check search queries from a claim."""
        compact = re.sub(r"\s+", " ", (claim or "").strip())
        if not compact:
            return []

        primary = compact[:180]
        queries = [primary]

        # Build a concise keyword-oriented query for longer claims to improve recall
        if len(compact) > 90:
            words = re.findall(r"[A-Za-z0-9][A-Za-z0-9'.-]{2,}", compact)
            short_q = " ".join(words[:14])
            if short_q and short_q.lower() != primary.lower():
                queries.append(short_q)

        # Add a counter-evidence / fact-check probe query when claim is concise enough
        fact_probe = f"{primary[:110]} fact check"
        if len(queries) < 2:
            queries.append(fact_probe)

        return queries[:2]

    def run(
        self,
        claim: str,
        *,
        page_url: str = "",
        page_context: str = "",
        max_per_provider: int = 5,
    ) -> dict[str, Any]:
        """Execute evidence retrieval and return raw items with agent status."""
        queries = self.build_queries(claim, page_context=page_context)
        if not queries:
            return {
                "status": "failed",
                "queries": [],
                "raw_evidence": [],
                "error": "Empty claim provided to Perception Agent.",
            }

        source_domain = extract_domain(page_url) if page_url else ""
        raw_evidence: list[dict[str, Any]] = []

        try:
            for idx, q in enumerate(queries):
                limit = max_per_provider if idx == 0 else max(3, max_per_provider - 2)
                hits = self.search_service.search_all(q, max_per_provider=limit)
                for h in hits:
                    item = dict(h)
                    item["query_used"] = q
                    item["is_same_source_domain"] = bool(
                        source_domain and item.get("domain") == source_domain
                    )
                    raw_evidence.append(item)

            return {
                "status": "completed",
                "queries": queries,
                "raw_evidence": raw_evidence,
                "error": "",
            }
        except Exception as exc:
            logger.error("PerceptionAgent failed: %s", exc)
            return {
                "status": "failed",
                "queries": queries,
                "raw_evidence": raw_evidence,
                "error": str(exc),
            }

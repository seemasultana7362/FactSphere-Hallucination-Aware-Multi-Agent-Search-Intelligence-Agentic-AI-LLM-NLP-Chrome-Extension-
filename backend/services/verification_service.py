"""Verification orchestration service coordinating the 4-agent pipeline."""

from __future__ import annotations

import logging
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from typing import Any, Callable

from backend.agents.cleaning_agent import CleaningAgent
from backend.agents.perception_agent import PerceptionAgent
from backend.agents.reasoning_agent import ReasoningAgent
from backend.agents.verdict_agent import VerdictAgent
from backend.config import GROQ_MODELS, Settings, resolve_model_id
from backend.services.claim_extractor import ClaimExtractor
from backend.services.history_service import HistoryService
from backend.services.search_service import SearchService
from backend.utils.security import sanitize_untrusted_text
from backend.utils.validators import extract_domain, sanitize_reference_url

logger = logging.getLogger("factsphere")

try:
    from groq import Groq
    GROQ_AVAILABLE = True
except ImportError:
    GROQ_AVAILABLE = False


class LLMUnavailableError(RuntimeError):
    """Raised when Groq LLM credentials or client are missing."""


def build_groq_caller(settings: Settings) -> Callable[[str, str, str, bool], str] | None:
    """Create a backend-managed Groq chat completion callable with model fallback."""
    if not GROQ_AVAILABLE or not settings.groq_api_key:
        return None

    def _call(model: str, system_prompt: str, user_prompt: str, as_json: bool = True) -> str:
        client = Groq(api_key=settings.groq_api_key, timeout=settings.llm_timeout_seconds)
        primary = resolve_model_id(model or settings.default_model, fallback=settings.default_model)
        candidates = [primary] + [m for m in GROQ_MODELS if m != primary]
        last_exc: Exception | None = None

        for candidate_model in candidates:
            kwargs: dict[str, Any] = {
                "model": candidate_model,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                "max_tokens": 1400,
                "temperature": 0,
            }
            if as_json:
                kwargs["response_format"] = {"type": "json_object"}
            try:
                resp = client.chat.completions.create(**kwargs)
                content = (resp.choices[0].message.content or "").strip()
                if content:
                    return content
                logger.warning("Groq model '%s' returned empty content; trying fallback model.", candidate_model)
                continue
            except Exception as exc:
                last_exc = exc
                msg = str(exc).lower()
                retryable = any(
                    tok in msg
                    for tok in (
                        "model_not_found",
                        "does not exist",
                        "decommissioned",
                        "404",
                        "429",
                        "rate_limit",
                        "rate limit",
                        "tokens per minute",
                        "json_validate_failed",
                        "502",
                        "503",
                        "overloaded",
                        "timeout",
                    )
                )
                if retryable:
                    logger.warning(
                        "Groq model '%s' hit retryable error (%s); trying fallback model.",
                        candidate_model,
                        type(exc).__name__,
                    )
                    continue
                raise

        if last_exc is not None:
            raise last_exc
        raise LLMUnavailableError("No available Groq model succeeded.")

    return _call


def _iso_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


class VerificationService:
    """Coordinates Claim Extraction + 4-Agent Verification + Optional History Persistence."""

    def __init__(
        self,
        settings: Settings,
        *,
        search_service: SearchService | None = None,
        history_service: HistoryService | None = None,
        llm_call: Callable[[str, str, str, bool], str] | None = None,
    ) -> None:
        self.settings = settings
        self.search_service = search_service or SearchService(settings)
        self.history_service = history_service or HistoryService(
            db_path=settings.resolve_sqlite_path(),
            enabled=settings.history_enabled,
        )
        self.llm_call = llm_call if llm_call is not None else build_groq_caller(settings)

        self.perception = PerceptionAgent(self.search_service)
        self.cleaning = CleaningAgent()
        self.reasoning = ReasoningAgent(settings, llm_call=self.llm_call)
        self.verdict = VerdictAgent(settings, llm_call=self.llm_call)
        self.claim_extractor = ClaimExtractor(settings, llm_call=self.llm_call)

    def verify_claim(
        self,
        claim: str,
        *,
        mode: str = "claim",
        model: str | None = None,
        page_url: str = "",
        page_title: str = "",
        page_context: str = "",
        save_history: bool = True,
    ) -> dict[str, Any]:
        """Run the full 4-agent pipeline on a single factual claim."""
        verification_id = f"fs_{uuid.uuid4().hex[:12]}"
        clean_claim = sanitize_untrusted_text(claim, self.settings.max_claim_chars)
        safe_url = sanitize_reference_url(page_url)
        safe_title = sanitize_untrusted_text(page_title, 240)
        selected_model = model or self.settings.default_model

        # Agent 1: Perception
        p_out = self.perception.run(
            clean_claim,
            page_url=safe_url,
            page_context=page_context,
        )
        # Agent 2: Cleaning
        c_out = self.cleaning.run(clean_claim, p_out.get("raw_evidence") or [])
        cleaned_evidence = c_out.get("evidence") or []

        # Agent 3: Reasoning
        r_out = self.reasoning.run(
            clean_claim,
            cleaned_evidence,
            model=selected_model,
            page_context=page_context,
        )
        # Agent 4: Verdict
        v_out = self.verdict.run(
            clean_claim,
            cleaned_evidence,
            r_out,
            model=selected_model,
        )

        report: dict[str, Any] = {
            "success": True,
            "verification_id": verification_id,
            "mode": mode,
            "claim": clean_claim,
            "verdict": v_out["verdict"],
            "confidence": v_out["confidence"],
            "confidence_note": "Model confidence estimate (0-100), not a statistically calibrated probability.",
            "explanation": v_out["explanation"],
            "supporting_evidence": v_out["supporting_evidence"],
            "contradicting_evidence": v_out["contradicting_evidence"],
            "sources": v_out["sources"],
            "missing_context": r_out.get("missing_context") or [],
            "temporal_notes": r_out.get("temporal_notes") or "",
            "agents": {
                "perception": p_out["status"],
                "cleaning": c_out["status"],
                "reasoning": r_out["status"],
                "verdict": v_out["status"],
            },
            "model": selected_model,
            "page_url": safe_url,
            "page_title": safe_title,
            "page_domain": extract_domain(safe_url),
            "timestamp": _iso_now(),
        }

        if save_history and self.history_service.enabled:
            try:
                self.history_service.save(report)
            except Exception as exc:
                logger.warning("Failed to persist verification history: %s", exc)

        return report

    def verify_selected_text(
        self,
        selected_text: str,
        *,
        page_url: str = "",
        page_title: str = "",
        context: str = "",
        model: str | None = None,
        save_history: bool = True,
    ) -> dict[str, Any]:
        """Verify user-selected text from any accessible webpage."""
        clean_selected = sanitize_untrusted_text(selected_text, self.settings.max_selected_chars)
        return self.verify_claim(
            clean_selected,
            mode="selected",
            model=model,
            page_url=page_url,
            page_title=page_title,
            page_context=context,
            save_history=save_history,
        )

    def verify_page(
        self,
        *,
        title: str,
        url: str,
        content: str,
        meta_description: str = "",
        publication_date: str = "",
        max_claims: int | None = None,
        model: str | None = None,
        save_history: bool = True,
    ) -> dict[str, Any]:
        """Extract checkable claims from webpage text and verify each with the 4-agent pipeline."""
        verification_id = f"fs_page_{uuid.uuid4().hex[:12]}"
        safe_url = sanitize_reference_url(url)
        safe_title = sanitize_untrusted_text(title, 260) or extract_domain(safe_url) or "Webpage"
        selected_model = model or self.settings.default_model
        limit = max(1, min(max_claims or self.settings.max_page_claims, 6))

        combined_text = sanitize_untrusted_text(content, self.settings.max_page_chars)
        claims = self.claim_extractor.extract(
            combined_text,
            title=safe_title,
            max_claims=limit,
            model=selected_model,
        )

        if not claims:
            empty_report = {
                "success": True,
                "verification_id": verification_id,
                "mode": "page",
                "claim": safe_title,
                "verdict": "UNVERIFIED",
                "confidence": 15,
                "confidence_note": "Model confidence estimate (0-100), not a statistically calibrated probability.",
                "explanation": "No standalone verifiable factual claims could be extracted from this page.",
                "supporting_evidence": [],
                "contradicting_evidence": [],
                "sources": [],
                "claims": [],
                "summary_counts": {
                    "SUPPORTED": 0,
                    "CONTRADICTED": 0,
                    "MISLEADING": 0,
                    "MIXED": 0,
                    "UNVERIFIED": 0,
                },
                "agents": {
                    "perception": "skipped",
                    "cleaning": "skipped",
                    "reasoning": "skipped",
                    "verdict": "completed",
                },
                "model": selected_model,
                "page_url": safe_url,
                "page_title": safe_title,
                "page_domain": extract_domain(safe_url),
                "publication_date": sanitize_untrusted_text(publication_date, 80),
                "timestamp": _iso_now(),
            }
            return empty_report

        page_context = f"Title: {safe_title}"
        if publication_date:
            page_context += f" | Published: {sanitize_untrusted_text(publication_date, 80)}"
        if meta_description:
            page_context += f" | Description: {sanitize_untrusted_text(meta_description, 300)}"

        # Verify extracted claims with bounded concurrency (friendly to Render free-tier RAM/CPU)
        def _verify_one(claim_text: str) -> dict[str, Any]:
            return self.verify_claim(
                claim_text,
                mode="page_claim",
                model=selected_model,
                page_url=safe_url,
                page_title=safe_title,
                page_context=page_context,
                save_history=False,
            )

        with ThreadPoolExecutor(max_workers=min(3, len(claims))) as pool:
            claim_reports = list(pool.map(_verify_one, claims))

        counts = {
            "SUPPORTED": 0,
            "CONTRADICTED": 0,
            "MISLEADING": 0,
            "MIXED": 0,
            "UNVERIFIED": 0,
        }
        all_supporting: list[dict[str, Any]] = []
        all_contradicting: list[dict[str, Any]] = []
        unique_sources: dict[str, dict[str, Any]] = {}

        for rep in claim_reports:
            v = rep["verdict"]
            counts[v] = counts.get(v, 0) + 1
            all_supporting.extend(rep.get("supporting_evidence") or [])
            all_contradicting.extend(rep.get("contradicting_evidence") or [])
            for src in rep.get("sources") or []:
                if src.get("url") and src["url"] not in unique_sources:
                    unique_sources[src["url"]] = src

        # Aggregate overall page verdict transparently
        overall_verdict = self._aggregate_page_verdict(counts, len(claim_reports))
        avg_conf = int(
            round(sum(int(r["confidence"]) for r in claim_reports) / len(claim_reports))
        )

        explanation = (
            f"Analyzed {len(claim_reports)} extracted factual claim(s) from \"{safe_title}\": "
            f"{counts['SUPPORTED']} supported, {counts['CONTRADICTED']} contradicted, "
            f"{counts['MISLEADING']} misleading, {counts['MIXED']} mixed, "
            f"{counts['UNVERIFIED']} unverified."
        )

        agent_statuses = {}
        for agent_name in ("perception", "cleaning", "reasoning", "verdict"):
            statuses = {r["agents"].get(agent_name, "completed") for r in claim_reports}
            if "failed" in statuses and len(statuses) == 1:
                agent_statuses[agent_name] = "failed"
            elif "fallback" in statuses:
                agent_statuses[agent_name] = "fallback"
            else:
                agent_statuses[agent_name] = "completed"

        page_report: dict[str, Any] = {
            "success": True,
            "verification_id": verification_id,
            "mode": "page",
            "claim": f"Page verification: {safe_title}",
            "verdict": overall_verdict,
            "confidence": avg_conf,
            "confidence_note": "Model confidence estimate (0-100), not a statistically calibrated probability.",
            "explanation": explanation,
            "supporting_evidence": all_supporting[:12],
            "contradicting_evidence": all_contradicting[:12],
            "sources": list(unique_sources.values())[:15],
            "claims": claim_reports,
            "summary_counts": counts,
            "agents": agent_statuses,
            "model": selected_model,
            "page_url": safe_url,
            "page_title": safe_title,
            "page_domain": extract_domain(safe_url),
            "publication_date": sanitize_untrusted_text(publication_date, 80),
            "timestamp": _iso_now(),
        }

        if save_history and self.history_service.enabled:
            try:
                self.history_service.save(page_report)
            except Exception as exc:
                logger.warning("Failed to persist page verification history: %s", exc)

        return page_report

    @staticmethod
    def _aggregate_page_verdict(counts: dict[str, int], total: int) -> str:
        if total == 0:
            return "UNVERIFIED"
        sup = counts.get("SUPPORTED", 0)
        con = counts.get("CONTRADICTED", 0)
        mis = counts.get("MISLEADING", 0)
        mix = counts.get("MIXED", 0)
        unv = counts.get("UNVERIFIED", 0)

        if unv == total:
            return "UNVERIFIED"
        if con > 0 and sup == 0 and mis == 0 and mix == 0:
            return "CONTRADICTED"
        if mis > 0 and sup == 0 and con == 0:
            return "MISLEADING"
        if sup > 0 and con == 0 and mis == 0 and mix == 0:
            return "SUPPORTED" if sup >= unv else "MIXED"
        return "MIXED"

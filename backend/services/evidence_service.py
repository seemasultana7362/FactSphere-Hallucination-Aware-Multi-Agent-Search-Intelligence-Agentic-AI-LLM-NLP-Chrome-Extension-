"""Source credibility context, text normalization, and relevance scoring."""

from __future__ import annotations

import re
from typing import Any

from backend.utils.validators import extract_domain

STOPWORDS = {
    "a", "an", "the", "is", "are", "was", "were", "be", "been", "being",
    "in", "on", "at", "to", "for", "of", "with", "by", "from", "as", "about",
    "into", "through", "during", "before", "after", "above", "below", "between",
    "and", "or", "but", "if", "then", "than", "that", "this", "these", "those",
    "it", "its", "they", "their", "them", "we", "our", "you", "your", "he",
    "she", "his", "her", "has", "have", "had", "do", "does", "did", "can",
    "could", "will", "would", "should", "may", "might", "not", "no", "so",
}

HIGH_AUTHORITY_DOMAINS = {
    "who.int", "cdc.gov", "nih.gov", "nasa.gov", "noaa.gov", "un.org",
    "worldbank.org", "imf.org", "oecd.org", "europa.eu", "gov.uk",
    "nature.com", "science.org", "thelancet.com", "nejm.org", "bmj.com",
    "pubmed.ncbi.nlm.nih.gov", "ncbi.nlm.nih.gov", "arxiv.org", "ieee.org",
    "acm.org", "reuters.com", "apnews.com", "bbc.com", "bbc.co.uk",
    "npr.org", "pbs.org", "britannica.com", "snopes.com", "factcheck.org",
    "politifact.com", "fullfact.org",
}

ENCYCLOPEDIA_AND_REFERENCE_DOMAINS = {
    "en.wikipedia.org", "wikipedia.org", "wikidata.org", "merriam-webster.com",
    "oxfordreference.com", "stanford.edu", "mit.edu", "harvard.edu",
}

SOCIAL_AND_UGC_DOMAINS = {
    "reddit.com", "x.com", "twitter.com", "facebook.com", "instagram.com",
    "tiktok.com", "quora.com", "medium.com", "youtube.com", "linkedin.com",
    "pinterest.com", "tumblr.com",
}


def assess_source_credibility(url_or_domain: str) -> dict[str, str]:
    """Return transparent heuristic source-type metadata based on domain suffix/category.

    This is explicitly domain-context metadata, not an editorial truth guarantee.
    """
    domain = extract_domain(url_or_domain) if "://" in url_or_domain else url_or_domain.lower().strip()
    if domain.startswith("www."):
        domain = domain[4:]

    if not domain:
        return {"tier": "unknown", "label": "Unknown Domain"}

    if domain in HIGH_AUTHORITY_DOMAINS or domain.endswith((".gov", ".gov.uk", ".edu", ".ac.uk", ".int")):
        return {"tier": "institutional", "label": "Institutional / Research / Wire"}

    if domain in ENCYCLOPEDIA_AND_REFERENCE_DOMAINS or domain.endswith(".wikipedia.org"):
        return {"tier": "reference", "label": "Reference / Encyclopedia"}

    if domain in SOCIAL_AND_UGC_DOMAINS:
        return {"tier": "social", "label": "User-Generated / Social"}

    if domain.endswith(".org"):
        return {"tier": "organization", "label": "Organization (.org)"}

    return {"tier": "web", "label": "General Web Source"}


def tokenize_keywords(text: str) -> set[str]:
    """Extract lowercase meaningful tokens for lexical relevance scoring."""
    tokens = re.findall(r"[a-z0-9]{2,}", (text or "").lower())
    return {t for t in tokens if t not in STOPWORDS}


def compute_relevance_score(claim: str, title: str, snippet: str) -> float:
    """Compute a 0..1 lexical overlap relevance score between claim and evidence."""
    claim_tokens = tokenize_keywords(claim)
    if not claim_tokens:
        return 0.0
    evidence_tokens = tokenize_keywords(f"{title} {snippet}")
    if not evidence_tokens:
        return 0.0
    overlap = claim_tokens & evidence_tokens
    # Boost exact numeric/year matches since dates and stats matter strongly in fact-checking
    claim_nums = {t for t in claim_tokens if any(ch.isdigit() for ch in t)}
    num_bonus = 0.15 if (claim_nums and (claim_nums & evidence_tokens)) else 0.0
    ratio = len(overlap) / max(1, min(len(claim_tokens), 12))
    return round(min(1.0, ratio + num_bonus), 3)


def clean_snippet_text(text: str) -> str:
    """Strip HTML tags, boilerplate fragments, and excess whitespace."""
    if not text:
        return ""
    cleaned = re.sub(r"<[^>]+>", " ", str(text))
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned[:800]


def enrich_evidence_item(item: dict[str, Any], claim: str) -> dict[str, Any]:
    """Attach domain, credibility context, and relevance score while preserving real URL."""
    url = str(item.get("url", "")).strip()
    domain = item.get("domain") or extract_domain(url)
    title = clean_snippet_text(str(item.get("title", "")))[:200]
    snippet = clean_snippet_text(str(item.get("snippet", "")))
    credibility = assess_source_credibility(domain or url)
    relevance = compute_relevance_score(claim, title, snippet)
    return {
        "title": title or domain or "Untitled Source",
        "url": url,
        "domain": domain,
        "provider": str(item.get("provider") or item.get("source") or "Web"),
        "snippet": snippet,
        "credibility_tier": credibility["tier"],
        "credibility_label": credibility["label"],
        "relevance": relevance,
    }

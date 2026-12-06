"""Multi-provider live web evidence retrieval service.

Preserves FactSphere's DuckDuckGo, Wikipedia, Google Custom Search API, and Bing
integrations while adding optional Tavily and Serper providers via environment
variables and concurrent execution with strict timeouts.
"""

from __future__ import annotations

import logging
import urllib.parse
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Any

import requests
from bs4 import BeautifulSoup

from backend.config import Settings
from backend.utils.validators import extract_domain, sanitize_reference_url

logger = logging.getLogger("factsphere")

# DuckDuckGo (free, no API key)
DDG_AVAILABLE = False
try:
    from ddgs import DDGS
    DDG_AVAILABLE = True
except ImportError:
    try:
        from duckduckgo_search import DDGS
        DDG_AVAILABLE = True
    except ImportError:
        DDG_AVAILABLE = False

# Wikipedia (free, reliable English summaries)
try:
    import wikipediaapi
    WIKI_AVAILABLE = True
except ImportError:
    WIKI_AVAILABLE = False

DEFAULT_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "en-US,en;q=0.9",
}


class SearchService:
    """Retrieves real external web evidence across multiple search providers."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    def search_duckduckgo(self, query: str, max_results: int = 6) -> list[dict[str, Any]]:
        results: list[dict[str, Any]] = []
        if not DDG_AVAILABLE or not query.strip():
            return results
        try:
            ddgs = DDGS()
            for r in ddgs.text(query, region="en-us", max_results=max_results):
                url = sanitize_reference_url(r.get("href", "") or r.get("url", ""))
                title = str(r.get("title", "")).strip()
                snippet = str(r.get("body", "") or r.get("snippet", "")).strip()
                if url and title and snippet:
                    results.append(
                        {
                            "provider": "DuckDuckGo",
                            "source": "DuckDuckGo",
                            "title": title,
                            "url": url,
                            "domain": extract_domain(url),
                            "snippet": snippet,
                        }
                    )
        except Exception as exc:
            logger.warning("DuckDuckGo search error: %s", exc)
        return results

    def search_wikipedia(self, query: str, max_results: int = 3) -> list[dict[str, Any]]:
        results: list[dict[str, Any]] = []
        if not query.strip():
            return results
        try:
            search_url = (
                "https://en.wikipedia.org/w/api.php"
                f"?action=query&list=search&srsearch={urllib.parse.quote(query)}"
                "&utf8=&format=json"
            )
            resp = requests.get(
                search_url,
                headers={"User-Agent": "FactSphere/2.0 (https://github.com/seemasultana7362)"},
                timeout=self.settings.search_timeout_seconds,
            )
            resp.raise_for_status()
            hits = resp.json().get("query", {}).get("search", [])

            wiki = (
                wikipediaapi.Wikipedia(user_agent="FactSphere/2.0", language="en")
                if WIKI_AVAILABLE
                else None
            )

            for hit in hits[:max_results]:
                title = str(hit.get("title", "")).strip()
                if not title:
                    continue
                summary = ""
                full_url = f"https://en.wikipedia.org/wiki/{urllib.parse.quote(title.replace(' ', '_'))}"
                if wiki is not None:
                    page = wiki.page(title)
                    if page.exists():
                        summary = (page.summary or "")[:700].strip()
                        full_url = page.fullurl or full_url
                if not summary:
                    raw_snip = str(hit.get("snippet", ""))
                    summary = BeautifulSoup(raw_snip, "html.parser").get_text(" ", strip=True)
                url = sanitize_reference_url(full_url)
                if url and summary:
                    results.append(
                        {
                            "provider": "Wikipedia",
                            "source": "Wikipedia",
                            "title": title,
                            "url": url,
                            "domain": extract_domain(url),
                            "snippet": summary,
                        }
                    )
        except Exception as exc:
            logger.warning("Wikipedia search error: %s", exc)
        return results

    def search_google(
        self,
        query: str,
        api_key: str = "",
        cx: str = "",
        max_results: int = 5,
    ) -> list[dict[str, Any]]:
        """Query Google Programmable Search JSON API when credentials are configured."""
        results: list[dict[str, Any]] = []
        key = (api_key or self.settings.google_api_key).strip()
        engine_cx = (cx or self.settings.google_cx).strip()
        if not key or not engine_cx or not query.strip():
            return results
        try:
            resp = requests.get(
                "https://www.googleapis.com/customsearch/v1",
                params={"key": key, "cx": engine_cx, "q": query, "num": min(max_results, 10)},
                timeout=self.settings.search_timeout_seconds,
            )
            resp.raise_for_status()
            for item in resp.json().get("items", []):
                url = sanitize_reference_url(item.get("link", ""))
                title = str(item.get("title", "")).strip()
                snippet = str(item.get("snippet", "")).strip()
                if url and title and snippet:
                    results.append(
                        {
                            "provider": "Google",
                            "source": "Google",
                            "title": title,
                            "url": url,
                            "domain": extract_domain(url),
                            "snippet": snippet,
                        }
                    )
        except Exception as exc:
            logger.warning("Google Custom Search API error: %s", exc)
        return results

    def search_tavily(self, query: str, max_results: int = 5) -> list[dict[str, Any]]:
        """Optional Tavily Search API integration when TAVILY_API_KEY is set."""
        results: list[dict[str, Any]] = []
        key = self.settings.tavily_api_key
        if not key or not query.strip():
            return results
        try:
            resp = requests.post(
                "https://api.tavily.com/search",
                json={
                    "api_key": key,
                    "query": query,
                    "search_depth": "basic",
                    "max_results": max_results,
                },
                timeout=self.settings.search_timeout_seconds,
            )
            resp.raise_for_status()
            for item in resp.json().get("results", []):
                url = sanitize_reference_url(item.get("url", ""))
                title = str(item.get("title", "")).strip()
                snippet = str(item.get("content", "")).strip()[:700]
                if url and title and snippet:
                    results.append(
                        {
                            "provider": "Tavily",
                            "source": "Tavily",
                            "title": title,
                            "url": url,
                            "domain": extract_domain(url),
                            "snippet": snippet,
                        }
                    )
        except Exception as exc:
            logger.warning("Tavily search error: %s", exc)
        return results

    def search_serper(self, query: str, max_results: int = 5) -> list[dict[str, Any]]:
        """Optional Serper.dev Google Search API integration when SERPER_API_KEY is set."""
        results: list[dict[str, Any]] = []
        key = self.settings.serper_api_key
        if not key or not query.strip():
            return results
        try:
            resp = requests.post(
                "https://google.serper.dev/search",
                headers={"X-API-KEY": key, "Content-Type": "application/json"},
                json={"q": query, "num": max_results},
                timeout=self.settings.search_timeout_seconds,
            )
            resp.raise_for_status()
            for item in resp.json().get("organic", []):
                url = sanitize_reference_url(item.get("link", ""))
                title = str(item.get("title", "")).strip()
                snippet = str(item.get("snippet", "")).strip()
                if url and title and snippet:
                    results.append(
                        {
                            "provider": "Serper",
                            "source": "Serper",
                            "title": title,
                            "url": url,
                            "domain": extract_domain(url),
                            "snippet": snippet,
                        }
                    )
        except Exception as exc:
            logger.warning("Serper search error: %s", exc)
        return results

    def search_bing(self, query: str, max_results: int = 5) -> list[dict[str, Any]]:
        """Fallback Bing HTML search snippet extraction."""
        results: list[dict[str, Any]] = []
        if not query.strip():
            return results
        try:
            url = f"https://www.bing.com/search?q={urllib.parse.quote(query)}&setlang=en"
            resp = requests.get(
                url, headers=DEFAULT_HEADERS, timeout=self.settings.search_timeout_seconds
            )
            if resp.status_code != 200:
                return results
            soup = BeautifulSoup(resp.text, "html.parser")
            candidates = (
                soup.select("li.b_algo")
                or soup.select("div.b_algo")
                or soup.select(".b_results .b_algo")
            )
            for item in candidates:
                title_el = item.select_one("h2 a") or item.select_one("a[href]")
                snippet_el = (
                    item.select_one(".b_caption p")
                    or item.select_one(".b_algoSlug")
                    or item.select_one(".b_snippet")
                    or item.select_one("p")
                )
                title = title_el.get_text(" ", strip=True) if title_el else ""
                href = sanitize_reference_url(title_el.get("href", "") if title_el else "")
                snippet = snippet_el.get_text(" ", strip=True) if snippet_el else ""
                if href and title and len(snippet) > 20:
                    results.append(
                        {
                            "provider": "Bing",
                            "source": "Bing",
                            "title": title,
                            "url": href,
                            "domain": extract_domain(href),
                            "snippet": snippet,
                        }
                    )
                if len(results) >= max_results:
                    break
        except Exception as exc:
            logger.warning("Bing search error: %s", exc)
        return results

    def search_all(
        self,
        query: str,
        *,
        max_per_provider: int = 5,
        google_api_key: str = "",
        google_cx: str = "",
    ) -> list[dict[str, Any]]:
        """Run all enabled search providers concurrently and aggregate real evidence."""
        tasks = [
            ("DuckDuckGo", lambda: self.search_duckduckgo(query, max_results=max_per_provider)),
            ("Wikipedia", lambda: self.search_wikipedia(query, max_results=3)),
            ("Bing", lambda: self.search_bing(query, max_results=max_per_provider)),
        ]
        if (google_api_key or self.settings.google_api_key) and (google_cx or self.settings.google_cx):
            tasks.append(
                (
                    "Google",
                    lambda: self.search_google(
                        query, api_key=google_api_key, cx=google_cx, max_results=max_per_provider
                    ),
                )
            )
        if self.settings.tavily_api_key:
            tasks.append(("Tavily", lambda: self.search_tavily(query, max_results=max_per_provider)))
        if self.settings.serper_api_key:
            tasks.append(("Serper", lambda: self.search_serper(query, max_results=max_per_provider)))

        aggregated: list[dict[str, Any]] = []
        with ThreadPoolExecutor(max_workers=min(6, len(tasks))) as pool:
            future_map = {pool.submit(fn): name for name, fn in tasks}
            for future in as_completed(future_map):
                try:
                    items = future.result()
                    if items:
                        aggregated.extend(items)
                except Exception as exc:
                    logger.warning("Provider %s failed: %s", future_map[future], exc)
        return aggregated

"""Fallback-chain content extraction provider.

Config keys this provider responds to::

    web:
      extract_backend: "markdown-chain"

Behavior: try markdown.new first, then retry failed/empty pages with Jina Reader.
"""

from __future__ import annotations

from typing import Any, Dict, List

from agent.web_search_provider import WebSearchProvider
from .jina import JinaReaderWebProvider
from .markdown_new import MarkdownNewWebProvider


_MIN_USEFUL_CHARS = 80


def _needs_fallback(result: Dict[str, Any]) -> bool:
    if result.get("error"):
        return True
    content = (result.get("content") or result.get("raw_content") or "").strip()
    return len(content) < _MIN_USEFUL_CHARS


class MarkdownChainWebProvider(WebSearchProvider):
    """Extract-only provider: markdown.new first, Jina Reader fallback."""

    def __init__(self) -> None:
        self._primary = MarkdownNewWebProvider()
        self._fallback = JinaReaderWebProvider()

    @property
    def name(self) -> str:
        return "markdown-chain"

    @property
    def display_name(self) -> str:
        return "markdown.new + Jina fallback"

    def is_available(self) -> bool:
        return self._primary.is_available() or self._fallback.is_available()

    def supports_search(self) -> bool:
        return False

    def supports_extract(self) -> bool:
        return True

    def extract(self, urls: List[str], **kwargs: Any) -> List[Dict[str, Any]]:
        primary_results = self._primary.extract(urls, **kwargs)
        final_results: List[Dict[str, Any]] = list(primary_results)

        fallback_positions = [i for i, r in enumerate(primary_results) if _needs_fallback(r)]
        if not fallback_positions:
            for result in final_results:
                result.setdefault("metadata", {})["fallbackUsed"] = False
            return final_results

        fallback_urls = [urls[i] for i in fallback_positions]
        fallback_results = self._fallback.extract(fallback_urls, **kwargs)

        for position, fallback_result in zip(fallback_positions, fallback_results):
            primary_result = final_results[position]
            if _needs_fallback(fallback_result):
                primary_result.setdefault("metadata", {})["fallbackAttempted"] = "jina"
                primary_result.setdefault("metadata", {})["fallbackUsed"] = False
                primary_result.setdefault("metadata", {})["primaryError"] = primary_result.get("error")
                continue

            fallback_result.setdefault("metadata", {})["primaryProvider"] = "markdown-new"
            fallback_result.setdefault("metadata", {})["fallbackUsed"] = True
            fallback_result.setdefault("metadata", {})["fallbackReason"] = (
                primary_result.get("error") or "empty_or_too_short_content"
            )
            final_results[position] = fallback_result

        return final_results

    def get_setup_schema(self) -> Dict[str, Any]:
        return {
            "name": "markdown.new + Jina fallback",
            "badge": "free",
            "tag": "Extract URLs with markdown.new first; automatically retries failures/empty pages via Jina Reader.",
            "env_vars": [],
        }

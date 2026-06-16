"""markdown.new content extraction provider.

Config keys this provider responds to::

    web:
      extract_backend: "markdown-new"

Optional env vars::

    MARKDOWN_NEW_BASE_URL=https://markdown.new
    MARKDOWN_NEW_METHOD=auto|ai|browser
    MARKDOWN_NEW_RETAIN_IMAGES=true|false
"""

from __future__ import annotations

import logging
import os
import re
from typing import Any, Dict, List
from urllib.parse import urlencode, urlparse

from agent.web_search_provider import WebSearchProvider

logger = logging.getLogger(__name__)

_BASE_URL = os.getenv("MARKDOWN_NEW_BASE_URL", "https://markdown.new").rstrip("/")


def _extract_title(markdown: str) -> str:
    match = re.search(r"^Title:\s*(.+?)\s*$", markdown, flags=re.MULTILINE)
    if match:
        return match.group(1).strip()
    for line in markdown.splitlines():
        stripped = line.strip()
        if stripped.startswith("#"):
            return stripped.lstrip("#").strip()
    return ""


def _strip_preamble(markdown: str) -> str:
    marker = "Markdown Content:"
    if marker in markdown:
        return markdown.split(marker, 1)[1].strip()
    return markdown.strip()


# markdown.new occasionally emits enormous runs of separator characters when a
# page's layout relies on HTML tables / rules — e.g. old table-based sites
# (paulgraham.com) come back with tens of thousands of '-' chars, which can be
# half the output. Collapse any run of 4+ identical rule chars down to a
# standard 3-char rule, and squeeze runs of blank lines, so we never hand back
# pages that are mostly filler. Valid markdown (`---` hr, `| --- |` table
# separators) is preserved untouched.
_RUNAWAY_RULE_RE = re.compile(r"([-=_~*])\1{3,}")
_EXTRA_BLANKLINES_RE = re.compile(r"\n{3,}")


def _normalize_markdown(markdown: str) -> str:
    cleaned = _RUNAWAY_RULE_RE.sub(lambda m: m.group(1) * 3, markdown)
    cleaned = _EXTRA_BLANKLINES_RE.sub("\n\n", cleaned)
    return cleaned


def _markdown_new_url(url: str) -> str:
    target = f"{_BASE_URL}/{url}"
    params: Dict[str, str] = {}
    method = os.getenv("MARKDOWN_NEW_METHOD", "").strip().lower()
    if method in {"auto", "ai", "browser"}:
        params["method"] = method
    retain_images = os.getenv("MARKDOWN_NEW_RETAIN_IMAGES", "").strip().lower()
    if retain_images in {"true", "false"}:
        params["retain_images"] = retain_images
    if params:
        target = f"{target}?{urlencode(params)}"
    return target


class MarkdownNewWebProvider(WebSearchProvider):
    """Extract-only provider backed by markdown.new."""

    @property
    def name(self) -> str:
        return "markdown-new"

    @property
    def display_name(self) -> str:
        return "markdown.new"

    def is_available(self) -> bool:
        return True

    def supports_search(self) -> bool:
        return False

    def supports_extract(self) -> bool:
        return True

    def extract(self, urls: List[str], **kwargs: Any) -> List[Dict[str, Any]]:
        import httpx

        headers = {
            "Accept": "text/markdown, text/plain;q=0.9, */*;q=0.8",
            "User-Agent": "Hermes-Agent/1.0 (+https://github.com/NousResearch/hermes-agent)",
        }
        timeout = httpx.Timeout(60.0, connect=15.0)
        results: List[Dict[str, Any]] = []
        with httpx.Client(timeout=timeout, follow_redirects=True, http2=True) as client:
            for url in urls:
                parsed = urlparse(url)
                if parsed.scheme not in {"http", "https"}:
                    results.append(
                        {
                            "url": url,
                            "title": "",
                            "content": "",
                            "raw_content": "",
                            "error": "markdown.new only supports http(s) URLs",
                            "metadata": {"sourceURL": url},
                        }
                    )
                    continue

                reader = _markdown_new_url(url)
                try:
                    response = client.get(reader, headers=headers)
                    response.raise_for_status()
                    raw = response.text or ""
                    content = _normalize_markdown(_strip_preamble(raw))
                    title = _extract_title(raw)
                    results.append(
                        {
                            "url": url,
                            "title": title,
                            "content": content,
                            "raw_content": content,
                            "metadata": {
                                "sourceURL": url,
                                "readerURL": reader,
                                "title": title,
                                "provider": "markdown-new",
                                "markdownTokens": response.headers.get("x-markdown-tokens"),
                                "rateLimitRemaining": response.headers.get("x-rate-limit-remaining"),
                            },
                        }
                    )
                except httpx.HTTPStatusError as exc:
                    logger.warning("markdown.new HTTP error for %s: %s", url, exc)
                    results.append(
                        {
                            "url": url,
                            "title": "",
                            "content": "",
                            "raw_content": "",
                            "error": f"markdown.new returned HTTP {exc.response.status_code}: {exc.response.text[:200]}",
                            "metadata": {"sourceURL": url, "readerURL": reader, "provider": "markdown-new"},
                        }
                    )
                except Exception as exc:  # noqa: BLE001
                    logger.warning("markdown.new extract error for %s: %s", url, exc)
                    results.append(
                        {
                            "url": url,
                            "title": "",
                            "content": "",
                            "raw_content": "",
                            "error": f"markdown.new extract failed: {exc}",
                            "metadata": {"sourceURL": url, "readerURL": reader, "provider": "markdown-new"},
                        }
                    )
        return results

    def get_setup_schema(self) -> Dict[str, Any]:
        return {
            "name": "markdown.new",
            "badge": "free",
            "tag": "Extract/read URLs as clean markdown via markdown.new; no API key required.",
            "env_vars": [],
        }

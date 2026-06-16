"""Jina Reader content extraction provider.

Config keys this provider responds to::

    web:
      extract_backend: "jina"

Optional env var::

    JINA_API_KEY=...  # optional, for higher hosted Reader API limits
"""

from __future__ import annotations

import logging
import os
import re
import shutil
import subprocess
from typing import Any, Dict, List
from urllib.parse import urlparse

from agent.web_search_provider import WebSearchProvider

logger = logging.getLogger(__name__)

_READER_BASE = os.getenv("JINA_READER_BASE_URL", "https://r.jina.ai").rstrip("/")


def _is_plaintext_endpoint(base_url: str) -> bool:
    """Detect plaintext http:// endpoints that need curl --http2-prior-knowledge.

    httpx with http2=True only works over TLS (ALPN). For self-hosted Jina
    Reader (which speaks HTTP/2 over plaintext h2c), we need curl's
    --http2-prior-knowledge flag, since httpx/httpcore do not support
    HTTP/2 prior knowledge for plaintext h2c.
    """
    return base_url.startswith("http://")


def _reader_url(url: str) -> str:
    """Return the r.jina.ai reader URL for a normal http(s) URL."""
    return f"{_READER_BASE}/{url}"


def _extract_title(markdown: str) -> str:
    """Best-effort title extraction from Jina Reader's markdown wrapper."""
    match = re.search(r"^Title:\s*(.+?)\s*$", markdown, flags=re.MULTILINE)
    if match:
        return match.group(1).strip()
    for line in markdown.splitlines():
        stripped = line.strip()
        if stripped.startswith("#"):
            return stripped.lstrip("#").strip()
    return ""


def _strip_reader_preamble(markdown: str) -> str:
    """Keep the useful markdown while dropping Jina's small metadata preamble."""
    marker = "Markdown Content:"
    if marker in markdown:
        return markdown.split(marker, 1)[1].strip()
    return markdown.strip()


class JinaReaderWebProvider(WebSearchProvider):
    """Extract-only provider backed by Jina Reader."""

    @property
    def name(self) -> str:
        return "jina"

    @property
    def display_name(self) -> str:
        return "Jina Reader"

    def is_available(self) -> bool:
        # Basic Reader API usage is public/no-key. Keep this always available
        # so explicit `web.extract_backend: jina` works without env setup.
        return True

    def supports_search(self) -> bool:
        return False

    def supports_extract(self) -> bool:
        return True

    def extract(self, urls: List[str], **kwargs: Any) -> List[Dict[str, Any]]:
        """Extract markdown content for one or more URLs via Jina Reader.

        For plaintext http:// endpoints (self-hosted Jina OSS), uses
        curl --http2-prior-knowledge since httpx cannot speak h2c prior
        knowledge. For https:// endpoints, uses httpx with http2=True.
        """
        headers = {
            "Accept": "text/plain, text/markdown;q=0.9, */*;q=0.8",
            "User-Agent": "Hermes-Agent/1.0 (+https://github.com/NousResearch/hermes-agent)",
        }
        api_key = os.getenv("JINA_API_KEY", "").strip()
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"

        results: List[Dict[str, Any]] = []

        if _is_plaintext_endpoint(_READER_BASE):
            # Self-hosted Jina: httpx cannot do h2c prior knowledge.
            # Use curl --http2-prior-knowledge which can.
            curl_bin = shutil.which("curl")
            if not curl_bin:
                results.append(
                    {
                        "url": urls[0] if urls else "",
                        "title": "",
                        "content": "",
                        "raw_content": "",
                        "error": "curl not found in PATH; required for plaintext Jina endpoint",
                        "metadata": {"provider": "jina"},
                    }
                )
                return results

            for url in urls:
                parsed = urlparse(url)
                if parsed.scheme not in {"http", "https"}:
                    results.append(
                        {
                            "url": url,
                            "title": "",
                            "content": "",
                            "raw_content": "",
                            "error": "Jina Reader only supports http(s) URLs",
                            "metadata": {"sourceURL": url},
                        }
                    )
                    continue

                reader = _reader_url(url)
                cmd = [
                    curl_bin,
                    "--http2-prior-knowledge",
                    "--silent",
                    "--show-error",
                    "--max-time", "60",
                    "--connect-timeout", "15",
                    "-H", f"Accept: {headers['Accept']}",
                    "-H", f"User-Agent: {headers['User-Agent']}",
                ]
                if api_key:
                    cmd.extend(["-H", f"Authorization: Bearer {api_key}"])
                cmd.append(reader)

                try:
                    proc = subprocess.run(
                        cmd,
                        capture_output=True,
                        text=True,
                        timeout=60,
                    )
                    if proc.returncode != 0:
                        raise RuntimeError(
                            f"curl exit {proc.returncode}: {proc.stderr.strip()[:200]}"
                        )
                    raw = proc.stdout or ""
                    content = _strip_reader_preamble(raw)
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
                                "provider": "jina",
                            },
                        }
                    )
                except Exception as exc:
                    logger.warning(
                        "Jina Reader extract error for %s: %s", url, exc
                    )
                    results.append(
                        {
                            "url": url,
                            "title": "",
                            "content": "",
                            "raw_content": "",
                            "error": f"Jina Reader extract failed: {exc}",
                            "metadata": {"sourceURL": url, "provider": "jina"},
                        }
                    )
            return results

        # Hosted Jina (https://): httpx with http2=True works fine (TLS + ALPN).
        import httpx

        timeout = httpx.Timeout(60.0, connect=15.0)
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
                            "error": "Jina Reader only supports http(s) URLs",
                            "metadata": {"sourceURL": url},
                        }
                    )
                    continue

                try:
                    reader = _reader_url(url)
                    response = client.get(reader, headers=headers)
                    response.raise_for_status()
                    raw = response.text or ""
                    content = _strip_reader_preamble(raw)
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
                                "provider": "jina",
                            },
                        }
                    )
                except httpx.HTTPStatusError as exc:
                    logger.warning("Jina Reader HTTP error for %s: %s", url, exc)
                    results.append(
                        {
                            "url": url,
                            "title": "",
                            "content": "",
                            "raw_content": "",
                            "error": f"Jina Reader returned HTTP {exc.response.status_code}",
                            "metadata": {"sourceURL": url, "provider": "jina"},
                        }
                    )
                except Exception as exc:  # noqa: BLE001
                    logger.warning("Jina Reader extract error for %s: %s", url, exc)
                    results.append(
                        {
                            "url": url,
                            "title": "",
                            "content": "",
                            "raw_content": "",
                            "error": f"Jina Reader extract failed: {exc}",
                            "metadata": {"sourceURL": url, "provider": "jina"},
                        }
                    )
        return results

    def get_setup_schema(self) -> Dict[str, Any]:
        return {
            "name": "Jina Reader",
            "badge": "free",
            "tag": "Extract/read URLs as clean markdown via r.jina.ai; optional JINA_API_KEY for higher limits.",
            "env_vars": [
                {
                    "key": "JINA_API_KEY",
                    "prompt": "Jina API key (optional)",
                    "url": "https://jina.ai/reader/",
                    "optional": True,
                },
            ],
        }

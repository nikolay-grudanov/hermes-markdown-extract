"""Hermes markdown extraction web providers.

Registers three extract-only web providers:
- markdown-new: https://markdown.new/<url>
- jina: https://r.jina.ai/<url>
- markdown-chain: markdown.new first, Jina fallback
"""

from __future__ import annotations

from .providers.jina import JinaReaderWebProvider
from .providers.markdown_chain import MarkdownChainWebProvider
from .providers.markdown_new import MarkdownNewWebProvider


def register(ctx) -> None:
    """Register all markdown extraction providers with Hermes."""
    ctx.register_web_search_provider(MarkdownNewWebProvider())
    ctx.register_web_search_provider(JinaReaderWebProvider())
    ctx.register_web_search_provider(MarkdownChainWebProvider())

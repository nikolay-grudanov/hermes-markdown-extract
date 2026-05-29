# hermes-markdown-extract

Free/no-key web extraction providers for [Hermes Agent](https://github.com/NousResearch/hermes-agent):

- `markdown-new` — extracts pages through `https://markdown.new/<url>`
- `jina` — extracts pages/PDFs through Jina Reader `https://r.jina.ai/<url>`
- `markdown-chain` — tries `markdown-new` first, then retries failures/empty pages with `jina`

`markdown-new` output is normalized: runaway separator runs (some table-layout pages — e.g. paulgraham.com — come back from markdown.new as tens of thousands of `-` characters, half the payload) are collapsed to a standard rule, so you never ingest pages that are mostly filler.

These providers return clean markdown and are meant to be read directly. Disable Hermes's built-in extract summarizer so "read a page" returns the raw markdown instead of a slow second LLM pass — see [Disabling the extract summarizer](#disabling-the-extract-summarizer).

## Install

```bash
hermes plugins install what-name/hermes-markdown-extract --enable
hermes config set web.extract_backend markdown-chain
hermes gateway restart
```

If your Hermes version still has the legacy web backend pre-selector, you may need the upstream fix that routes `web.extract_backend` directly through the web provider registry. Symptom: Hermes ignores `markdown-chain` and falls back to Firecrawl/another built-in backend.

## Optional environment variables

```env
# markdown.new options
MARKDOWN_NEW_BASE_URL=https://markdown.new
MARKDOWN_NEW_METHOD=auto       # auto|ai|browser
MARKDOWN_NEW_RETAIN_IMAGES=false

# Jina Reader options
JINA_API_KEY=                  # optional, higher hosted Reader limits
JINA_READER_BASE_URL=https://r.jina.ai
```

## Recommended Hermes config

Keep search and extraction separate:

```yaml
web:
  search_backend: brave-free
  extract_backend: markdown-chain
```

`markdown-chain` is extract-only. It does not provide search.

## Disabling the extract summarizer

Hermes's `web_extract` tool runs a second LLM pass that summarizes any page over ~5000 chars down to a ~5000-char summary. For these providers that's redundant (the output is already clean markdown), lossy, and slow. Turn it off — no code changes — by pointing the `web_extract` auxiliary task at no provider:

```yaml
auxiliary:
  web_extract:
    provider: none
```

With this set, `web_extract` returns the raw extracted markdown directly. The tool still caps output at ~100k chars, so even very large pages stay bounded.

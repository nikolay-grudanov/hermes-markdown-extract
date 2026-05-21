# hermes-markdown-extract

Free/no-key web extraction providers for [Hermes Agent](https://github.com/NousResearch/hermes-agent):

- `markdown-new` — extracts pages through `https://markdown.new/<url>`
- `jina` — extracts pages/PDFs through Jina Reader `https://r.jina.ai/<url>`
- `markdown-chain` — tries `markdown-new` first, then retries failures/empty pages with `jina`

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

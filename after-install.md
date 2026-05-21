## Hermes markdown extraction installed

Enable the fallback chain:

```bash
hermes config set web.extract_backend markdown-chain
hermes gateway restart
```

Optional: set `JINA_API_KEY` for higher Jina Reader limits.

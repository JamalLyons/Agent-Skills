# Per-entry TTL (settled)

- `LruCache.set` takes an optional `ttl_seconds`. When omitted, the entry never expires, as today.
- `ttl_seconds=0` means "do not store". Negative values raise `ValueError`.
- `get` returns `None` for an expired entry and removes it.
- A TTL applies to that entry only and is replaced by the next `set` for the same key.
- The in-process cache stays; see ADR-0001.

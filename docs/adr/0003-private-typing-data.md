# 0003. Keep typing data readable by its owner only

Status: accepted

## Decision

Everything the reader writes uses 0700 folders and 0600 files, whatever the session umask is. Typing history is private data.

## Notes moved from the code

### `scripts/wpm-reader.py`

```text
Everything this writes is owner-only (0700 folders, 0600 files),
whatever the session's umask.
```

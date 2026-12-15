# 0003. Keep typing data readable by its owner only

Status: accepted

## Decision

Everything the reader writes uses 0700 folders and 0600 files, whatever the session umask is. Typing history is private data.

Pause stays on until the owner resumes it, through reader crashes, shell restarts and reboots, so a restart never resumes counting by itself. The reader keeps a `paused` file in its state folder while paused and reads it before the first key. Every way to pause (popup, IPC, SIGUSR1) goes through one function that writes or removes it. Only a file that is clearly absent means running; a file that cannot be read means paused.

## Notes moved from the code

### `scripts/wpm-reader.py`

```text
Everything this writes is owner-only (0700 folders, 0600 files),
whatever the session's umask.
```

```text
load_paused(): paused while the file exists. Anything but a clear 'not there' counts
as paused, so a broken state folder never resumes counting by itself.
```

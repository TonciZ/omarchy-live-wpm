# 0003. Keep typing data readable by its owner only

Status: accepted

## Decision

Everything the reader writes uses 0700 folders and 0600 files, whatever the session umask is. Typing history is private data.

Pause stays on until the owner resumes it, through reader crashes, shell restarts and reboots, so a restart never resumes counting by itself. Every way to pause (popup, IPC, SIGUSR1) goes through one function.

A failed write must never turn counting back on. The state folder holds a `counting` file while counting is allowed. Pausing removes it, which works on a full disk, and also writes a `paused` file, which wins over `counting` and is what versions before 1.2.2 read. Either step alone saves the pause. No `counting` file in an existing state folder means paused; only a missing folder is a first start. What is on disk is read back after every change. If it does not match, the widget turns red and says so, and the reader tries again every 3 seconds. At a start the reader rewrites `counting` first; if that fails, an earlier pause could be missing from disk too, so it starts paused and the owner resumes.

A failed write does not stop the reader either, since the restart after a crash is where an unsaved pause would be lost. Typing that could not be saved stays in memory, per day, and is tried again at the next save.

## Notes moved from the code

### `scripts/wpm-reader.py`

```text
Everything this writes is owner-only (0700 folders, 0600 files),
whatever the session's umask.
```

```text
load_paused(): paused unless `counting` exists, `paused` is clearly absent, or there
is no state folder yet. Anything but a clear 'not there' counts as paused.
save_pause(): reads the disk back, so pause_saved says what a restart would do.
```

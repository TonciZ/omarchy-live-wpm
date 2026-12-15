# 0004. Run one reader per shell and keep the display steady

Status: accepted

## Decision

One reader process serves every bar, and it repeats unchanged output every 10 s so the widget knows it is alive. The shell has no green, so the widget reads it from the theme file. Leading spaces in the bar label reserve room for the activity dot. The report keeps its selected period in the URL hash so the 60 s refresh does not lose it. The widget treats 25 s without a line (the heartbeat is 10 s) as a stopped reader, clears the stale numbers and shows the reader's last stderr line. The shell SIGKILLs the reader when it restarts, so the reader also saves typing about 5 s after it stops, at most once every 10 s, besides the regular save every 60 s.

## Notes moved from the code

### `Panel.qml`

```text
The shell has no green; read the theme's own from colors.toml.
```

```text
Leading spaces reserve room for the activity dot, so the number never shifts.
```

### `Service.qml`

```text
Owns the single wpm-reader.py process (one per shell, not per bar) and
exposes its once-a-second stats to the bar widget. All math and history
live in the reader; this file only relays commands to its stdin.
```

### `report/template.html`

```text
The period lives in the URL hash so the 60 s refresh keeps it.
```

### `scripts/wpm-reader.py`

```text
Idle output repeats itself: print only on change, plus a heartbeat
every 10 s so a consumer can tell the reader is alive.
```

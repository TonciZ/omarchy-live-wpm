# 0004. Run one reader per shell and keep the display steady

Status: accepted

## Decision

One reader process serves every bar, and it repeats unchanged output every 10 s so the widget knows it is alive. The shell has no green, so the widget reads it from the theme file. Leading spaces in the bar label reserve room for the activity dot. The report keeps its selected period in the URL hash so the 60 s refresh does not lose it. The widget treats 25 s without a line (the heartbeat is 10 s) as a stopped reader, clears the stale numbers and shows the reader's last stderr line. The shell SIGKILLs the reader when it restarts, so the reader also saves typing about 5 s after it stops, at most once every 10 s, besides the regular save every 60 s. A right-click on the bar label pauses or resumes and a middle-click opens the history page, as stock bar widgets give the other buttons a quick action. While the reader is stopped, every button opens the popup instead, so the error stays in sight and no command is sent to a reader that cannot take it.

## Notes moved from the code

### `Panel.qml`

```text
The shell has no green; read the theme's own from colors.toml.
```

```text
Leading spaces reserve room for the activity dot, so the number never shifts.
```

```text
A theme switch replaces the theme folder, which ends a watch on colors.toml,
but rewrites theme.generation in place.
```

```text
The app id keeps its own case; a title match names no app (the title is never sent).
```

### `Service.qml`

```text
Owns the single wpm-reader.py process (one per shell, not per bar) and
exposes its once-a-second stats to the bar widget. All math and history
live in the reader; this file only relays commands to its stdin.
```

```text
The reader repeats its line at least every 10 s; 25 s of silence means it hung.
Only the display gives up: the reader is left running.
```

### `report/template.html`

```text
The period lives in the URL hash so the 60 s refresh keeps it.
```

```text
Days, weeks and months: show every one in range, so idle periods read as gaps.
```

The WPM and peak charts are lines on an axis that fits the values, not bars from zero. Daily speed
moves by a few WPM, which looks like a row of equal bars from zero, so the zoomed axis shows the
change and the page says that it does not start at zero. The 7-day average is the sum of characters
over the sum of typing time for the day and the six calendar days before it, never an average of
daily averages, and days without typing add nothing. `NOTES` lists days where the counting rule
changed: each gets a dashed mark in the daily and weekly view, and the 7-day average starts again
there so it never mixes two rules. The list is empty here, because this copy has no such day. Peak
gets its own chart because its range and the speed range cannot share one zoomed axis. Tooltips are
kept inside the chart, so the first and last column stay readable.

### `scripts/wpm-reader.py`

```text
Idle output repeats itself: print only on change, plus a heartbeat
every 10 s so a consumer can tell the reader is alive.
```

```text
The shell SIGKILLs the reader on restart, so also save soon after typing stops.
```

```text
write_report() returns False when the page could not be written (the reason goes to stderr).
```

```text
A half-edited settings.json must not turn into defaults: the next
slider move would save those over the owner's values.
```

```text
ignored_by says which field matched, never the title itself.
```

```text
A closed keyboard's key-ups will never come: forget what it held, as on SYN_DROPPED.
```

```text
Only the shell feeds stdin: EOF means it is gone, and a second
reader started by a new shell would overwrite this one's day file.
```

```text
Service.qml registers a Quickshell IpcHandler, not the shell's ShellIpc: ShellIpc
does not exist in Omarchy 4.0.2, and a missing type would stop the plugin from loading.
```

## Keyboard in the popup

The popup keeps its own cursor (`cursorKey`) instead of Qt focus, as the stock panels do, so Tab never leaves the key catcher. The cursor is a name, not an index, because the ignore rows are rebuilt with every stats line, and a name that no longer exists counts as no cursor. Reset session, Reset defaults and removing an ignore entry need a second press: the armed control is one name on the panel root (`armed`), shared by mouse and keyboard, and it is cleared when the cursor moves, another control is pressed or the popup closes, never by a timer and never on pointer leave, because a rebuilt row would disarm itself. Enter only counts again after a key release that is not an auto-repeat (`pressHeld`), so one held key can never arm and confirm. A slider moved with the arrow keys shows the new value at once and saves it 700 ms after the last step, so holding an arrow does not recalculate the history on every step, and a pending value is saved at once on Enter, when the cursor leaves the slider and when the popup closes.

# 0001. Keep the typing speed limits measured on real typing

Status: accepted

## Decision

The setting ranges come from 14 days of real typing: a 0.5 s pause cutoff reads a third too high, and above 2 s thinking counts as typing. Only three settings have a slider, the others are for settings.json. Bursts with many gaps under 30 ms are key mashing and do not count, and no speed is shown until there is enough typing. The word memory for Ctrl+Backspace is cleared after Enter, a pause of 10 s, a cursor move or a window change, because the cursor may be somewhere else.

## Notes moved from the code

### `Panel.qml`

```text
---- settings: the three that are worth a slider. The other rules
(minimum burst, end hesitation, peak window/minimum) are fixed here;
settings.json still takes them.
```

### `scripts/wpm-reader.py`

```text
the text is sent or the line ends: earlier words are out of reach
```

```text
after a pause this long the cursor may be somewhere else
```

```text
arrows, shortcuts, Tab...: the cursor moved
```

```text
another window: another text
```

### `scripts/wpm_core.py`

```text
name: (minimum, maximum, default)
The popup has a slider for the first three only. The ranges are kept to what
gives a sensible number: on 14 days of real typing a 0.5 s cutoff already
reads a third too high and beyond 2 s thinking counts as typing.
The rest are fixed for normal use; settings.json or `wpm-reader.py --set`
can still change them.
```

```text
Regexes, matched (whole, case-insensitive) against the focused window's app
class and its title (a title match catches a game streamed in a browser tab).
Empty by default: add apps from the popup ("Ignore current app").
```

```text
keys this close together arrived (nearly) at once
```

```text
a burst with this share of such gaps is mashing, not typing
```

```text
live gauge shows nothing until this much typing
```

```text
session/day/... WPM shows nothing until this much
```

```text
a deletion opening a burst still costs chars
```

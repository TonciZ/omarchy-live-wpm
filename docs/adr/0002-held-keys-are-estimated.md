# 0002. Estimate held Backspace from the desktop repeat settings

Status: accepted

## Decision

The number of letters removed by a held Backspace comes from the hold time and Hyprland's repeat delay and rate. The kernel's own repeat events are not counted, because the desktop repeats at a different speed. Shift and AltGr still type characters, other held modifiers make a shortcut.

## Notes moved from the code

### `scripts/wpm-reader.py`

```text
Held modifiers that turn a key into a shortcut. Shift and AltGr (100) are fine.
```

```text
Hyprland's own defaults: delay ms, repeats per second
```

### `tests/sim_monkeytype.py`

```text
as wpm-reader.py does: at key-up, the repeats estimated from the hold
```

### `tests/test_wpm_core.py`

```text
held 0.75 s: the desktop repeats at 250, 275, ... 750 ms = 21 more letters.
The kernel's own repeat events (value 2) are not what is counted.
```

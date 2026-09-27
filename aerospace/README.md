# AeroSpace diagnostics

The logger starts automatically with AeroSpace through `after-startup-command`.
It uses Python 3's standard library and macOS CoreGraphics. No Swift build,
extra package, screen recording, or screenshots are needed.

## Logs and controls

Logs: `~/Library/Logs/aerospace/trace.jsonl`, plus `.1`, `.2`, `.3` rotations.
Each file is capped at approximately 5 MiB (20 MiB total). Retention is
size-based, not time-based. The directory is created owner-only.
Previous captures under `~/Library/Logs/aerospace-stickies/` are preserved.

Stop the listener **and** toggle logging:

```sh
python3 ~/.config/aerospace/aerospace_diagnostics.py --stop
```

Stopping takes effect once an in-flight snapshot completes. Logging will start
again the next time AeroSpace starts. To disable automatic startup permanently,
remove the diagnostic `after-startup-command` entry from `aerospace.toml`.

Start manually without restarting AeroSpace:

```sh
nohup python3 -B ~/.config/aerospace/aerospace_diagnostics.py --watch >/dev/null 2>&1 &
```

A file lock prevents duplicate listeners. An active listener reconnects if
AeroSpace restarts. Reloading config alone does not run startup commands.
To confirm collection is healthy, look for fresh `snapshot` timestamps:

```sh
tail -n 3 ~/Library/Logs/aerospace/trace.jsonl
```

## Captured information

- AeroSpace version and sanitized binding-to-command mappings (refreshed after
  a logged reload binding and every 30 seconds).
- All documented event fields, including binding identity, app identity, focus,
  workspace, monitor and mode changes.
- All AeroSpace-managed windows: ID, app identity, workspace, layout, fullscreen.
- Native metadata for managed windows, including hidden ones, and other onscreen
  windows: bounds, layer, alpha, front-to-back order, onscreen flag and maximum
  fraction intersecting one display. Hidden unmanaged system UI is excluded.
- Display bounds and rendering-buffer sizes. Window/display bounds are logical
  points; `render_pixels` are backing pixels, **not physical panel resolution**.
- Stickies app visibility and toggle request/start/action/end/error markers,
  correlated by process ID. No changes to toggle decisions or window management.
- Listener errors and snapshot durations.

There are no window titles, document/note contents, screenshots, or ordinary
keystrokes. Only AeroSpace-triggered shortcut identities are recorded. Shell
payloads, `eval` expressions and unrecognized command arguments are omitted
from command mappings. Do not add raw config or Accessibility output to logs.

## Interpretation and limitations

Timestamps are UTC. `time` marks log emission; `snapshot_started` and
`duration_ms` bound snapshot observations. Event times are receipt times, not
AeroSpace's internal execution times. Snapshots are sequential, not atomic.
Relevant events trigger snapshots (bursts coalesced, at most four per second),
with periodic snapshots about once per second plus collection time.
Short-lived transitions can still be missed. In AeroSpace 0.21.3, invoking
`trigger-binding` through the CLI did not emit `binding-triggered` in live
validation; physical shortcut events do. CLI actions still produce their
resulting focus/workspace events. This is an external diagnostic trace, not
a complete internal AeroSpace command or Accessibility event log.

`onscreen: true` can mean only a sliver is visible. Check the display intersection
fraction and overlapping higher windows. Geometry/stacking is not pixel-level
proof of visibility through transparent or unusually shaped windows.

When reporting a glitch, provide the local time, workspace sequence, expected
window, and what changed. Reading the logs does not require rerunning the bug.

## Validation

```sh
python3 -B aerospace/tests/test-aerospace-diagnostics.py
# Opt-in live tests below change focus, window visibility and maximization:
python3 -B aerospace/tests/test-toggle-stickies.py --live --compare-maximized
```

The live comparison currently captures known failing hidden-note restoration
behavior; do not treat it as a passing diagnostics-only test suite.

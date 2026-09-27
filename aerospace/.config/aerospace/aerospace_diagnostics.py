#!/usr/bin/env python3
"""Bounded external AeroSpace diagnostics: --watch / --stop. See aerospace/README.md."""
import argparse
from datetime import datetime, timezone
import fcntl
import json
from logging import LogRecord
from logging.handlers import RotatingFileHandler
import os
from pathlib import Path
import re
import selectors
import signal
import subprocess
import sys
import time

sys.dont_write_bytecode = True
ROOT = Path.home() / 'Library/Logs/aerospace'
MAX_BYTES = 5 * 1024 * 1024
EVENT_FIELDS = {'_event', 'windowId', 'workspace', 'prevWorkspace', 'monitorId',
                'mode', 'binding', 'appName', 'appBundleId'}
SAFE_COMMANDS = {'focus', 'workspace', 'fullscreen', 'layout', 'mode', 'move',
                 'resize', 'swap', 'join-with', 'balance-sizes', 'reload-config',
                 'move-node-to-workspace', 'move-node-to-monitor', 'focus-monitor',
                 'workspace-back-and-forth', 'focus-back-and-forth', 'move-mouse',
                 'flatten-workspace-tree', 'macos-native-fullscreen',
                 'macos-native-minimize', 'enable', 'split', 'close',
                 'move-workspace-to-monitor', 'summon-workspace', 'true', 'false'}


def record(kind, **fields):
    """Serialize rotation across watcher/toggle processes; never break a toggle."""
    try:
        if not (ROOT / 'enabled').exists():
            return
        with (ROOT / 'write.lock').open('a') as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            row = {'time': datetime.now(timezone.utc).isoformat(timespec='milliseconds'),
                   'pid': os.getpid(), 'kind': kind, **fields}
            handler = RotatingFileHandler(ROOT / 'trace.jsonl', maxBytes=MAX_BYTES,
                                          backupCount=3, encoding='utf-8')
            try:
                handler.emit(LogRecord('aerospace', 20, '', 0, json.dumps(row), (), None))
            finally:
                handler.close()
    except OSError:
        pass


def command(*args):
    return subprocess.check_output(args, text=True, stderr=subprocess.DEVNULL,
                                   timeout=5).strip()


def safe_command(value):
    if isinstance(value, list):
        return [safe_command(item) for item in value]
    if not isinstance(value, str):
        return '[unsupported command omitted]'
    if value in {'[shell/expression payload omitted]', '[unrecognized command payload omitted]',
                 '[unsupported command omitted]'}:
        return value
    if re.search(r'\b(exec-and-forget|eval)\b|[$`]', value):
        return '[shell/expression payload omitted]'
    parts = re.split(r'(&&|\|\||[;|])', value)
    for index in range(0, len(parts), 2):
        words = parts[index].strip().split()
        if words and words[0] not in SAFE_COMMANDS:
            parts[index] = '[unrecognized command payload omitted]'
    return ''.join(parts)


def load_bindings():
    modes = json.loads(command('aerospace', 'config', '--get', 'mode', '--json'))
    return {name: {key: safe_command(value) for key, value in mode.get('binding', {}).items()}
            for name, mode in modes.items()}


def sanitize_event(event, bindings):
    clean = {key: value for key, value in event.items() if key in EVENT_FIELDS}
    if event.get('_event') == 'binding-triggered':
        value = bindings.get(event.get('mode'), {}).get(event.get('binding'))
        if value is not None:
            clean['command'] = safe_command(value)
    return clean


def native_snapshot():
    from aerospace_geometry import native_snapshot as capture
    return capture()


def snapshot():
    state = {'workspace': command('aerospace', 'list-workspaces', '--focused')}
    try:
        state['focused_window'] = command('aerospace', 'list-windows', '--focused',
                                          '--format', '%{window-id}')
    except subprocess.CalledProcessError as error:
        if error.returncode != 2:
            raise
        state['focused_window'] = None
    state['windows'] = json.loads(command('aerospace', 'list-windows', '--all', '--format',
        '%{window-id} %{workspace} %{window-layout} %{window-is-fullscreen} %{app-name} %{app-bundle-id}',
        '--json'))
    try:
        state['native'] = native_snapshot()
        managed = {str(w['window-id']) for w in state['windows']}
        state['native']['windows'] = [w for w in state['native']['windows']
                                      if str(w['id']) in managed or w['onscreen']]
    except (OSError, RuntimeError, ValueError) as error:
        state['native_error'] = str(error)
    if any(w['app-bundle-id'] == 'com.apple.Stickies' for w in state['windows']):
        try:
            state['stickies_app_visible'] = command('osascript', '-e',
                'tell application "System Events" to get visible of process "Stickies"') == 'true'
        except (OSError, subprocess.SubprocessError) as error:
            state['stickies_visibility_error'] = str(error)
    return state


def collect():
    bindings = load_bindings()
    record('session', aerospace_version=command('aerospace', '--version'),
           bindings=bindings, coordinate_units='logical display points; render_pixels are backing pixels')
    subscriber = subprocess.Popen(['aerospace', 'subscribe', '--all'],
                                  stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    try:
        with selectors.DefaultSelector() as selector:
            selector.register(subscriber.stdout, selectors.EVENT_READ)
            buffer = b''
            next_snapshot = 0
            last_snapshot = 0
            config_refresh = time.monotonic() + 30
            causes = []
            while (ROOT / 'enabled').exists():
                for key, _ in selector.select(timeout=max(0, next_snapshot - time.monotonic())):
                    chunk = os.read(key.fileobj.fileno(), 65536)
                    if not chunk:
                        raise RuntimeError('AeroSpace event subscription disconnected')
                    buffer += chunk
                    while b'\n' in buffer:
                        line, buffer = buffer.split(b'\n', 1)
                        event = sanitize_event(json.loads(line), bindings)
                        record('event', **event)
                        causes.append(event.get('_event'))
                        if event.get('command') == 'reload-config':
                            config_refresh = 0
                    # Coalesce bursts, but retain every event; at most four snapshots/second.
                    next_snapshot = min(next_snapshot, max(time.monotonic(), last_snapshot + .25))
                if time.monotonic() >= next_snapshot:
                    started = time.monotonic()
                    observed_at = datetime.now(timezone.utc).isoformat(timespec='milliseconds')
                    try:
                        record('snapshot', **snapshot(), causes=sorted(set(causes)),
                               snapshot_started=observed_at,
                               duration_ms=round((time.monotonic() - started) * 1000))
                    except (OSError, subprocess.SubprocessError, ValueError) as error:
                        record('snapshot_error', error=str(error))
                    causes.clear()
                    last_snapshot = time.monotonic()
                    next_snapshot = last_snapshot + 1
                if time.monotonic() >= config_refresh:
                    updated = load_bindings()
                    if updated != bindings:
                        record('bindings_updated', bindings=updated)
                        bindings = updated
                    config_refresh = time.monotonic() + 30
    finally:
        subscriber.terminate()
        try:
            subscriber.wait(timeout=2)
        except subprocess.TimeoutExpired:
            subscriber.kill()
            subscriber.wait()
        subscriber.stdout.close()


def interrupt(*_):
    raise KeyboardInterrupt


def watch():
    ROOT.mkdir(parents=True, exist_ok=True, mode=0o700)
    with (ROOT / 'watch.lock').open('a') as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise SystemExit('Diagnostics listener is already running')
        signal.signal(signal.SIGTERM, interrupt)
        (ROOT / 'enabled').touch(mode=0o600)
        record('watch_started', snapshot_interval_seconds=1)
        try:
            while (ROOT / 'enabled').exists():
                try:
                    collect()
                except (OSError, subprocess.SubprocessError, RuntimeError, ValueError) as error:
                    record('watch_error', error=str(error))
                    time.sleep(1)
        except KeyboardInterrupt:
            pass
        finally:
            record('watch_stopped')
            (ROOT / 'enabled').unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--watch', action='store_true')
    mode.add_argument('--stop', action='store_true')
    args = parser.parse_args()
    if args.stop:
        record('stop_requested')
        (ROOT / 'enabled').unlink(missing_ok=True)
    else:
        watch()


if __name__ == '__main__':
    main()

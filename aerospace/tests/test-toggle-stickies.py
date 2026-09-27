#!/usr/bin/env python3
"""Live regression check. Run with --live; briefly changes focus and note visibility.

Requires an existing Stickies window. Never creates, closes, or edits notes.
"""
import argparse
import json
from pathlib import Path
import re
import subprocess
import time

SCRIPT = Path(__file__).resolve().parents[1] / '.config/aerospace/toggle-stickies'


def command(*args):
    return subprocess.check_output(args, text=True, stderr=subprocess.DEVNULL).strip()


def workspace():
    return command('aerospace', 'list-workspaces', '--focused')


def windows():
    return [row.split('|') for row in command(
        'aerospace', 'list-windows', '--all', '--format',
        '%{window-id}|%{workspace}|%{window-layout}|%{app-name}'
    ).splitlines() if row.endswith('|Stickies')]


def visible():
    return any(row[2] != 'macos_native_window_of_hidden_app' for row in windows())


def set_visible(value):
    command('osascript', '-e', 'tell application "System Events" to set '
            f'visible of process "Stickies" to {str(value).lower()}')
    time.sleep(.6)


def launch():
    return subprocess.Popen([str(SCRIPT)])


def finish(process):
    try:
        assert process.wait(timeout=15) == 0, 'toggle failed'
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait()
        raise


def dimensions():
    result = {}
    for row in windows():
        debug = command('aerospace', 'debug-windows', '--window-id', row[0])
        match = re.search(r'"AXSize"[^\n]*w:([\d.]+) h:([\d.]+)', debug)
        assert match, 'cannot read Stickies dimensions'
        result[row[0]] = match.groups()
    return result


def compare_maximized():
    initial = workspace()
    focus = command('aerospace', 'list-windows', '--focused', '--format', '%{window-id}')
    maximized = command('aerospace', 'list-windows', '--focused',
                        '--format', '%{window-is-fullscreen}') == 'true'
    original = windows()
    assert original, 'Open a Stickies note before running this test'
    was_visible = command('osascript', '-e', 'tell application "System Events" '
                          'to get visible of process "Stickies"') == 'true'
    other = next(row.split('|')[0] for row in command(
        'aerospace', 'list-windows', '--all', '--format',
        '%{workspace}|%{app-name}').splitlines()
        if row.split('|')[0] != initial and not row.endswith('|Stickies'))
    failures = []

    def observe(label, expected_workspace, expected_visible):
        actual = command('osascript', '-e', 'tell application "System Events" '
                         'to get visible of process "Stickies"') == 'true'
        focused = subprocess.run(['aerospace', 'list-windows', '--focused',
                                  '--format', '%{window-id}'], capture_output=True,
                                 text=True, check=False).stdout.strip()
        state = {'case': label, 'workspace': workspace(), 'focus': focused,
                 'app_visible': actual, 'windows': windows(),
                 'dimensions': dimensions()}
        state['layout_visible'] = any(row[2] != 'macos_native_window_of_hidden_app'
                                      for row in state['windows'])
        ok = state['workspace'] == expected_workspace and actual == expected_visible
        state['verdict'] = 'PASS' if ok else 'FAIL'
        if not ok:
            failures.append(label)
        print(json.dumps(state), flush=True)

    try:
        for mode in ['on', 'off']:
            set_visible(False)
            command('aerospace', 'workspace', initial)
            command('aerospace', 'focus', '--window-id', focus)
            command('aerospace', 'fullscreen', mode, '--window-id', focus)
            time.sleep(.5)
            debug = command('aerospace', 'debug-windows', '--window-id', focus)
            frame = re.search(r'"AXFrame"[^\n]*value = ([^}]+)', debug)
            print(json.dumps({'maximized': mode, 'terminal_frame':
                              frame.group(1) if frame else 'unavailable'}), flush=True)
            before = dimensions()
            for repeat in range(2):
                prefix = f'maximized={mode}, repeat={repeat + 1}'
                command('aerospace', 'workspace', initial)
                command('aerospace', 'focus', '--window-id', focus)
                time.sleep(.3)
                set_visible(False)
                observe(f'{prefix}, baseline', initial, False)
                for wanted in [True, False]:
                    finish(launch())
                    observe(f'{prefix}, toggle={wanted}', initial, wanted)
                    time.sleep(.3)
                first = launch()
                time.sleep(.1)
                second = launch()
                finish(first)
                finish(second)
                time.sleep(.4)
                observe(f'{prefix}, double press', initial, False)
                first = launch()
                time.sleep(.1)
                command('aerospace', 'workspace', other)
                finish(first)
                time.sleep(.4)
                observe(f'{prefix}, switch during show', other, True)
                set_visible(False)
                observe(f'{prefix}, hide from other workspace', other, False)
                command('aerospace', 'workspace', initial)
                time.sleep(.8)
                observe(f'{prefix}, return after hiding', initial, False)
                if dimensions() != before:
                    failures.append(f'{prefix}, dimensions changed')
    finally:
        set_visible(True)
        for row in original:
            command('aerospace', 'move-node-to-workspace', '--window-id', row[0], row[1])
        command('aerospace', 'workspace', initial)
        command('aerospace', 'fullscreen', 'on' if maximized else 'off',
                '--window-id', focus)
        command('aerospace', 'focus', '--window-id', focus)
        set_visible(was_visible)
        print('Restored original workspace, focus, maximization and app visibility.', flush=True)
    assert not failures, '; '.join(failures)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--live', action='store_true', required=True)
    parser.add_argument('--compare-maximized', action='store_true',
                        help='Compare current focused window fullscreen on/off; restore afterward')
    args = parser.parse_args()
    if args.compare_maximized:
        compare_maximized()
        return
    original = windows()
    assert original, 'Open a Stickies note before running this test'
    initial = workspace()
    focus = command('aerospace', 'list-windows', '--focused', '--format', '%{window-id}')
    was_visible = visible()
    # Use an occupied destination so focus preservation has a concrete target.
    others = command('aerospace', 'list-windows', '--all', '--format',
                     '%{workspace}|%{app-name}').splitlines()
    other = next(row.split('|')[0] for row in others
                 if row.split('|')[0] != initial and not row.endswith('|Stickies'))
    failures = []

    def expect(ok, label):
        print(('PASS: ' if ok else 'FAIL: ') + label, flush=True)
        if not ok:
            failures.append(label)

    try:
        set_visible(True)
        before = dimensions()
        set_visible(False)
        for wanted in [True, False] * 3:
            finish(launch())
            expect(visible() == wanted, f'visibility settled on return: {wanted}')
            expect(workspace() == initial, 'normal toggle preserves workspace')
            time.sleep(.3)
        for gap in [.05, .1, .15]:
            set_visible(False)
            first = launch()
            time.sleep(gap)
            second = launch()
            finish(first)
            finish(second)
            time.sleep(.4)
            expect(not visible(), f'double press {gap}s ends hidden')
        for _ in range(3):
            set_visible(False)
            command('aerospace', 'workspace', initial)
            process = launch()
            time.sleep(.1)
            command('aerospace', 'workspace', other)
            finish(process)
            time.sleep(.4)
            expect(workspace() == other, 'mid-show switch is not reversed')
        set_visible(False)
        hidden = windows()
        for target in [initial, other]:
            command('aerospace', 'workspace', target)
            time.sleep(.8)
            expect(not visible() and windows() == hidden,
                   f'hidden notes stay hidden and do not move: {windows()}')
        destination_focus = command('aerospace', 'list-windows', '--focused',
                                    '--format', '%{window-id}')
        command('aerospace', 'workspace', initial)
        finish(launch())
        command('aerospace', 'workspace', other)
        time.sleep(.8)
        expect(visible() and all(row[1] == other for row in windows()),
               'visible notes follow workspace changes')
        expect(command('aerospace', 'list-windows', '--focused',
                       '--format', '%{window-id}') == destination_focus,
               'following preserves destination focus')
        for target in [initial, other, initial, other, initial]:
            command('aerospace', 'workspace', target)
            time.sleep(.05)
        time.sleep(1)
        expect(workspace() == initial and visible()
               and all(row[1] == initial for row in windows()),
               'rapid switches converge on the latest workspace')
        expect(dimensions() == before, 'note dimensions preserved')
        finish(launch())
        expect(not visible(), 'toggle hides followed notes')
    finally:
        set_visible(False)
        command('aerospace', 'workspace', initial)
        time.sleep(.6)
        set_visible(True)
        for row in original:
            command('aerospace', 'move-node-to-workspace', '--window-id', row[0], row[1])
        set_visible(was_visible)
        if focus:
            command('aerospace', 'focus', '--window-id', focus)
    assert not failures, '; '.join(failures)


if __name__ == '__main__':
    main()

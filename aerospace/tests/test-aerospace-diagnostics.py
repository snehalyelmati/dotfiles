"""Offline checks: python3 -B aerospace/tests/test-aerospace-diagnostics.py."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / '.config/aerospace'))
import aerospace_diagnostics as diag
import aerospace_geometry as geometry


class DiagnosticsTest(unittest.TestCase):
    def test_logging_is_opt_in_and_rotates(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            with patch.object(diag, 'ROOT', root), patch.object(diag, 'MAX_BYTES', 512):
                diag.record('disabled')
                self.assertFalse((root / 'trace.jsonl').exists())
                (root / 'enabled').touch()
                diag.record('toggle_start', attempt=1)
                row = json.loads((root / 'trace.jsonl').read_text())
                self.assertEqual(row['kind'], 'toggle_start')
                self.assertIn('time', row)
                for number in range(60):
                    diag.record('rotation', number=number)
                self.assertTrue((root / 'trace.jsonl.3').exists())
                self.assertFalse((root / 'trace.jsonl.4').exists())
                for file in root.glob('trace.jsonl*'):
                    for line in file.read_text().splitlines():
                        json.loads(line)

    def test_geometry_excludes_titles_and_reports_visible_area(self):
        raw = [{'kCGWindowNumber': 43, 'kCGWindowOwnerName': 'Stickies',
                'kCGWindowOwnerPID': 12, 'kCGWindowName': 'PRIVATE NOTE',
                'kCGWindowLayer': 0, 'kCGWindowAlpha': 1, 'kCGWindowIsOnscreen': True,
                'kCGWindowBounds': {'X': 2559, 'Y': 1439, 'Width': 731, 'Height': 860}}]
        displays = [{'id': 1, 'bounds': [0, 0, 2560, 1440]}]
        windows = geometry.sanitize_windows(raw, displays)
        self.assertNotIn('PRIVATE NOTE', json.dumps(windows))
        self.assertEqual(windows[0]['frame'], [2559, 1439, 731, 860])
        self.assertAlmostEqual(windows[0]['max_display_fraction'], 1 / (731 * 860))
        self.assertEqual(windows[0]['z_order'], 0)

    def test_snapshot_and_binding_privacy(self):
        def command(*args):
            if 'list-workspaces' in args:
                return '3'
            if '--focused' in args:
                return '42'
            if args[0] == 'osascript':
                return 'false'
            return json.dumps([{'window-id': 42, 'workspace': '3',
                                'window-is-fullscreen': True, 'app-name': 'Alacritty',
                                'app-bundle-id': 'org.alacritty', 'window-layout': 'v_tiles'}])
        native = {'windows': [{'id': 42, 'onscreen': False},
                              {'id': 99, 'onscreen': True},
                              {'id': 100, 'onscreen': False}], 'displays': []}
        with patch.object(diag, 'command', side_effect=command), patch.object(
                diag, 'native_snapshot', return_value=native):
            state = diag.snapshot()
        self.assertEqual([w['id'] for w in state['native']['windows']], [42, 99])
        self.assertEqual(state['focused_window'], '42')
        self.assertTrue(state['windows'][0]['window-is-fullscreen'])
        bindings = {'main': {'cmd-3': 'workspace 3', 'cmd-s': 'exec-and-forget echo SECRET'}}
        event = diag.sanitize_event({'_event': 'binding-triggered', 'mode': 'main',
                                    'binding': 'cmd-3', 'title': 'PRIVATE'}, bindings)
        self.assertEqual(event['binding'], 'cmd-3')
        self.assertEqual(event['command'], 'workspace 3')
        self.assertNotIn('PRIVATE', json.dumps(event))
        for value in ['exec-and-forget echo SECRET', 'eval echo SECRET',
                      'workspace 3; exec-and-forget SECRET', 'echo SECRET']:
            self.assertNotIn('SECRET', diag.safe_command(value))
        self.assertEqual(diag.safe_command('focus left'), 'focus left')

    def test_logging_failure_does_not_break_toggle(self):
        with patch.object(diag.Path, 'exists', side_effect=OSError('unavailable')):
            diag.record('toggle_start')


if __name__ == '__main__':
    unittest.main()

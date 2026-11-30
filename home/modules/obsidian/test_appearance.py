#!/usr/bin/env python3
import contextlib
import importlib.util
import io
import json
from pathlib import Path
import tempfile
import unittest

spec = importlib.util.spec_from_file_location('obsidian_appearance', Path(__file__).with_name('appearance.py'))
a = importlib.util.module_from_spec(spec)
spec.loader.exec_module(a)


class Appearance(unittest.TestCase):
    def test_initial_merge_preserves_custom_values_and_subsequent_changes(self):
        with tempfile.TemporaryDirectory() as temporary, contextlib.redirect_stdout(io.StringIO()):
            root = Path(temporary)
            original = {'theme': 'obsidian', 'cssTheme': 'Catppuccin', 'baseColorScheme': 'dark',
                        'baseFontSize': 17, 'enabledCssSnippets': ['my-daily-note-layout'], 'customField': {'x': 12}}
            path = root / 'appearance.json'
            path.write_text(json.dumps(original))
            palettes = {'latte': {'base': 'eff1f5', 'lavender': '7287fd'}, 'mocha': {'base': '1e1e2e', 'lavender': 'b4befe'}}
            self.assertEqual(a.configure(root, palettes, running=lambda: False), 'configured')
            result = json.loads(path.read_text())
            self.assertEqual(result['baseFontSize'], 17)
            self.assertEqual(result['customField'], {'x': 12})
            self.assertEqual(result['theme'], 'system')
            self.assertIn('my-daily-note-layout', result['enabledCssSnippets'])
            backups = list(root.glob('appearance.before-unified-*.json'))
            self.assertEqual(len(backups), 1)
            self.assertEqual(json.loads(backups[0].read_text()), original)
            result['baseFontSize'] = 21
            result['enabledCssSnippets'].append('new-user-snippet')
            path.write_text(json.dumps(result))
            before = path.read_bytes()
            self.assertEqual(a.configure(root, palettes, running=lambda: False), 'preserved')
            self.assertEqual(before, path.read_bytes())
            self.assertEqual(len(list(root.glob('appearance.before-unified-*.json'))), 1)
            css = (root / 'snippets/unified-catppuccin.css').read_text()
            self.assertIn('--ctp-lavender: 114, 135, 253', css)
            self.assertIn('--ctp-lavender: 180, 190, 254', css)

    def test_running_application_is_never_modified(self):
        with tempfile.TemporaryDirectory() as temporary, contextlib.redirect_stdout(io.StringIO()):
            root = Path(temporary) / 'not-created'
            self.assertEqual(a.configure(root, {}, running=lambda: True), 'deferred')
            self.assertFalse(root.exists())

    def test_bad_json_is_preserved(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            path = root / 'appearance.json'
            path.write_text('{broken')
            palettes = {'latte': {'base': 'eff1f5'}, 'mocha': {'base': '1e1e2e'}}
            with self.assertRaises(ValueError):
                a.configure(root, palettes, running=lambda: False)
            self.assertEqual(path.read_text(), '{broken')
            self.assertFalse((root / a.MARKER).exists())


if __name__ == '__main__':
    unittest.main()

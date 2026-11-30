"""Safety and schedule acceptance tests; no live desktop or private home access."""
import datetime as dt
import importlib.util
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

SCRIPT = Path(__file__).resolve().parents[1] / 'theme.py'
spec = importlib.util.spec_from_file_location('precision_theme', SCRIPT)
theme = importlib.util.module_from_spec(spec)
spec.loader.exec_module(theme)


class ThemeMigrationTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.base = Path(self.temporary.name)
        self.roots = {mode: self.base / mode for mode in ('dark', 'light')}
        self.config, self.state = self.base / 'config', self.base / 'state'
        for mode, root in self.roots.items():
            for version in ('gtk-3.0', 'gtk-4.0'):
                path = root / version
                path.mkdir(parents=True)
                for name in ('gtk.css', 'gtk-dark.css'):
                    (path / name).write_text(f'/* {mode} {version} {name} */\n')

    def apply(self, mode):
        return theme.apply_files(mode, self.roots, self.config, self.state)

    def test_legacy_full_css_backed_up_without_global_libadwaita_injection(self):
        path = self.config / 'gtk-4.0/gtk.css'
        path.parent.mkdir(parents=True)
        original = (self.roots['dark'] / 'gtk-4.0/gtk.css').read_bytes()
        path.write_bytes(original)
        self.assertEqual(self.apply('light'), [])
        self.assertEqual(path.read_bytes(), theme.CSS_RETIRED)
        self.assertTrue(any(p.read_bytes() == original for p in self.state.iterdir()))
        for mode in ('dark', 'light', 'dark'):
            self.apply(mode)
            self.assertEqual(path.read_bytes(), theme.CSS_RETIRED)

    def test_known_single_import_is_retired(self):
        path = self.config / 'gtk-4.0/gtk.css'
        path.parent.mkdir(parents=True)
        source = self.roots['dark'] / 'gtk-4.0/gtk.css'
        path.write_text(theme.MARKER + f'@import url("{source.as_uri()}");\n')
        self.apply('light')
        self.assertEqual(path.read_bytes(), theme.CSS_RETIRED)

    def test_custom_css_preserved_even_with_our_marker(self):
        path = self.config / 'gtk-4.0/gtk.css'
        path.parent.mkdir(parents=True)
        original = theme.MARKER + 'window { border: 0; }\n'
        path.write_text(original)
        self.assertIn(str(path), self.apply('light'))
        self.assertEqual(path.read_text(), original)

    def test_unknown_symlink_target_untouched(self):
        target = self.base / 'personal.css'
        target.write_text('/* custom */\n')
        path = self.config / 'gtk-4.0/gtk.css'
        path.parent.mkdir(parents=True)
        path.symlink_to(target)
        self.assertIn(str(path), self.apply('light'))
        self.assertTrue(path.is_symlink())
        self.assertEqual(target.read_text(), '/* custom */\n')

    def test_only_named_settings_change_and_repeated_switching_is_idempotent(self):
        path = self.config / 'gtk-3.0/settings.ini'
        path.parent.mkdir(parents=True)
        path.write_text('[Settings]\n# keep me\ngtk-font-name=Personal Font 15\ngtk-theme-name=Old\n[Other]\nkeep=value\n')
        for mode in ('light', 'dark', 'light'):
            self.apply(mode)
            self.assertIn('# keep me\ngtk-font-name=Personal Font 15\n', path.read_text())
            self.assertIn('[Other]\nkeep=value\n', path.read_text())
            self.assertIn('gtk-theme-name=' + theme.NAMES[mode], path.read_text())
            before = path.stat().st_mtime_ns
            self.apply(mode)
            self.assertEqual(path.stat().st_mtime_ns, before)

    def test_ini_symlink_is_never_followed(self):
        target = self.base / 'user.ini'
        target.write_text('[Appearance]\nstyle=Personal\n')
        path = self.config / 'qt6ct/qt6ct.conf'
        path.parent.mkdir(parents=True)
        path.symlink_to(target)
        self.assertFalse(theme.edit_ini(path, 'Appearance', {'style': 'Fusion'}, self.state))
        self.assertEqual(target.read_text(), '[Appearance]\nstyle=Personal\n')

    def test_duplicate_theme_keys_cannot_override_new_appearance(self):
        path = self.config / 'qt6ct/qt6ct.conf'
        path.parent.mkdir(parents=True)
        path.write_text('[Appearance]\nstyle=Old\nstyle=Another\n[Fonts]\ngeneral=My Font\n')
        theme.edit_ini(path, 'Appearance', {'style': 'Fusion'}, self.state)
        self.assertNotIn('Old', path.read_text())
        self.assertNotIn('Another', path.read_text())
        self.assertIn('[Fonts]\ngeneral=My Font\n', path.read_text())

    def test_atomic_writes_do_not_touch_symlinked_parent(self):
        target = self.base / 'user-dir'
        target.mkdir()
        link = self.base / 'link'
        link.symlink_to(target, target_is_directory=True)
        with self.assertRaises(RuntimeError):
            theme.atomic_write(link / 'file', 'no')
        self.assertEqual(list(target.iterdir()), [])


class ThemeScheduleTests(unittest.TestCase):
    def test_schedule_boundaries(self):
        for hour, minute, expected in ((6,59,'dark'), (7,0,'light'), (19,59,'light'), (20,0,'dark')):
            self.assertEqual(theme.schedule(dt.datetime(2026,11,29,hour,minute))[0], expected)

    def test_manual_override_survives_new_process_until_boundary(self):
        now = dt.datetime(2026,11,29,10)
        mode, until = theme.decide('dark', {'mode':'light'}, now)
        state = {'mode':mode, 'manual_until':until}
        self.assertEqual(theme.decide('auto', state, now + dt.timedelta(hours=5)), ('dark', until))
        self.assertEqual(theme.decide('init', state, now + dt.timedelta(hours=6)), ('dark', until))
        self.assertEqual(theme.decide('auto', state, dt.datetime(2026,11,29,20)), ('dark', 0))
        self.assertEqual(theme.decide('auto', state, dt.datetime(2026,11,30,7)), ('light', 0))

    def test_toggle_and_explicit_reset(self):
        now = dt.datetime(2026,11,29,12)
        mode, until = theme.decide('toggle', {'mode':'light'}, now)
        self.assertEqual(mode, 'dark')
        self.assertEqual(theme.decide('reset', {'mode':mode,'manual_until':until}, now), ('light', 0))

    def test_resume_catches_both_missed_transitions(self):
        state={'mode':'dark','manual_until':dt.datetime(2026,11,28,20).timestamp()}
        self.assertEqual(theme.decide('auto',state,dt.datetime(2026,11,29,13)),('light',0))


if __name__ == '__main__':
    unittest.main()

"""Exercise migration of legacy theme files without touching a real home."""
import importlib.util
from pathlib import Path
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / "theme.py"
spec = importlib.util.spec_from_file_location("precision_theme", SCRIPT)
theme = importlib.util.module_from_spec(spec)
spec.loader.exec_module(theme)


class ThemeMigrationTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.base = Path(self.temporary.name)
        self.roots = {mode: self.base / mode for mode in ("dark", "light")}
        self.config = self.base / "config"
        self.state = self.base / "state"
        for mode, root in self.roots.items():
            for version in ("gtk-3.0", "gtk-4.0"):
                path = root / version
                path.mkdir(parents=True)
                for name in ("gtk.css", "gtk-dark.css"):
                    (path / name).write_text(f"/* {mode} {version} {name} */\n")

    def apply(self, mode):
        return theme.apply_files(mode, self.roots, self.config, self.state)

    def test_legacy_theme_is_backed_up_then_replaced_by_both_schemes(self):
        path = self.config / "gtk-4.0/gtk.css"
        path.parent.mkdir(parents=True)
        original = (self.roots["dark"] / "gtk-4.0/gtk.css").read_bytes()
        path.write_bytes(original)
        self.assertEqual(self.apply("light"), [])
        self.assertIn(self.roots["light"].as_uri(), path.read_text())
        self.assertIn(self.roots["dark"].as_uri(), path.read_text())
        migrated = path.read_bytes()
        backups = list(self.state.iterdir())
        self.assertEqual(len(backups), 1)
        self.assertEqual(backups[0].read_bytes(), original)
        self.assertEqual(self.apply("dark"), [])
        self.assertEqual(path.read_bytes(), migrated)
        self.assertEqual(len(list(self.state.iterdir())), 1)

    def test_previous_single_import_migrates_to_stable_gtk4_file(self):
        path = self.config / "gtk-4.0/gtk.css"
        path.parent.mkdir(parents=True)
        old_source = self.roots["dark"] / "gtk-4.0/gtk.css"
        path.write_text(theme.MARKER + f'@import url("{old_source.as_uri()}");\n')
        self.assertEqual(self.apply("light"), [])
        original = path.read_bytes()
        self.assertTrue(theme.is_managed_css(original))
        self.assertIn(b"prefers-color-scheme: light", original)
        self.assertIn(b"prefers-color-scheme: dark", original)
        metadata = path.stat()
        for mode in ("dark", "light", "dark"):
            self.assertEqual(self.apply(mode), [])
            self.assertEqual(path.read_bytes(), original)
            self.assertEqual(path.stat().st_ino, metadata.st_ino)
            self.assertEqual(path.stat().st_mtime_ns, metadata.st_mtime_ns)

    def test_gtk3_still_selects_requested_theme(self):
        path = self.config / "gtk-3.0/gtk.css"
        for mode in ("light", "dark", "light"):
            self.assertEqual(self.apply(mode), [])
            source = self.roots[mode] / "gtk-3.0/gtk.css"
            self.assertEqual(path.read_text(), theme.MARKER + f'@import url("{source.as_uri()}");\n')

    def test_gtk4_dark_alias_also_selects_light_ordinary_stylesheet(self):
        self.apply("light")
        path = self.config / "gtk-4.0/gtk-dark.css"
        contents = path.read_bytes()
        self.assertEqual(contents, (self.config / "gtk-4.0/gtk.css").read_bytes())
        self.assertIn((self.roots["light"] / "gtk-4.0/gtk.css").as_uri().encode(), contents)
        self.assertNotIn(b"/gtk-dark.css", contents)

    def test_modified_managed_import_url_is_preserved(self):
        self.apply("dark")
        path = self.config / "gtk-4.0/gtk.css"
        original = path.read_bytes().replace(b"/light/", b"/personal/")
        path.write_bytes(original)
        self.assertFalse(theme.is_managed_css(original))
        self.assertIn(str(path), self.apply("light"))
        self.assertEqual(path.read_bytes(), original)

    def test_missing_second_gtk4_variant_fails_before_writing(self):
        (self.roots["dark"] / "gtk-4.0/gtk.css").unlink()
        with self.assertRaisesRegex(RuntimeError, "dark theme is missing"):
            self.apply("light")
        self.assertFalse(self.config.exists())

    def test_unknown_css_and_settings_are_unchanged(self):
        css = self.config / "gtk-4.0/gtk.css"
        settings = self.config / "gtk-3.0/settings.ini"
        css.parent.mkdir(parents=True)
        settings.parent.mkdir(parents=True)
        css.write_text("/* my custom style */\nwindow { color: blue; }\n")
        settings.write_text("[Settings]\ngtk-font-name=Personal Font 15\n")
        before = {path: path.read_bytes() for path in (css, settings)}
        skipped = self.apply("light")
        self.assertEqual(set(skipped), {str(css), str(settings)})
        for path, contents in before.items():
            self.assertEqual(path.read_bytes(), contents)

    def test_custom_rules_added_to_managed_css_are_preserved(self):
        self.apply("dark")
        path = self.config / "gtk-4.0/gtk.css"
        path.write_text(path.read_text() + "window { border: 0; }\n")
        original = path.read_bytes()
        self.assertIn(str(path), self.apply("light"))
        self.assertEqual(path.read_bytes(), original)

    def test_known_gnome_settings_are_migrated(self):
        path = self.config / "gtk-3.0/settings.ini"
        path.parent.mkdir(parents=True)
        path.write_text(theme.settings_text("dark"))
        self.apply("light")
        self.assertEqual(path.read_text(), theme.SETTINGS_MARKER + theme.settings_text("light"))
        self.assertTrue(any(path.name in item.name for item in self.state.iterdir()))

    def test_unknown_symlink_target_is_untouched(self):
        target = self.base / "personal.css"
        target.write_text("/* custom */\n")
        path = self.config / "gtk-4.0/gtk.css"
        path.parent.mkdir(parents=True)
        path.symlink_to(target)
        self.assertIn(str(path), self.apply("light"))
        self.assertTrue(path.is_symlink())
        self.assertEqual(target.read_text(), "/* custom */\n")


if __name__ == "__main__":
    unittest.main()

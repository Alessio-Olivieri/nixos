from pathlib import Path
import runpy
import subprocess
import tempfile
import unittest
from unittest.mock import Mock, patch


class CompositorGuardTests(unittest.TestCase):
    ACTIVE = 'LoadState=loaded\nActiveState=active\nMainPID=42\nInvocationID=' + 'ab' * 16 + '\n'
    INACTIVE = 'LoadState=loaded\nActiveState=inactive\nMainPID=0\nInvocationID=\n'

    def setUp(self):
        self.verify = runpy.run_path(str(Path(__file__).parents[1] / 'compositor_guard.py'))['verify']
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.proc = Path(self.temp.name)
        self.expected = '/nix/store/repaired-mutter/lib/libmutter-18.so.0.0.0'

    def shell(self, pid='42', mapped=None, name='.gnome-shell-wrapped'):
        folder = self.proc / pid
        folder.mkdir()
        (folder / 'exe').symlink_to('/nix/store/gnome/bin/' + name)
        (folder / 'comm').write_text(name[:15] + '\n')
        (folder / 'maps').write_text('0000-1000 r-xp 0 00:00 0 ' + (mapped or self.expected) + '\n')

    def check(self, config=None):
        with patch.object(Path, 'stat', return_value=Mock(st_uid=1001)):
            return self.verify(config if config is not None else {'required_mutter': self.expected}, self.proc)

    def niri_config(self, text=None, pid='42'):
        config = self.proc / 'config.kdl'
        config.write_text(text if text is not None else
                          'include optional=true "~/.config/niri-trial/windows-gpu.kdl"\n')
        entry = self.proc / pid
        entry.mkdir()
        (entry / 'comm').write_text('niri\n')
        (entry / 'exe').symlink_to('/nix/store/niri/bin/niri')
        (entry / 'environ').write_bytes(
            b'XDG_CURRENT_DESKTOP=niri\0XDG_SESSION_TYPE=wayland\0NIRI_CONFIG=' + str(config).encode())
        return {'required_mutter': self.expected, 'required_niri': '/nix/store/niri/bin/niri',
                'required_niri_config': str(config), 'niri_gaming_enabled': True,
                'systemctl': '/run/current-system/sw/bin/systemctl'}

    def test_exact_mapping_passes(self):
        self.shell()
        self.assertEqual(self.check(), 42)

    def test_old_mapping_refuses(self):
        self.shell(mapped='/nix/store/old-mutter/lib/libmutter-18.so.0.0.0')
        with self.assertRaisesRegex(RuntimeError, 'exact repaired Mutter'):
            self.check()

    def test_deleted_mapping_refuses(self):
        self.shell(mapped=self.expected + ' (deleted)')
        with self.assertRaises(RuntimeError):
            self.check()

    def test_missing_compositor_refuses(self):
        with self.assertRaises(RuntimeError):
            self.check()

    def test_duplicate_compositor_refuses(self):
        self.shell()
        self.shell('43')
        with self.assertRaises(RuntimeError):
            self.check()

    def test_calendar_helper_does_not_count(self):
        self.shell(name='gnome-shell-calendar-server')
        with self.assertRaises(RuntimeError):
            self.check()

    def test_missing_pin_refuses(self):
        self.shell()
        with self.assertRaisesRegex(RuntimeError, 'explicitly pinned'):
            self.check({})

    def test_active_niri_uses_exact_service_binary_and_controlled_include(self):
        config = self.niri_config()
        with patch('subprocess.run', return_value=Mock(returncode=0, stdout=self.ACTIVE)), \
             patch.object(Path, 'stat', return_value=Mock(st_uid=1001, st_mode=0o100644)):
            self.assertEqual(self.verify(config, self.proc), 42)

    def test_active_niri_without_controlled_include_fails_closed(self):
        config = self.niri_config('debug {}\n')
        with patch('subprocess.run', return_value=Mock(returncode=0, stdout=self.ACTIVE)), \
             patch.object(Path, 'stat', return_value=Mock(st_uid=1001, st_mode=0o100644)):
            with self.assertRaisesRegex(RuntimeError, 'does not include'):
                self.verify(config, self.proc)

    def test_unqualified_active_niri_is_fail_closed(self):
        config = self.niri_config()
        config.pop('niri_gaming_enabled')
        with patch('subprocess.run', return_value=Mock(returncode=0, stdout=self.ACTIVE)), \
             patch.object(Path, 'stat', return_value=Mock(st_uid=1001, st_mode=0o100644)):
            with self.assertRaisesRegex(RuntimeError, 'disabled until its physical'):
                self.verify(config, self.proc)

    def test_niri_query_failure_cannot_fall_back_to_gnome(self):
        self.shell()
        config = {'required_mutter': self.expected, 'required_niri': '/nix/store/niri/bin/niri',
                  'systemctl': 'systemctl'}
        with patch('subprocess.run', return_value=Mock(returncode=1, stdout='')):
            with self.assertRaises(RuntimeError):
                self.check(config)

    def test_explicit_inactive_or_absent_niri_preserves_gnome(self):
        self.shell()
        config = {'required_mutter': self.expected, 'required_niri': '/nix/store/niri/bin/niri',
                  'systemctl': 'systemctl'}
        for code, reply in [(0, self.INACTIVE), (4, self.INACTIVE.replace('loaded', 'not-found')),
                            (0, self.INACTIVE.replace('ActiveState=inactive', 'ActiveState=failed'))]:
            with self.subTest(reply=reply), patch('subprocess.run', return_value=Mock(returncode=code, stdout=reply)):
                self.assertEqual(self.check(config), 42)

    def test_malformed_or_transitional_query_never_falls_back(self):
        self.shell()
        config = {'required_mutter': self.expected, 'required_niri': '/nix/store/niri/bin/niri',
                  'systemctl': 'systemctl'}
        replies = [self.ACTIVE.replace('MainPID=42', 'MainPID=bad'),
                   self.ACTIVE.replace('MainPID=42', 'MainPID=0'),
                   self.ACTIVE.replace('ActiveState=active', 'ActiveState=activating'),
                   self.ACTIVE.replace('ab' * 16, 'invalid'),
                   self.INACTIVE + 'MainPID=0\n',
                   self.INACTIVE.replace('LoadState=loaded\n', '')]
        for reply in replies:
            with self.subTest(reply=reply), patch('subprocess.run', return_value=Mock(returncode=0, stdout=reply)):
                with self.assertRaises(RuntimeError):
                    self.check(config)

    def test_service_query_timeout_is_fail_closed(self):
        self.shell()
        with patch('subprocess.run', side_effect=subprocess.TimeoutExpired('systemctl', 8)):
            with self.assertRaisesRegex(RuntimeError, 'Cannot query'):
                self.check({'required_mutter': self.expected, 'required_niri': '/nix/store/niri/bin/niri',
                            'systemctl': 'systemctl'})

    def test_concurrent_gnome_and_niri_are_ambiguous(self):
        config = self.niri_config()
        self.shell('43')
        with patch('subprocess.run', return_value=Mock(returncode=0, stdout=self.ACTIVE)):
            with self.assertRaisesRegex(RuntimeError, 'Ambiguous'):
                self.check(config)

    def test_untracked_niri_cannot_be_ignored_for_gnome_admission(self):
        config = self.niri_config()
        self.shell('43')
        with patch('subprocess.run', return_value=Mock(returncode=0, stdout=self.INACTIVE)):
            with self.assertRaisesRegex(RuntimeError, 'outside the verified'):
                self.check(config)

    def test_matching_text_in_a_different_config_is_not_the_reviewed_config(self):
        config = self.niri_config()
        other = self.proc / 'different-config.kdl'
        other.write_text((self.proc / 'config.kdl').read_text())
        config['required_niri_config'] = str(other)
        with patch('subprocess.run', return_value=Mock(returncode=0, stdout=self.ACTIVE)), \
             patch.object(Path, 'stat', return_value=Mock(st_uid=1001, st_mode=0o100644)):
            with self.assertRaisesRegex(RuntimeError, 'exact reviewed configuration'):
                self.verify(config, self.proc)

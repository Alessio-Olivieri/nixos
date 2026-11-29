import io
import json
from pathlib import Path
import runpy
import struct
import subprocess
import tempfile
import unittest
from unittest.mock import MagicMock, Mock, patch


niri = runpy.run_path(str(Path(__file__).parents[1] / 'niri_host.py'))


class NiriHostTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.runtime = Path(self.temporary.name) / 'windows-gpu.kdl'
        self.original = {
            'backend': 'niri', 'bootId': 'boot', 'startTime': '42', 'niriPid': 42,
            'niriInvocation': 'invocation', 'niriConfig': '/nix/store/config',
            'niriSocket': '/run/user/1001/niri.test.sock',
            'outputs': {'eDP-1': {'logical': {'x': 0}}}, 'nvidiaOutputs': [],
            'runtimeOriginal': '', 'layoutDetached': False,
        }

    def test_detach_updates_only_the_watched_include(self):
        detach = niri['detach']
        with patch.dict(detach.__globals__, {
            'RUNTIME_INCLUDE': self.runtime,
            'snapshot': Mock(return_value=self.original),
            'Path': lambda value: Mock(exists=Mock(return_value=True)),
            'validate_runtime': Mock(),
        }):
            with patch('sys.stdout', new=io.StringIO()):
                detach(self.original)
        self.assertIn('ignore-drm-device', self.runtime.read_text())

    def test_unknown_runtime_state_is_never_overwritten(self):
        self.runtime.write_text('ignore-drm-device "someone-elses-gpu"\n')
        read = niri['read_runtime']
        with patch.dict(read.__globals__, {'RUNTIME_INCLUDE': self.runtime}):
            with self.assertRaisesRegex(RuntimeError, 'unknown Niri GPU include'):
                read()

    def test_stale_niri_session_cannot_be_reused(self):
        changed = dict(self.original, startTime='99')
        detach = niri['detach']
        with patch.dict(detach.__globals__, {
            'RUNTIME_INCLUDE': self.runtime,
            'snapshot': Mock(return_value=changed),
        }):
            with self.assertRaisesRegex(RuntimeError, 'Niri changed'):
                detach(self.original)
        self.assertFalse(self.runtime.exists())

    def test_restore_accepts_only_exact_internal_output_state(self):
        matches = niri['outputs_match']
        self.assertTrue(matches(self.original, self.original['outputs']))
        self.assertFalse(matches(self.original, {'eDP-1': {'logical': {'x': 9}}}))

    def test_restore_does_not_require_unplugged_hdmi(self):
        matches = niri['outputs_match']
        original = dict(self.original, nvidiaOutputs=['HDMI-A-1'], outputs={
            **self.original['outputs'], 'HDMI-A-1': {'logical': {'x': 1920}}})
        with patch.dict(matches.__globals__, {
            'unplugged_nvidia_outputs': lambda: {'HDMI-A-1'},
        }):
            self.assertTrue(matches(original, self.original['outputs']))

    def test_missing_output_include_refuses_niri_identity(self):
        entry = Path(self.temporary.name) / '42'
        entry.mkdir()
        (entry / 'exe').symlink_to(niri['NIRI'])
        (entry / 'stat').write_text('x (niri) ' + ' '.join(['0'] * 20) + '\n')
        (entry / 'environ').write_bytes(b'XDG_CURRENT_DESKTOP=niri\0XDG_SESSION_TYPE=wayland\0NIRI_CONFIG=' + str(entry / 'config').encode())
        (entry / 'config').write_text('debug {}\n')
        identify = niri['process_identity']
        with patch.dict(identify.__globals__, {
            'NIRI_CONFIG': str(entry / 'config'),
            'service_properties': Mock(return_value={'ActiveState': 'active', 'MainPID': '42',
                                                    'InvocationID': 'ab' * 16}),
        }), patch.object(Path, 'stat', return_value=Mock(st_uid=1001, st_mode=0o100644)):
            with self.assertRaisesRegex(RuntimeError, 'controlled GPU release file'):
                identify(42, Path(self.temporary.name))

    def test_two_release_restore_cycles_starting_with_absent_include(self):
        render = Path(self.temporary.name) / 'render-node'
        render.touch()
        snapshot = niri['snapshot']
        # Exercise real snapshot/read/write/detach/restore functions. Only OS
        # identity, IPC, and the external parser are replaced with test doubles.
        replacements = {
            'RUNTIME_INCLUDE': self.runtime, 'BYPATH_RENDER_NODE': str(render),
            'service_properties': Mock(return_value={'ActiveState': 'active', 'MainPID': '42'}),
            'process_identity': Mock(return_value=self.original),
            'outputs': Mock(return_value=self.original['outputs']),
            'nvidia_outputs': Mock(return_value=[]), 'validate_runtime': Mock(),
        }
        with patch.dict(snapshot.__globals__, replacements), patch('sys.stdout', new=io.StringIO()):
            for _ in range(2):
                original = snapshot()
                niri['detach'](original)
                self.assertEqual(niri['read_runtime'](), niri['IGNORED'])
                niri['restore'](original)
                self.assertEqual(niri['read_runtime'](), niri['EMPTY'])
        self.assertEqual(self.runtime.read_text(), niri['EMPTY'])

    def test_legacy_empty_runtime_file_is_normalized(self):
        self.runtime.write_text('')
        read = niri['read_runtime']
        with patch.dict(read.__globals__, {'RUNTIME_INCLUDE': self.runtime}):
            self.assertEqual(read(), niri['EMPTY'])

    def test_rejected_config_does_not_change_the_watched_include(self):
        render = Path(self.temporary.name) / 'render-node'
        render.touch()
        detach = niri['detach']
        with patch.dict(detach.__globals__, {
            'RUNTIME_INCLUDE': self.runtime, 'BYPATH_RENDER_NODE': str(render),
            'snapshot': Mock(return_value=self.original),
            'validate_runtime': Mock(side_effect=RuntimeError('Niri rejected candidate')),
        }):
            with self.assertRaisesRegex(RuntimeError, 'rejected candidate'):
                detach(self.original)
        self.assertFalse(self.runtime.exists())

    def test_candidate_validation_parses_full_config_and_cleans_up(self):
        config = Path(self.temporary.name) / 'source.kdl'
        config.write_text('debug { render-drm-device "intel"; }\n' + niri['INCLUDE_TEXT'] + '\n')
        self.runtime.write_text(niri['EMPTY'])
        captured = []
        def validate(command, **kwargs):
            self.assertEqual(command[:3], [niri['NIRI'], 'validate', '--config'])
            root = Path(command[3])
            text = root.read_text()
            directives = [line[len('include '):] for line in text.splitlines() if line.startswith('include ')]
            self.assertEqual(len(directives), 1)
            candidate = Path(json.loads(directives[0]))
            self.assertTrue(candidate.is_absolute())
            self.assertNotEqual(candidate, self.runtime)
            self.assertEqual(root.stat().st_mode & 0o777, 0o600)
            self.assertEqual(candidate.stat().st_mode & 0o777, 0o600)
            captured.append((text, candidate.read_text()))
            return Mock(returncode=0)
        action = niri['validate_runtime']
        with patch.dict(action.__globals__, {'RUNTIME_INCLUDE': self.runtime}), \
             patch('subprocess.run', side_effect=validate):
            action(niri['IGNORED'], {'niriConfig': str(config)})
        self.assertIn('render-drm-device "intel"', captured[0][0])
        self.assertEqual(captured[0][0].count('debug {'), 1)
        self.assertEqual(niri['IGNORED'], captured[0][1])
        self.assertNotIn(niri['INCLUDE_TEXT'], captured[0][0])
        self.assertEqual(self.runtime.read_text(), niri['EMPTY'])
        self.assertEqual(set(Path(self.temporary.name).iterdir()), {config, self.runtime})

    def test_candidate_validation_failure_cleans_files_without_changing_live_include(self):
        config = Path(self.temporary.name) / 'source.kdl'
        config.write_text('debug { render-drm-device "intel"; }\n' + niri['INCLUDE_TEXT'] + '\n')
        self.runtime.write_text(niri['IGNORED'])
        action = niri['validate_runtime']
        for result in (Mock(returncode=1, stderr='invalid required include'),
                       subprocess.TimeoutExpired('niri validate', 8)):
            with self.subTest(result=type(result).__name__), \
                 patch.dict(action.__globals__, {'RUNTIME_INCLUDE': self.runtime}), \
                 patch('subprocess.run', side_effect=result if isinstance(result, Exception) else None,
                       return_value=result):
                with self.assertRaises((RuntimeError, subprocess.TimeoutExpired)):
                    action(niri['EMPTY'], {'niriConfig': str(config)})
            self.assertEqual(self.runtime.read_text(), niri['IGNORED'])
            self.assertEqual(set(Path(self.temporary.name).iterdir()), {config, self.runtime})

    def output_request(self, value, peer_pid=42, connectors=True):
        connection = MagicMock()
        connection.__enter__.return_value = connection
        connection.getsockopt.return_value = struct.pack('3i', peer_pid, 1001, 100)
        command = Mock(return_value=Mock(returncode=0, stdout=json.dumps(value)))
        output = niri['outputs']
        with patch('socket.socket', return_value=connection), \
             patch('subprocess.run', command), \
             patch.object(Path, 'glob', return_value=[Path('/sys/card0-eDP-1')] if connectors else []):
            result = output(self.original)
        return result, command

    def test_output_request_uses_socket_bound_to_verified_process(self):
        value = {'eDP-1': {'current_mode': 0, 'logical': {'x': 0}}}
        result, command = self.output_request(value)
        self.assertEqual(result, value)
        self.assertEqual(command.call_args.kwargs['env']['NIRI_SOCKET'], self.original['niriSocket'])

    def test_output_request_refuses_another_compositors_socket(self):
        with self.assertRaisesRegex(RuntimeError, 'different process'):
            self.output_request({'eDP-1': {}}, peer_pid=99)

    def test_disabled_or_non_intel_internal_output_is_not_sufficient(self):
        with self.assertRaisesRegex(RuntimeError, 'Intel internal panel'):
            self.output_request({'eDP-1': {'current_mode': None, 'logical': None}})
        with self.assertRaisesRegex(RuntimeError, 'Intel internal panel'):
            self.output_request({'eDP-1': {'current_mode': 0, 'logical': {'x': 0}}}, connectors=False)


if __name__ == '__main__':
    unittest.main()

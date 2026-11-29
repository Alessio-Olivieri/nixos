"""Offline tests: test_worker_pause.py [--source PATCHED_DIR] [--with-upstream].

No sockets, compositor, systemd, GPU, guest assets or existing reports are used.
"""
import argparse
from contextlib import nullcontext
import copy
import importlib.util
import json
import os
from pathlib import Path
import runpy
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import MagicMock, Mock, patch


PINS = dict(required_niri='/nix/store/candidate/bin/niri', required_niri_config='/nix/store/config',
            host_display='/nix/store/candidate/bin/precision-host-display')
source = None


def setUpModule():
    global controller, qualifier
    directory = source
    if directory is None:
        maintenance = Path(__file__).resolve().parents[1]
        work = tempfile.TemporaryDirectory()
        unittest.addModuleCleanup(work.cleanup)
        directory = Path(work.name)
        for name in ('controller.py', 'qualification.py'):
            shutil.copyfile(maintenance.parent / 'modules/precision-windows' / name, directory / name)
        subprocess.run(['patch', '--batch', '--forward', '--fuzz=0', '-p1',
                        '-i', maintenance / 'egl-preflight-pause.patch'], cwd=directory, check=True)
    with patch.object(Path, 'read_text', return_value='{}'):
        controller = runpy.run_path(str(directory / 'controller.py'), run_name='controller_test')
    qualifier = runpy.run_path(str(directory / 'qualification.py'))


class WorkerPauseTests(unittest.TestCase):
    def setUp(self):
        self.addCleanup((root := tempfile.TemporaryDirectory()).cleanup)
        self.root = Path(root.name)
        self.snapshot = dict(backend='niri', niriPid=42, shellPid=42, bootId='boot', startTime='100',
                             niriInvocation='ab'*16, niriConfig=PINS['required_niri_config'],
                             niriSocket='/run/user/1001/test.sock', layoutDetached=False)
        self.config = PINS | dict(gaming_enabled=True, niri_gaming_enabled=True, systemctl='mock')
        self.scope = controller['qualification_session'].__globals__
        self.identify = Mock(return_value=['boot', '100'])
        self.enterContext(patch.dict(self.scope, CONFIG=self.config, STATE=self.root,
                                    RUNTIME=self.root, ASSETS=self.root, process_identity=self.identify))
        self.sock = MagicMock()
        self.sock.__enter__.return_value = self.sock
        self.sock.getsockopt.return_value = struct.pack('3i', 42, 1001, 202)
        self.sock.recv.side_effect = [b'P', BlockingIOError(), BlockingIOError()]
        self.connect = self.enterContext(patch.object(socket, 'socket', return_value=self.sock))
        self.exe = self.enterContext(patch.object(os, 'readlink', return_value=PINS['required_niri']))

    def test_scoped_verified_one_byte_lease(self):
        original = copy.deepcopy(self.snapshot)
        with controller['worker_pause'](self.snapshot):
            self.sock.__exit__.assert_not_called()
            self.sock.connect.assert_called_once_with(b'\0precision-egl-pause-1001-42')
            self.sock.getsockopt.assert_called_once_with(socket.SOL_SOCKET, socket.SO_PEERCRED,
                                                        struct.calcsize('3i'))
        self.connect.assert_called_once_with(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.__exit__.assert_called_once()
        self.sock.sendall.assert_not_called()
        self.assertEqual(self.snapshot, original)

    def test_refuses_bad_peer_before_reading_ack(self):
        for pid, uid in ((43, 1001), (42, 0)):
            self.sock.getsockopt.return_value = struct.pack('3i', pid, uid, 0)
            with self.assertRaisesRegex(RuntimeError, 'peer'), controller['worker_pause'](self.snapshot):
                self.fail('owner check entered')
        self.sock.recv.assert_not_called()
        self.assertEqual(self.sock.__exit__.call_count, 2)

    def test_missing_socket_eof_timeout_unexpected_ack_and_extra_byte(self):
        for recv in ([b''], [b'E'], [TimeoutError()], [b'P', b'P'], [b'P', b'']):
            self.sock.recv.side_effect = recv
            with self.assertRaises((RuntimeError, OSError)), controller['worker_pause'](self.snapshot):
                self.fail('owner check entered')
        self.sock.connect.side_effect = ConnectionRefusedError()
        with self.assertRaises(OSError), controller['worker_pause'](self.snapshot):
            self.fail('failed open')
        self.assertEqual(self.sock.__exit__.call_count, 6)

    def test_drop_during_inspection_or_reused_pid_fails_before_detach(self):
        self.sock.recv.side_effect = [b'P', BlockingIOError(), b'']
        with self.assertRaisesRegex(RuntimeError, 'closed'), controller['worker_pause'](self.snapshot):
            pass
        self.sock.recv.side_effect = [b'P', BlockingIOError()]
        with self.assertRaisesRegex(RuntimeError, 'changed'), controller['worker_pause'](self.snapshot):
            self.identify.return_value = ['boot', '101']
        self.assertEqual(self.sock.__exit__.call_count, 2)

    def test_one_acquisition_deadline_and_interrupt_closes_lease(self):
        with patch.object(self.scope['time'], 'monotonic', side_effect=[100, 105, 108]), \
                self.assertRaisesRegex(RuntimeError, 'acknowledge'), controller['worker_pause'](self.snapshot):
            self.fail('accepted late ACK')
        self.assertEqual([call.args[0] for call in self.sock.settimeout.call_args_list], [8, 3])
        self.sock.recv.side_effect = [b'P', BlockingIOError()]
        with self.assertRaises(KeyboardInterrupt), controller['worker_pause'](self.snapshot):
            raise KeyboardInterrupt
        self.assertEqual(self.sock.__exit__.call_count, 2)

    def test_still_busy_worker_or_inspection_error_never_detaches(self):
        owners = [{'name': 'isolated-egl-worker', 'pids': [99], 'kind': 'application', 'pid_count': 1}]
        for failure in (False, True):
            self.sock.recv.side_effect = [b'P', BlockingIOError()]
            self.sock.__exit__.reset_mock()
            def inspect(action):
                self.assertEqual(action, 'inspect')
                self.sock.__exit__.assert_not_called()
                if failure:
                    raise RuntimeError('inspect failed')
                return json.dumps({'owners': owners})
            with patch.dict(self.scope, gpu=inspect, host_display=Mock(side_effect=AssertionError('detach'))), \
                    patch('subprocess.check_output', return_value='7\n'), self.assertRaises(RuntimeError):
                controller['detach_host_hdmi'](self.snapshot)
            self.sock.__exit__.assert_called_once()
            self.assertFalse(any(self.root.iterdir()))
            self.assertFalse(self.snapshot['layoutDetached'])

    def test_successful_preflight_releases_lease_before_detach_and_zero_owner_scan(self):
        order = []
        def display(action, snapshot):
            self.sock.__exit__.assert_called_once()
            self.assertTrue(snapshot['layoutDetached'])
            order.append(action)
        def inspect(action):
            order.append(action)
            if len(order) == 1:
                self.sock.__exit__.assert_not_called()
            else:
                self.sock.__exit__.assert_called_once()
            return '{"owners":[]}'
        with patch.dict(self.scope, gpu=inspect, host_display=display), \
                patch('subprocess.check_output', return_value='7\n'):
            controller['detach_host_hdmi'](self.snapshot)
        self.assertEqual(order, ['inspect', 'detach', 'inspect'])

    def test_gnome_never_opens_pause_socket_or_requires_niri_report(self):
        self.exe.return_value = '/nix/store/mutter/bin/gnome-shell'
        with patch.dict(self.scope, host_display=Mock(side_effect=AssertionError('early GNOME snapshot'))):
            self.assertIsNone(controller['niri_gaming_preflight'](31))
        with controller['worker_pause']({'shellPid': 3}):
            pass
        with patch.dict(self.scope, host_display=Mock(return_value=self.snapshot)), \
                self.assertRaisesRegex(RuntimeError, 'unqualified'):
            controller['detach_host_hdmi'](expecting_gnome=True)
        self.connect.assert_not_called()

    def qualify(self, *, ack=True, busy=False):
        action = qualifier['qualify_niri']
        scope = action.__globals__
        initial = True
        def display(action, snapshot=None):
            if action == 'snapshot':
                return copy.deepcopy(self.snapshot)
            self.sock.__exit__.assert_called_once()
            return {'restored': True, 'ack': 'rtx-card-reopened' if ack else None}
        def inspect(*args, **kwargs):
            nonlocal initial
            if initial:
                self.sock.__exit__.assert_not_called()
                initial = False
            else:
                self.sock.__exit__.assert_called_once()
            return {'drivers': qualifier['LINUX_DRIVERS'], 'owners': [
                {'name': 'worker', 'kind': 'application', 'pids': [99]}] if busy else []}
        with patch.dict(self.scope, external_vm_running=lambda: False, host_display=display), \
                patch.dict(scope, inspect_linux=inspect), \
                patch('subprocess.run', return_value=Mock(returncode=0, stdout='7\n')):
            return action(self.scope, lambda config: 42)

    def test_qualified_report_roundtrips_and_rejects_all_stale_identity_fields(self):
        report = self.qualify()
        verify = controller['require_qualification']
        verify(self.snapshot, 42)
        with self.assertRaisesRegex(RuntimeError, 'process'):
            verify(self.snapshot, 43)
        path = self.root / 'niri-handoff-check.json'
        for key in report['qualificationSession']:
            with self.subTest(key=key):
                stale = copy.deepcopy(report)
                stale['qualificationSession'][key] = 'stale'
                path.write_text(json.dumps(stale))
                with self.assertRaisesRegex(RuntimeError, 'qualify-niri'):
                    verify(self.snapshot, 42)
        for changed in ({'state': 'failed'}, {'restoreAck': None}, {'restored': 1}, {'error': 'failure'},
                        {'displayRestored': False}, {'linuxDriversVerified': False}, {'ownersAfterRelease': None},
                        {'guestStarted': True}, {'gpuTransferred': True}, {'qualificationSession': None}):
            path.write_text(json.dumps(report | changed))
            with self.subTest(changed=changed), self.assertRaisesRegex(RuntimeError, 'qualify-niri'):
                verify(self.snapshot, 42)

    def test_qualification_busy_preserves_prior_evidence(self):
        path = self.root / 'niri-handoff-check.json'
        path.write_text('prior evidence')
        with self.assertRaisesRegex(RuntimeError, 'worker'):
            self.qualify(busy=True)
        self.assertEqual(path.read_text(), 'prior evidence')
        self.sock.__exit__.assert_called_once()
        self.assertFalse((self.root / 'linux-displays-before-gaming.json').exists())

    def test_missing_restore_ack_cannot_certify_and_keeps_recovery_gate(self):
        with self.assertRaisesRegex(RuntimeError, 're-open'):
            self.qualify(ack=False)
        self.assertEqual(json.loads((self.root / 'status.json').read_text())['state'], 'display-recovery-failed')
        self.assertTrue(json.loads((self.root / 'linux-displays-before-gaming.json').read_text())['layoutDetached'])

    def test_no_pass_before_real_gaming_does_not_mutate_evidence_or_prepare(self):
        for name in ('disk.qcow2', 'OVMF_VARS.fd', 'tpm2-00.permall'):
            (self.root / name).touch()
        previous = '{"state":"stopped","keep":1}'
        (self.root / 'status.json').write_text(previous)
        forbidden = Mock(side_effect=AssertionError('entered handoff or launched a guest'))
        with patch.dict(self.scope, host_display=Mock(return_value=self.snapshot), external_vm_running=lambda: False,
                        gpu=forbidden, detach_host_hdmi=forbidden), \
                patch('runpy.run_path', return_value={'verify': lambda config: 42}), \
                patch('resource.getrlimit', return_value=(32*1024**3, 32*1024**3)), \
                patch.object(Path, 'is_char_device', return_value=True), patch('subprocess.Popen', forbidden):
            for bad in (None, '', '{"state":"passed"}'):
                if bad is not None:
                    (self.root / 'niri-handoff-check.json').write_text(bad)
                with self.assertRaisesRegex(RuntimeError, 'qualify-niri'):
                    controller['run']('gaming')
                self.assertEqual((self.root / 'status.json').read_text(), previous)
        self.connect.assert_not_called()
        forbidden.assert_not_called()


def with_upstream(suite, loader, directory):
    # Keep upstream test cases/expectations intact; supply just the new external
    # lease, certification, and positive restore-reply doubles for their mocks.
    def load(name):
        spec = importlib.util.spec_from_file_location(name, directory / 'tests' / (name + '.py'))
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module

    class ControllerRegressions(load('test_controller').OfflineControllerTests):
        def setUp(self):
            super().setUp()
            scope = self.function.__globals__
            self.enterContext(patch.dict(scope, worker_pause=lambda snap: nullcontext(),
                                         niri_gaming_preflight=lambda pid: scope['host_display']('snapshot')))

    class QualificationRegressions(load('test_qualification').QualificationTests):
        def setUp(self):
            super().setUp()
            self.config.update(PINS)
            scope = self.real_controller['qualification_session'].__globals__
            self.enterContext(patch.dict(scope, CONFIG=self.config))
            self.controller.update(qualification_session=self.real_controller['qualification_session'],
                                   worker_pause=lambda snap: nullcontext())

        def host_display(self, action, snapshot=None):
            result = super().host_display(action, snapshot)
            if action == 'restore':
                result['ack'] = 'rtx-card-reopened'
            return result

    for cls in (ControllerRegressions, QualificationRegressions):
        suite.addTests(loader.loadTestsFromTestCase(cls))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument('--source', type=Path)
    parser.add_argument('--with-upstream', action='store_true')
    args, remaining = parser.parse_known_args()
    source = args.source
    sys.argv[1:] = remaining
    if args.with_upstream:
        if not source:
            parser.error('--with-upstream needs --source with tests and looking-glass-client.ini')
        def load_tests(loader, suite, pattern):
            with_upstream(suite, loader, source)
            return suite
    unittest.main()

import contextlib
import configparser
import io
import json
from pathlib import Path
import runpy
import resource
import socket
import tempfile
import unittest
from unittest.mock import patch
from unittest.mock import Mock


class OfflineControllerTests(unittest.TestCase):
    def test_capture_config_uses_right_ctrl_without_automatic_capture(self):
        settings = configparser.ConfigParser()
        settings.read(Path(__file__).parents[1] / 'looking-glass-client.ini')
        self.assertEqual(settings['input']['escapeKey'], 'KEY_RIGHTCTRL')
        self.assertTrue(settings.getboolean('input', 'grabKeyboard'))
        self.assertFalse(settings.getboolean('input', 'captureOnStart'))
        self.assertFalse(settings.getboolean('input', 'captureOnFocus'))

    def test_gaming_viewer_uses_existing_spice_audio_not_failed_usb_audio(self):
        function = self.controller['start_viewer']
        with patch.dict(function.__globals__, {'CONFIG': {'looking_glass': 'looking-glass'}}):
            with patch('subprocess.Popen') as launch:
                function('gaming')
        self.assertIn('spice:usbAudio=no', launch.call_args.args[0])

    def setUp(self):
        with patch.object(Path, 'read_text', return_value='{}'):
            self.controller = runpy.run_path(str(Path(__file__).parents[1] / 'controller.py'), run_name='controller_test')
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.function = self.controller['command']
        self.function.__globals__.update(STATE=self.root, RUNTIME=self.root)

    def test_gaming_run_holds_sleep_guard_until_run_returns(self):
        main = self.controller['main']
        events = []
        @contextlib.contextmanager
        def guard():
            events.append('locked')
            try:
                yield
            finally:
                events.append('released')
        def run(mode):
            self.assertEqual(events, ['locked'])
            events.append(mode)
        with patch.dict(main.__globals__, {'run': run}):
            with patch('sys.argv', ['precision-windows', 'run', 'gaming']):
                with patch('runpy.run_path', return_value={'inhibit_sleep': guard}):
                    main()
        self.assertEqual(events, ['locked', 'gaming', 'released'])

    def test_light_run_does_not_acquire_sleep_guard(self):
        main = self.controller['main']
        run = Mock()
        with patch.dict(main.__globals__, {'run': run}):
            with patch('sys.argv', ['precision-windows', 'run', 'light']):
                with patch('runpy.run_path', side_effect=AssertionError('Light inhibited sleep')):
                    main()
        run.assert_called_once_with('light')

    def test_stale_socket_console_explains_stopped_guest(self):
        (self.root / 'status.json').write_text('{"state":"stopped"}')
        with socket.socket(socket.AF_UNIX) as stale:
            stale.bind(str(self.root / 'control.sock'))
        with self.assertRaisesRegex(RuntimeError, 'Windows is stopped'):
            self.function('console')

    def test_status_works_after_socket_removed(self):
        (self.root / 'status.json').write_text('{"state":"stopped"}')
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            self.function('status')
        self.assertEqual(json.loads(output.getvalue())['state'], 'stopped')

    def test_stale_running_status_is_not_claimed_live(self):
        (self.root / 'status.json').write_text('{"state":"running"}')
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            self.function('status')
        self.assertEqual(json.loads(output.getvalue())['state'], 'controller-unavailable')

    def test_small_memlock_refuses_before_any_handoff(self):
        with patch.dict(self.controller['run'].__globals__, {'CONFIG': {'gaming_enabled': True}}), patch.object(resource, 'getrlimit', return_value=(8388608, 8388608)):
            with patch.object(Path, 'mkdir', side_effect=AssertionError('Started setup before memlock check')):
                with self.assertRaisesRegex(RuntimeError, 'NVIDIA has not been detached'):
                    self.controller['run']('gaming')

    def test_disabled_gaming_refuses_before_setup_or_display_changes(self):
        with patch.object(Path, 'mkdir', side_effect=AssertionError('State mutated')):
            with patch('subprocess.run', side_effect=AssertionError('Process launched')):
                with self.assertRaisesRegex(RuntimeError, 'Gaming is disabled'):
                    self.controller['run']('gaming')

    def test_failed_guest_status_remains_visible(self):
        (self.root / 'status.json').write_text('{"state":"guest-failed","qemu_exit":1}')
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            self.function('status')
        self.assertEqual(json.loads(output.getvalue())['state'], 'guest-failed')

    def test_returning_gpu_reports_live_transition_without_control_socket(self):
        (self.root / 'status.json').write_text(json.dumps({'state':'returning-nvidia','pid':123,'process_identity':['boot','42']}))
        output = io.StringIO()
        with patch.dict(self.function.__globals__, {'process_identity': lambda pid: ['boot','42']}):
            with contextlib.redirect_stdout(output):
                self.function('status')
        self.assertEqual(json.loads(output.getvalue())['state'], 'returning-nvidia')

    def test_reused_pid_cannot_validate_old_controller(self):
        (self.root / 'status.json').write_text(json.dumps({'state':'returning-nvidia','pid':123,'process_identity':['old-boot','42']}))
        output = io.StringIO()
        with patch.dict(self.function.__globals__, {'process_identity': lambda pid: ['new-boot','42']}):
            with contextlib.redirect_stdout(output):
                self.function('status')
        self.assertEqual(json.loads(output.getvalue())['state'], 'controller-unavailable')

    def test_missing_calculator_never_sends_attach(self):
        action = self.controller['calculator_action']
        request = Mock()
        with patch.dict(action.__globals__, {'calculators': lambda: {}, 'rpc': request}):
            with self.assertRaisesRegex(RuntimeError, 'no longer connected'):
                action('3:5')
        request.assert_not_called()

    def test_calculator_attach_is_constrained_to_selected_identity(self):
        action = self.controller['calculator_action']
        request = Mock()
        with patch.dict(action.__globals__, {'calculators': lambda: {'3:5': (3, 5)}, 'rpc': request}):
            with patch('os.access', return_value=True):
                action('3:5')
        properties = request.call_args.args[2]
        self.assertEqual((properties['hostbus'], properties['hostaddr']), (3, 5))
        self.assertEqual((properties['vendorid'], properties['productid']), (0x0451, 0xe022))

    def test_cancelled_usb_chooser_does_not_connect(self):
        choose = self.controller['choose_calculator']
        command = Mock()
        with patch.dict(choose.__globals__, {'CONFIG': {'chooser': 'zenity'}, 'calculators': lambda: {'3:5': (3, 5)}, 'command': command}):
            with patch('subprocess.run', return_value=Mock(returncode=1, stdout='')):
                choose()
        command.assert_not_called()

    def test_both_modes_automatically_forward_only_known_usb_models(self):
        function = self.controller['qemu_arguments']
        with patch.dict(function.__globals__, {'CONFIG': {'qemu': 'qemu', 'firmware': 'firmware'}}):
            for mode in ('light', 'gaming'):
                devices = [arg for arg in function(mode) if arg.startswith('usb-host,')]
                self.assertEqual(devices, [
                    'usb-host,id=ti-nspire,bus=spicepass.0,vendorid=0x0451,productid=0xe022',
                ])

    def test_two_controllers_attach_to_distinct_current_addresses(self):
        action = self.controller['sync_dualshocks']
        request = Mock(return_value=[])
        with patch.dict(action.__globals__, {'dualshock_devices': lambda: {(3, 9), (3, 11)}, 'rpc': request}):
            action()
        additions = [call.args[2] for call in request.call_args_list if call.args[1] == 'device_add']
        self.assertEqual([(x['hostbus'], x['hostaddr']) for x in additions], [(3, 9), (3, 11)])
        self.assertEqual(len({x['id'] for x in additions}), 2)
        self.assertTrue(all((x['vendorid'], x['productid']) == (0x054c, 0x09cc) for x in additions))

    def test_controller_reconciliation_preserves_present_assignments(self):
        action = self.controller['sync_dualshocks']
        request = Mock(side_effect=[[{'name': 'ps4-controller-1'}, {'name': 'ps4-controller-2'}], 3, 11, 3, 9])
        with patch.dict(action.__globals__, {'dualshock_devices': lambda: {(3, 9), (3, 11)}, 'rpc': request}):
            action()
        self.assertTrue(all(call.args[1] in ('qom-list', 'qom-get') for call in request.call_args_list))

    def test_disconnected_controller_is_removed_before_slot_reuse(self):
        action = self.controller['sync_dualshocks']
        request = Mock(side_effect=[[{'name': 'ps4-controller-1'}], 3, 9, {}])
        with patch.dict(action.__globals__, {'dualshock_devices': lambda: {(1, 5)}, 'rpc': request}):
            action()
        self.assertEqual(request.call_args.args[1:3], ('device_del', {'id': 'ps4-controller-1'}))

    def test_no_connected_controller_never_attaches(self):
        action = self.controller['sync_dualshocks']
        request = Mock(return_value=[])
        with patch.dict(action.__globals__, {'dualshock_devices': lambda: set(), 'rpc': request}):
            action()
        self.assertEqual(request.call_count, 1)

    def test_enable_auto_does_not_duplicate_existing_device(self):
        action = self.controller['calculator_action']
        request = Mock(return_value=[{'name': 'ti-nspire'}])
        with patch.dict(action.__globals__, {'rpc': request}):
            action('auto')
        self.assertEqual(request.call_count, 1)

    def test_enable_auto_has_no_stale_address_constraint(self):
        action = self.controller['calculator_action']
        request = Mock(return_value=[])
        with patch.dict(action.__globals__, {'rpc': request}):
            action('auto')
        self.assertEqual(request.call_args.args[2], {
            'driver': 'usb-host', 'id': 'ti-nspire', 'bus': 'spicepass.0',
            'vendorid': 0x0451, 'productid': 0xe022})

    def test_only_exact_compositor_pid_is_exempt_from_display_preflight(self):
        apps = [{'name': 'GNOME', 'kind': 'application', 'pids': [42], 'pid_count': 1},
                {'name': 'Ollama', 'kind': 'application', 'pids': [43], 'pid_count': 1}]
        self.assertEqual(self.controller['non_compositor_owners'](apps, 42), [apps[1]])

    def test_grouped_or_truncated_owner_list_is_never_exempt(self):
        apps = [{'name': 'GNOME', 'kind': 'application', 'pids': [42], 'pid_count': 65}]
        self.assertEqual(self.controller['non_compositor_owners'](apps, 42), apps)

    def test_niri_releases_gpu_even_without_an_external_output(self):
        action = self.controller['detach_host_hdmi']
        snapshot = {'backend': 'niri', 'shellPid': 42, 'outputs': {'eDP-1': {}},
                    'layoutDetached': False}
        monitor = Mock(side_effect=[snapshot, {'changed': True}])
        inspect = Mock(side_effect=[json.dumps({'owners': []}), json.dumps({'owners': []})])
        with patch.dict(action.__globals__, {'host_display': monitor, 'gpu': inspect}):
            with patch('subprocess.check_output', return_value='1690\n'):
                result = action()
        monitor.assert_any_call('detach', result)
        self.assertTrue(result['layoutDetached'])
        self.assertTrue((self.root / 'linux-displays-before-gaming.json').is_file())

    def test_niri_recovery_restores_detached_include_without_stale_snapshot(self):
        action = self.controller['recover_host_display']
        snapshot = {'backend': 'niri', 'layoutDetached': True, 'shellPid': 42}
        monitor = Mock(return_value={'restored': True})
        with patch.dict(action.__globals__, {'host_display': monitor}):
            action(snapshot)
        monitor.assert_called_once_with('restore', snapshot)

    def test_failed_pre_vm_restore_remains_persistent_through_run_cleanup(self):
        assets = self.root / 'assets'
        assets.mkdir()
        for name in ('disk.qcow2', 'OVMF_VARS.fd', 'tpm2-00.permall'):
            (assets / name).touch()
        snapshot = {'backend': 'niri', 'shellPid': 42, 'outputs': {'eDP-1': {}},
                    'layoutDetached': False}
        monitor = Mock(side_effect=[snapshot, {'changed': True}, RuntimeError('restore failed')])
        inspect = Mock(side_effect=[json.dumps({'owners': []}), RuntimeError('owner scan failed')])
        notifications = Mock()
        action = self.controller['run']
        with patch.dict(action.__globals__, {
            'CONFIG': {'gaming_enabled': True}, 'ASSETS': assets,
            'host_display': monitor, 'gpu': inspect, 'notify': notifications,
            'external_vm_running': lambda: False,
        }), patch.object(Path, 'is_char_device', return_value=True), \
             patch('resource.getrlimit', return_value=(resource.RLIM_INFINITY, resource.RLIM_INFINITY)), \
             patch('runpy.run_path', return_value={'verify': Mock(return_value=42)}), \
             patch('signal.signal'), patch('subprocess.check_output', return_value='1690\n'), \
             patch('subprocess.Popen') as launch:
            with self.assertRaisesRegex(RuntimeError, 'restore failed'):
                action('gaming')
            saved = json.loads((self.root / 'status.json').read_text())
            self.assertEqual(saved['state'], 'display-recovery-failed')
            self.assertEqual(saved['display_recovery'], 'failed')
            self.assertIn('owner scan failed', saved['error'])
            self.assertIn('restore failed', saved['error'])
            self.assertTrue(json.loads((self.root / 'linux-displays-before-gaming.json').read_text())['layoutDetached'])
            with self.assertRaisesRegex(RuntimeError, 'Previous Linux GPU/display recovery failed'):
                action('gaming')
            launch.assert_not_called()
        self.assertEqual([call.args[0] for call in monitor.call_args_list], ['snapshot', 'detach', 'restore'])
        self.assertTrue(notifications.call_args.args[1])
        self.assertIn('display recovery failed', notifications.call_args.args[0])

    def test_handoff_failure_restored_successfully_clears_durable_pending_flag(self):
        snapshot = {'backend': 'niri', 'shellPid': 42, 'outputs': {'eDP-1': {}}}
        monitor = Mock(side_effect=[snapshot, RuntimeError('detach failed'), {'restored': True}])
        action = self.controller['detach_host_hdmi']
        with patch.dict(action.__globals__, {
            'host_display': monitor, 'gpu': Mock(return_value=json.dumps({'owners': []})),
        }), patch('subprocess.check_output', return_value='1690\n'):
            with self.assertRaisesRegex(RuntimeError, 'detach failed'):
                action()
        saved = json.loads((self.root / 'linux-displays-before-gaming.json').read_text())
        self.assertFalse(saved['layoutDetached'])

    def test_busy_application_prevents_even_temporary_monitor_changes(self):
        action = self.controller['detach_host_hdmi']
        monitor = Mock(return_value={'shellPid': 42})
        inspect = Mock(return_value=json.dumps({'owners': [
            {'name': 'Ollama', 'kind': 'application', 'pids': [43]}]}))
        with patch.dict(action.__globals__, {'host_display': monitor, 'gpu': inspect}):
            with patch('subprocess.check_output', return_value='1690\n'):
                with self.assertRaisesRegex(RuntimeError, 'Ollama.*43'):
                    action()
        monitor.assert_called_once_with('snapshot')
        inspect.assert_called_once_with('inspect')

    def test_only_actual_logind_and_pid1_duplicates_are_allowed_before_detach(self):
        apps = [{'name': 'systemd', 'kind': 'application', 'pids': [1]},
                {'name': 'systemd-logind', 'kind': 'application', 'pids': [1690]},
                {'name': 'systemd-logind', 'kind': 'application', 'pids': [9999]}]
        self.assertEqual(self.controller['non_compositor_owners'](apps, 42, 1690), [apps[2]])

    def test_xwayland_is_not_exempt_from_gpu_ownership(self):
        apps = [{'name': 'Xwayland', 'kind': 'application', 'pids': [23758]}]
        self.assertEqual(self.controller['non_compositor_owners'](apps, 23329, 1690), apps)

    def test_shutdown_does_not_contact_already_stopped_guest(self):
        action = self.controller['request_guest_shutdown']
        request = Mock()
        with patch.dict(action.__globals__, {'rpc': request}):
            self.assertFalse(action(Mock(poll=Mock(return_value=0))))
        request.assert_not_called()

    def test_clean_exit_during_shutdown_request_is_not_failure(self):
        action = self.controller['request_guest_shutdown']
        with patch.dict(action.__globals__, {'rpc': Mock(side_effect=FileNotFoundError('QMP closed'))}):
            self.assertFalse(action(Mock(poll=Mock(side_effect=[None, 0]))))

    def test_shutdown_request_error_keeps_live_guest_failure_visible(self):
        action = self.controller['request_guest_shutdown']
        with patch.dict(action.__globals__, {'rpc': Mock(side_effect=ConnectionRefusedError('QMP failed'))}):
            with self.assertRaisesRegex(ConnectionRefusedError, 'QMP failed'):
                action(Mock(poll=Mock(return_value=None)))

    def test_shutdown_request_sent_once_to_live_guest(self):
        action = self.controller['request_guest_shutdown']
        request = Mock()
        with patch.dict(action.__globals__, {'rpc': request}):
            self.assertTrue(action(Mock(poll=Mock(return_value=None))))
        request.assert_called_once_with(self.root / 'qmp.sock', 'system_powerdown', qmp=True)

    def test_display_failure_cannot_be_overwritten_by_cuda_success(self):
        action = self.controller['finish_status']
        state = {'gpu_recovery': 'passed'}
        with patch.dict(action.__globals__, {'recover_host_display': Mock(side_effect=RuntimeError('GNOME disappeared'))}):
            message, critical = action(state, Mock(returncode=0), True, {'shellPid': 42})
        self.assertEqual(state['state'], 'display-recovery-failed')
        self.assertEqual(state['qemu_exit'], 0)
        self.assertEqual(state['gpu_recovery'], 'passed')
        self.assertEqual(state['display_recovery'], 'failed')
        self.assertIn('GNOME disappeared', message)
        self.assertTrue(critical)
        self.assertNotIn('available to Linux', message)

    def test_display_failure_status_survives_controller_exit(self):
        (self.root / 'status.json').write_text('{"state":"display-recovery-failed","qemu_exit":0}')
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            self.function('status')
        self.assertEqual(json.loads(output.getvalue())['state'], 'display-recovery-failed')
        with self.assertRaisesRegex(RuntimeError, 'Do not retry Gaming'):
            self.function('console')

    def test_replaced_session_is_rejected_even_without_hdmi_detach(self):
        action = self.controller['recover_host_display']
        snapshot = {'shellPid': 42, 'displayOwner': ':1.7', 'displayBusId': 'old', 'layoutDetached': False}
        current = dict(snapshot, shellPid=99, displayBusId='new')
        monitor = Mock(return_value=current)
        with patch.dict(action.__globals__, {'host_display': monitor}):
            with self.assertRaisesRegex(RuntimeError, 'session was not preserved'):
                action(snapshot)
        monitor.assert_called_once_with('snapshot')

    def test_same_session_without_detach_does_not_apply_layout(self):
        action = self.controller['recover_host_display']
        snapshot = {'shellPid': 42, 'displayOwner': ':1.7', 'displayBusId': 'same', 'layoutDetached': False}
        monitor = Mock(return_value=snapshot)
        with patch.dict(action.__globals__, {'host_display': monitor}):
            action(snapshot)
        monitor.assert_called_once_with('snapshot')

    def test_clean_display_recovery_preserves_guest_error(self):
        action = self.controller['finish_status']
        state = {}
        with patch.dict(action.__globals__, {'recover_host_display': Mock()}):
            message, critical = action(state, Mock(returncode=1), True, {'shellPid': 42})
        self.assertEqual(state['state'], 'guest-failed')
        self.assertEqual(state['display_recovery'], 'passed')
        self.assertTrue(critical)
        self.assertIn('error 1', message)

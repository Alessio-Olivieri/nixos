"""No-guest handoff behavior with real temporary state and mocked OS devices."""
import contextlib
import copy
import fcntl
import importlib.util
import io
import json
from pathlib import Path
import resource
import runpy
import signal
import subprocess
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch


SOURCE = Path(__file__).resolve().parents[1]
LINUX_DRIVERS = {"0000:01:00.0": "nvidia", "0000:01:00.1": "snd_hda_intel"}
COMPOSITOR = {"name": "niri", "kind": "application", "pids": [42], "pid_count": 1}


class QualificationTests(unittest.TestCase):
    def setUp(self):
        spec = importlib.util.spec_from_file_location("qualification_under_test", SOURCE / "qualification.py")
        self.module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.module)
        with patch.object(Path, "read_text", return_value="{}"):
            self.real_controller = runpy.run_path(str(SOURCE / "controller.py"), run_name="controller_test")
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.state = self.root / "state"
        self.state.mkdir()
        self.assets = self.root / "windows-11"
        self.assets.mkdir()
        for name in ("disk.qcow2", "OVMF_VARS.fd", "tpm2-00.permall"):
            (self.assets / name).write_bytes(("keep " + name).encode())
        self.original_assets = {p.name: p.read_bytes() for p in self.assets.iterdir()}
        self.before = {
            "backend": "niri", "niriPid": 42, "shellPid": 42,
            "bootId": "boot", "startTime": "123", "niriInvocation": "a" * 32,
            "niriConfig": "/nix/store/reviewed-config.kdl", "niriSocket": "/run/user/1001/niri.sock",
            "outputs": {"eDP-1": {"current_mode": 0, "logical": {"x": 0, "y": 0}}},
            "runtimeOriginal": "// original empty include\n", "layoutDetached": False,
        }
        self.previous = {"mode": "light", "state": "stopped", "keep": "previous evidence"}
        self.write_json("status.json", self.previous)
        self.events = []
        self.phase = "initial"
        self.before_owners = [copy.deepcopy(COMPOSITOR)]
        self.released_owners = []
        self.before_drivers = dict(LINUX_DRIVERS)
        self.after_drivers = dict(LINUX_DRIVERS)
        self.detach_error = None
        self.restore_error = None
        self.detach_signal = None
        self.inspect_timeouts = set()
        self.clock = 100.0
        self.signals = {number: signal.SIG_DFL for number in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP)}
        self.verify = Mock(return_value=42)
        self.external_vm = Mock(return_value=False)
        self.config = {
            "gaming_enabled": True, "niri_gaming_enabled": True,
            "gpu_helper": "/configured/bin/precision-windows-gpu", "systemctl": "/configured/bin/systemctl",
        }
        self.controller = {
            "CONFIG": self.config, "STATE": self.state, "ASSETS": self.assets,
            "host_display": self.host_display,
            "non_compositor_owners": self.real_controller["non_compositor_owners"],
            "external_vm_running": self.external_vm,
            "gpu": Mock(side_effect=AssertionError("Use only the bounded read-only inspection")),
            "run": Mock(side_effect=AssertionError("Qualification must not start Windows")),
        }

    def write_json(self, name, value):
        (self.state / name).write_text(json.dumps(value))

    def read_json(self, name):
        return json.loads((self.state / name).read_text())

    def signal_handler(self, number, handler):
        old = self.signals[number]
        self.signals[number] = handler
        return old

    def sleep(self, delay):
        self.assertGreaterEqual(delay, 0)
        self.assertLessEqual(delay, 1)
        self.clock += delay

    def process(self, arguments, **kwargs):
        self.assertIn("timeout", kwargs)
        self.assertGreater(kwargs["timeout"], 0)
        self.assertLessEqual(kwargs["timeout"], 8)
        if self.config["gpu_helper"] in arguments:
            self.assertEqual(arguments, ["/run/wrappers/bin/sudo", "-n", self.config["gpu_helper"], "inspect"])
            self.events.append("inspect:" + self.phase)
            if self.phase in self.inspect_timeouts:
                raise subprocess.TimeoutExpired(arguments, kwargs["timeout"])
            drivers = self.after_drivers if self.phase in {"restoring", "restored"} else self.before_drivers
            owners = self.released_owners if self.phase == "detached" else self.before_owners
            return SimpleNamespace(returncode=0, stdout=json.dumps({"drivers": drivers, "owners": owners}), stderr="")
        self.assertEqual(arguments[0], self.config["systemctl"])
        self.assertIn("systemd-logind.service", arguments)
        self.assertIn("--property=MainPID", arguments)
        self.assertIn("--value", arguments)
        self.events.append("logind")
        return SimpleNamespace(returncode=0, stdout="7\n", stderr="")

    def host_display(self, action, snapshot=None):
        self.events.append(action)
        if action == "snapshot":
            return copy.deepcopy(self.before)
        self.assertIn(action, {"detach", "restore"})
        self.assertEqual(snapshot["shellPid"], 42)
        if action == "detach":
            # A killed helper must leave evidence sufficient to refuse another
            # Gaming attempt and identify the original session/layout.
            saved = self.read_json("linux-displays-before-gaming.json")
            self.assertTrue(saved["layoutDetached"])
            self.assertEqual(saved["outputs"], self.before["outputs"])
            self.assertEqual(self.read_json("status.json")["state"], "qualifying-niri")
            self.assertEqual(self.read_json("niri-handoff-check.json")["state"], "running")
            self.phase = "detached"
            if self.detach_signal is not None:
                number = self.detach_signal
                self.detach_signal = None
                handler = self.signals[number]
                self.assertTrue(callable(handler))
                handler(number, None)
            if self.detach_error:
                raise self.detach_error
            return {"changed": True}
        self.phase = "restoring"
        if self.restore_error:
            raise self.restore_error
        self.phase = "restored"
        return {"restored": True, "changed": True}

    def invoke(self):
        with patch.object(self.module.subprocess, "run", side_effect=self.process), \
                patch.object(self.module.subprocess, "Popen", side_effect=AssertionError("Guest process launch")), \
                patch.object(self.module.time, "monotonic", side_effect=lambda: self.clock), \
                patch.object(self.module.time, "sleep", side_effect=self.sleep), \
                patch.object(self.module.signal, "getsignal", side_effect=lambda number: self.signals[number]), \
                patch.object(self.module.signal, "signal", side_effect=self.signal_handler), \
                contextlib.redirect_stdout(io.StringIO()):
            return self.module.qualify_niri(self.controller, self.verify)

    def assert_no_handoff(self):
        self.assertNotIn("detach", self.events)
        self.assertNotIn("restore", self.events)
        self.assertFalse((self.state / "linux-displays-before-gaming.json").exists())

    def test_success_releases_then_restores_without_guest_or_gpu_transfer(self):
        report = self.invoke()
        self.assertEqual(report["state"], "passed")
        self.assertEqual(self.read_json("niri-handoff-check.json"), report)
        for field in ("displayRestored", "linuxDriversVerified", "restored"):
            self.assertTrue(report[field], field)
        for field in ("displayRestoreError", "linuxDriversError", "error"):
            self.assertNotIn(field, report)
        self.assertEqual(self.read_json("status.json"), self.previous)
        self.assertFalse(self.read_json("linux-displays-before-gaming.json")["layoutDetached"])
        self.assertEqual([event for event in self.events if event in {"detach", "restore"}], ["detach", "restore"])
        self.assertGreaterEqual(self.verify.call_count, 3)
        self.assertEqual({p.name: p.read_bytes() for p in self.assets.iterdir()}, self.original_assets)
        self.controller["gpu"].assert_not_called()
        self.controller["run"].assert_not_called()
        self.assertTrue(all(handler == signal.SIG_DFL for handler in self.signals.values()))

    def test_guest_assets_are_not_required_for_compositor_qualification(self):
        self.controller["ASSETS"] = self.root / "not-installed"
        self.assertEqual(self.invoke()["state"], "passed")

    def test_both_opt_ins_are_required_before_handoff(self):
        for key in ("gaming_enabled", "niri_gaming_enabled"):
            with self.subTest(key=key):
                self.config[key] = False
                with self.assertRaises(RuntimeError):
                    self.invoke()
                self.assert_no_handoff()
                self.config[key] = True

    def test_previous_failure_or_interruption_evidence_is_not_overwritten(self):
        names = ("status.json", "linux-displays-before-gaming.json", "niri-handoff-check.json")
        for state in ("display-recovery-failed", "gpu-recovery-failed", "qualifying-niri", "running"):
            with self.subTest(state=state):
                self.write_json(names[0], {"state": state, "error": "retain this failure"})
                self.write_json(names[1], {"original": "retain snapshot"})
                self.write_json(names[2], {"state": "failed", "error": "retain report"})
                original = {name: (self.state / name).read_bytes() for name in names}
                with self.assertRaises(RuntimeError):
                    self.invoke()
                for name, content in original.items():
                    self.assertEqual((self.state / name).read_bytes(), content)
                self.assertNotIn("detach", self.events)

    def test_external_vm_prevents_handoff(self):
        self.external_vm.return_value = True
        with self.assertRaises(RuntimeError):
            self.invoke()
        self.assert_no_handoff()
        self.assertEqual(self.read_json("status.json"), self.previous)

    def test_installation_lock_excludes_concurrent_guest_use(self):
        with (self.state / "installation.lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            with self.assertRaises(RuntimeError):
                self.invoke()
        self.assert_no_handoff()

    def test_other_compositor_is_refused(self):
        self.before["backend"] = "gnome"
        with self.assertRaises(RuntimeError):
            self.invoke()
        self.assert_no_handoff()

    def test_pinned_compositor_guard_failure_prevents_mutation(self):
        self.verify.side_effect = RuntimeError("wrong pinned configuration")
        with self.assertRaisesRegex(RuntimeError, "wrong pinned configuration"):
            self.invoke()
        self.assert_no_handoff()

    def test_busy_application_prevents_handoff(self):
        self.before_owners.append({"name": "CUDA job", "kind": "application", "pids": [900], "pid_count": 1})
        with self.assertRaises(RuntimeError):
            self.invoke()
        self.assert_no_handoff()

    def test_wrong_initial_driver_prevents_mutation(self):
        self.before_drivers["0000:01:00.0"] = "vfio-pci"
        with self.assertRaises(RuntimeError):
            self.invoke()
        self.assert_no_handoff()

    def test_partial_detach_failure_still_restores_original_display(self):
        self.detach_error = RuntimeError("detach failed after changing the include")
        with self.assertRaisesRegex(RuntimeError, "detach failed"):
            self.invoke()
        self.assertEqual(self.phase, "restored")
        self.assertEqual(self.events.count("restore"), 1)
        self.assertEqual(self.read_json("niri-handoff-check.json")["state"], "failed")
        self.assertEqual(self.read_json("status.json"), self.previous)
        self.assertFalse(self.read_json("linux-displays-before-gaming.json")["layoutDetached"])

    def test_busy_after_detach_times_out_and_restores(self):
        self.released_owners = [copy.deepcopy(COMPOSITOR)]
        with self.assertRaises(RuntimeError):
            self.invoke()
        self.assertGreaterEqual(self.clock, 130)
        self.assertLessEqual(self.clock, 131)
        self.assertEqual(self.phase, "restored")
        self.assertEqual(self.read_json("status.json"), self.previous)
        self.assertEqual(self.read_json("niri-handoff-check.json")["state"], "failed")

    def test_inspector_timeout_after_detach_restores(self):
        self.inspect_timeouts.add("detached")
        with self.assertRaises(RuntimeError):
            self.invoke()
        self.assertEqual(self.phase, "restored")
        self.assertEqual(self.read_json("status.json"), self.previous)

    def test_failed_restoration_retains_snapshot_and_blocks_retry(self):
        self.restore_error = RuntimeError("original layout could not be restored")
        with self.assertRaisesRegex(RuntimeError, "restor"):
            self.invoke()
        self.assertEqual(self.read_json("status.json")["state"], "display-recovery-failed")
        self.assertTrue(self.read_json("linux-displays-before-gaming.json")["layoutDetached"])
        self.assertEqual(self.read_json("niri-handoff-check.json")["state"], "failed")
        self.assertEqual(self.events.count("restore"), 1)
        saved = {p.name: p.read_bytes() for p in self.state.glob("*.json")}
        self.restore_error = None
        with self.assertRaises(RuntimeError):
            self.invoke()
        self.assertEqual({p.name: p.read_bytes() for p in self.state.glob("*.json")}, saved)
        self.assertEqual(self.events.count("detach"), 1)

    def test_unexpected_driver_after_restore_is_a_persistent_gpu_failure(self):
        self.after_drivers["0000:01:00.1"] = "vfio-pci"
        with self.assertRaises(RuntimeError):
            self.invoke()
        self.assertEqual(self.events.count("restore"), 1)
        self.assertEqual(self.read_json("status.json")["state"], "gpu-recovery-failed")
        self.assertEqual(self.read_json("niri-handoff-check.json")["state"], "failed")

    def test_display_and_driver_cleanup_failures_preserve_both_errors(self):
        self.restore_error = RuntimeError("original display layout did not return")
        self.after_drivers["0000:01:00.1"] = "vfio-pci"
        with self.assertRaises(RuntimeError) as failure:
            self.invoke()
        report = self.read_json("niri-handoff-check.json")
        self.assertEqual(report["state"], "failed")
        self.assertEqual(report["displayRestoreError"], str(self.restore_error))
        self.assertIn("vfio-pci", report["linuxDriversError"])
        for field in ("displayRestored", "linuxDriversVerified", "restored"):
            self.assertFalse(report[field], field)
        status = self.read_json("status.json")
        self.assertEqual(status["state"], "gpu-recovery-failed")
        for detail in (report["displayRestoreError"], report["linuxDriversError"]):
            self.assertIn(detail, report["error"])
            self.assertIn(detail, status["error"])
            self.assertIn(detail, str(failure.exception))
        self.assertTrue(self.read_json("linux-displays-before-gaming.json")["layoutDetached"])
        self.assertEqual(self.events.count("restore"), 1)

    def test_changed_session_after_restore_cannot_be_reported_as_success(self):
        self.verify.side_effect = lambda *_: 99 if self.phase == "restored" else 42
        with self.assertRaises(RuntimeError):
            self.invoke()
        self.assertEqual(self.read_json("status.json")["state"], "display-recovery-failed")
        self.assertEqual(self.read_json("niri-handoff-check.json")["state"], "failed")

    def test_interrupts_during_detach_restore_before_exiting(self):
        for number in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
            with self.subTest(signal=number):
                self.detach_signal = number
                self.events.clear()
                self.phase = "initial"
                with self.assertRaises(RuntimeError):
                    self.invoke()
                self.assertEqual(self.phase, "restored")
                self.assertEqual(self.events.count("restore"), 1)
                self.assertEqual(self.read_json("status.json"), self.previous)
                self.assertTrue(all(handler == signal.SIG_DFL for handler in self.signals.values()))

    def test_qualification_dispatch_holds_sleep_inhibitor_and_never_launches_vm(self):
        events = []
        @contextlib.contextmanager
        def inhibit():
            events.append("inhibit")
            try:
                yield
            finally:
                events.append("release")
        def qualify(controller, verify):
            self.assertEqual(events, ["inhibit"])
            self.assertTrue(callable(controller["host_display"]))
            self.assertIs(verify, self.verify)
            events.append("qualify")
            return {"state": "passed"}
        def load(path, *args, **kwargs):
            name = Path(path).name
            return {
                "sleep_guard.py": {"inhibit_sleep": inhibit},
                "compositor_guard.py": {"verify": self.verify},
                "qualification.py": {"qualify_niri": qualify},
            }[name]
        main = self.real_controller["main"]
        with patch("sys.argv", ["precision-windows", "qualify-niri"]), \
                patch("runpy.run_path", side_effect=load), \
                patch("subprocess.run", side_effect=AssertionError("Started a subprocess instead of qualifier")), \
                patch("subprocess.Popen", side_effect=AssertionError("Started a guest")), \
                contextlib.redirect_stdout(io.StringIO()):
            main()
        self.assertEqual(events, ["inhibit", "qualify", "release"])

    def test_gaming_refuses_leftover_pending_qualification_before_handoff(self):
        self.write_json("status.json", {"state": "qualifying-niri", "error": "interrupted test"})
        run = self.real_controller["run"]
        host = Mock(side_effect=AssertionError("Attempted a new handoff"))
        runtime = Mock()
        runtime.mkdir.side_effect = AssertionError("Crossed the interrupted-qualification gate")
        with patch.dict(run.__globals__, {"CONFIG": self.config, "STATE": self.state,
                                        "RUNTIME": runtime, "detach_host_hdmi": host}), \
                patch.object(resource, "getrlimit", return_value=(20 * 1024**3, 20 * 1024**3)), \
                patch("runpy.run_path", return_value={"verify": self.verify}):
            with self.assertRaisesRegex(RuntimeError, "qualif"):
                run("gaming")
        host.assert_not_called()
        self.assertEqual(self.read_json("status.json")["state"], "qualifying-niri")

    def test_light_refuses_unrecovered_qualification_and_preserves_evidence(self):
        run = self.real_controller["run"]
        runtime = Mock()
        runtime.mkdir.side_effect = AssertionError("Crossed the recovery gate")
        for state in ("qualifying-niri", "display-recovery-failed", "gpu-recovery-failed"):
            with self.subTest(state=state):
                self.write_json("status.json", {"state": state, "error": "retain recovery detail"})
                self.write_json("linux-displays-before-gaming.json", {"original": "retain layout"})
                self.write_json("niri-handoff-check.json", {"state": "failed", "error": "retain report"})
                names = ("status.json", "linux-displays-before-gaming.json", "niri-handoff-check.json")
                evidence = {name: (self.state / name).read_bytes() for name in names}
                with patch.dict(run.__globals__, {"CONFIG": self.config, "STATE": self.state,
                                                "RUNTIME": runtime}), \
                        patch("subprocess.Popen", side_effect=AssertionError("Started a guest")):
                    with self.assertRaisesRegex(RuntimeError, "qualification|recovery"):
                        run("light")
                for name, content in evidence.items():
                    self.assertEqual((self.state / name).read_bytes(), content)

    def test_gaming_rechecks_recovery_after_acquiring_installation_lock(self):
        self.assert_recovery_rechecked_after_lock("gaming")

    def test_light_rechecks_recovery_after_acquiring_installation_lock(self):
        self.assert_recovery_rechecked_after_lock("light")

    def assert_recovery_rechecked_after_lock(self, mode):
        run = self.real_controller["run"]
        for state in ("qualifying-niri", "display-recovery-failed", "gpu-recovery-failed"):
            with self.subTest(state=state):
                self.write_json("status.json", self.previous)
                self.write_json("linux-displays-before-gaming.json", {"original": "retain layout"})
                self.write_json("niri-handoff-check.json", {"state": "failed", "error": "retain details"})
                names = ("linux-displays-before-gaming.json", "niri-handoff-check.json")
                evidence = {name: (self.state / name).read_bytes() for name in names}
                competing_status = {"state": state, "error": "another helper needs recovery"}
                def acquire_after_qualification(_lock, _operation):
                    self.write_json("status.json", competing_status)
                host = Mock(side_effect=AssertionError("Attempted a new handoff"))
                external = Mock(return_value=False)
                with patch.dict(run.__globals__, {"CONFIG": self.config, "STATE": self.state,
                                "RUNTIME": self.root / "runtime", "ASSETS": self.assets,
                                "detach_host_hdmi": host, "external_vm_running": external}), \
                        patch.object(resource, "getrlimit", return_value=(20 * 1024**3, 20 * 1024**3)), \
                        patch("runpy.run_path", return_value={"verify": self.verify}), \
                        patch.object(fcntl, "flock", side_effect=acquire_after_qualification) as locked, \
                        patch.object(Path, "is_file", side_effect=AssertionError("Touched guest assets")):
                    try:
                        with self.assertRaisesRegex(RuntimeError, "qualification|recovery"):
                            run(mode)
                        locked.assert_called_once()
                    finally:
                        for call in locked.call_args_list:
                            call.args[0].close()
                external.assert_not_called()
                host.assert_not_called()
                self.assertEqual(self.read_json("status.json"), competing_status)
                for name, content in evidence.items():
                    self.assertEqual((self.state / name).read_bytes(), content)


if __name__ == "__main__":
    unittest.main()

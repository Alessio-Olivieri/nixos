"""Checks for shared session isolation, host actions and sleep decisions."""
import importlib.util
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location("trial_desktop", Path(__file__).with_name("desktop.py"))
desktop = importlib.util.module_from_spec(spec)
spec.loader.exec_module(desktop)


class TrialDesktopTests(unittest.TestCase):
    def test_gnome_invocation_does_not_start_trial_services(self):
        with patch.dict(os.environ, {"XDG_CURRENT_DESKTOP": "GNOME", "NIRI_SOCKET": "/stale/socket"}, clear=True), patch.object(desktop.sys, "argv", ["niri-trial-desktop", "lock"]), patch.object(desktop, "run") as command:
            self.assertEqual(desktop.main(), 1)
        command.assert_not_called()

    def test_lock_failure_prevents_manual_sleep(self):
        with patch.object(desktop, "choose", side_effect=["Hibernate", "Confirm"]), patch.object(desktop, "lock", side_effect=RuntimeError("lock failed")), patch.object(desktop, "run") as command:
            with self.assertRaisesRegex(RuntimeError, "lock failed"):
                desktop.power()
        command.assert_not_called()

    def test_on_ac_or_unknown_power_no_idle_hibernate(self):
        root = Path("/virtual-power")
        supplies = [root / "BAT1"]
        with patch.object(Path, "iterdir", return_value=supplies), \
             patch.object(Path, "read_text", side_effect=["Battery", "Discharging"]), \
             patch.object(Path, "exists", return_value=False):
            self.assertTrue(desktop.on_battery(root))

        supplies.append(root / "AC")
        with patch.object(Path, "iterdir", return_value=supplies), \
             patch.object(Path, "read_text", side_effect=["Battery", "Discharging", "Mains", "1"]), \
             patch.object(Path, "exists", side_effect=[False, True]):
            self.assertFalse(desktop.on_battery(root))
        with patch.object(desktop, "on_battery", return_value=False), patch.object(desktop.subprocess, "run") as command:
            desktop.idle_hibernate()
        command.assert_not_called()

    def test_manual_hibernation_waits_for_lock_and_preserves_inhibitors(self):
        calls = []
        with patch.object(desktop, "lock", side_effect=lambda: calls.append("locked")), \
             patch.object(desktop, "run", side_effect=lambda *a, **k: calls.append(a)):
            desktop.hibernate()
        self.assertEqual(calls, ["locked", ("systemctl", "--check-inhibitors=yes", "hibernate")])
        with patch.object(desktop, "lock", side_effect=RuntimeError("lock failed")), \
             patch.object(desktop, "run") as command:
            with self.assertRaisesRegex(RuntimeError, "lock failed"):
                desktop.hibernate()
        command.assert_not_called()

    def test_gpu_stale_state_and_escaped_tooltip(self):
        data = {"updated_at": 100, "state": "intel", "detail": "<device>", "applications": [{"name": "<app>"}]}
        status = desktop.gpu_status(data, now=110)
        self.assertEqual(status["text"], "Integrated")
        self.assertIn("&lt;app&gt;", status["tooltip"])
        self.assertEqual(desktop.gpu_status(data, now=130)["class"], "stale")


class HostAdapterTests(unittest.TestCase):
    def setUp(self):
        env = patch.dict(os.environ, {}, clear=True)
        env.start()
        self.addCleanup(env.stop)

    def settings_file(self, root, **settings):
        path = Path(root) / "host.json"
        path.write_text(json.dumps(settings))
        return patch.dict(os.environ, {"NIRI_DESKTOP_SETTINGS": str(path)})

    def test_default_menu_has_no_host_specific_controls(self):
        with patch.object(desktop, "choose", return_value="Cancel") as choose:
            desktop.settings()
        options = choose.call_args.args[1]
        self.assertFalse(any("Windows" in item or "Precision" in item or "charging" in item for item in options))
        self.assertFalse(any("profile" in item for item in options))

    def test_asus_menu_uses_only_asus_profile_and_vm_actions(self):
        with tempfile.TemporaryDirectory() as root, self.settings_file(
            root, integratedGpuName="AMD", powerProfileCommand=["asusctl", "profile", "next"],
            powerProfileLabel="ASUS power profile", chargingEnabled=True,
            settingsActions={"Windows VM setup": ["virt-manager", "--connect", "qemu:///system"]},
        ), patch.object(desktop, "choose", return_value="Cycle asus power profile") as choose, \
                patch.object(desktop, "run") as command:
            desktop.settings()
            command.assert_called_once_with("asusctl", "profile", "next")
            self.assertIn("Windows VM setup", choose.call_args.args[1])
            self.assertNotIn("Windows Light", choose.call_args.args[1])
            self.assertNotIn("Cycle power profile (F9)", choose.call_args.args[1])

    def test_asus_gpu_reports_amd_despite_legacy_collector_state(self):
        with tempfile.TemporaryDirectory() as root, self.settings_file(root, integratedGpuName="AMD"):
            data = {"updated_at": 100, "state": "intel", "detail": "Integrated GPU"}
            result = desktop.gpu_status(data, now=110)
        self.assertEqual(result["text"], "AMD")
        self.assertEqual(result["class"], "integrated")

    def test_precision_adapter_can_retain_existing_actions(self):
        with tempfile.TemporaryDirectory() as root, self.settings_file(
            root, integratedGpuName="Intel", powerProfileCommand=["precision-profile-next"],
            powerProfileLabel="Precision power profile", chargingEnabled=True,
            settingsActions={"Windows Light": ["precision-windows", "light"]},
        ), patch.object(desktop, "choose", return_value="Windows Light"), \
                patch.object(desktop, "run") as command:
            desktop.settings()
            command.assert_called_once_with("precision-windows", "light")
            result = desktop.gpu_status({"updated_at": 100, "state": "intel"}, now=110)
        self.assertEqual(result["text"], "Intel")

    def test_unconfigured_profile_action_does_not_run_hardware_commands(self):
        with patch.object(desktop, "notify"), patch.object(desktop, "run") as command:
            desktop.profile()
        command.assert_not_called()

    def test_invalid_host_command_is_rejected_before_execution(self):
        with tempfile.TemporaryDirectory() as root, self.settings_file(root, powerProfileCommand="asusctl profile next"), \
                patch.object(desktop, "run") as command:
            with self.assertRaisesRegex(ValueError, "argument lists"):
                desktop.profile()
        command.assert_not_called()


class BacklightTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        root = Path(self.directory.name)
        self.devices = root / "devices"
        self.devices.mkdir()
        self.runtime = root / "runtime"
        self.runtime.mkdir()
        self.environment = patch.dict(os.environ, {"XDG_RUNTIME_DIR": str(self.runtime)})
        self.environment.start()
        self.addCleanup(self.environment.stop)
        self.backlights = patch.object(desktop, "BACKLIGHT_ROOT", self.devices)
        self.backlights.start()
        self.addCleanup(self.backlights.stop)

    def device(self, name, level, maximum=100):
        path = self.devices / name
        path.mkdir()
        (path / "brightness").write_text(str(level))
        (path / "max_brightness").write_text(str(maximum))
        return path / "brightness"

    def set_level(self, *args, **kwargs):
        self.assertEqual(args[:2], ("brightnessctl", "--device"))
        (self.devices / args[2] / "brightness").write_text(args[4])

    def test_dim_restore_round_trip_never_brightens_an_already_dim_display(self):
        normal = self.device("intel_backlight", 80)
        low = self.device("other", 5)
        with patch.object(desktop, "run", side_effect=self.set_level):
            desktop.dim()
            self.assertEqual(normal.read_text(), "15")
            self.assertEqual(low.read_text(), "5")
            desktop.dim()  # Repeated idle events must not replace the saved 80.
            desktop.restore_brightness()
        self.assertEqual(normal.read_text(), "80")
        self.assertEqual(low.read_text(), "5")
        self.assertFalse((self.runtime / "niri-trial-backlight/levels.json").exists())

    def test_resume_preserves_manual_brightness_change(self):
        level = self.device("intel_backlight", 80)
        with patch.object(desktop, "run", side_effect=self.set_level):
            desktop.dim()
            level.write_text("40")
            desktop.restore_brightness()
        self.assertEqual(level.read_text(), "40")

    def test_partial_dim_failure_retains_recovery_state(self):
        level = self.device("intel_backlight", 80)
        def fail_after_write(*args, **kwargs):
            self.set_level(*args, **kwargs)
            raise RuntimeError("simulated failure after dim")
        with patch.object(desktop, "run", side_effect=fail_after_write):
            with self.assertRaisesRegex(RuntimeError, "simulated failure"):
                desktop.dim()
        with patch.object(desktop, "run", side_effect=self.set_level):
            desktop.restore_brightness()
        self.assertEqual(level.read_text(), "80")

    def test_saved_state_cannot_target_an_unenumerated_device(self):
        self.device("intel_backlight", 15)
        state = desktop.brightness_directory() / "levels.json"
        state.write_text(json.dumps({"../outside": {"original": 80, "dimmed": 15}}))
        with patch.object(desktop, "run") as command:
            desktop.restore_brightness()
        command.assert_not_called()


if __name__ == "__main__":
    unittest.main()

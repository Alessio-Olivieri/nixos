"""Tests of privacy, payload fidelity and bounded device controls."""
import importlib.util
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import MagicMock, patch

SCRIPT = Path(__file__).resolve().parents[1] / "control.py"
spec = importlib.util.spec_from_file_location("niri_replacements_control", SCRIPT)
control = importlib.util.module_from_spec(spec)
spec.loader.exec_module(control)


class NiriReplacementTests(unittest.TestCase):
    def setUp(self):
        # Existing battery tests exercise the explicitly opted-in Dell adapter.
        env = patch.dict(os.environ, {"NIRI_CHARGING_BACKEND": "dell"})
        env.start()
        self.addCleanup(env.stop)

    def test_gnome_cannot_invoke_niri_workflow(self):
        with patch.dict(os.environ, {"XDG_CURRENT_DESKTOP": "GNOME", "NIRI_SOCKET": "/stale"}, clear=True):
            with self.assertRaisesRegex(RuntimeError, "Niri session"):
                control.require_niri()

    def test_clipboard_uses_private_runtime_database(self):
        with tempfile.TemporaryDirectory() as directory, patch.dict(os.environ, {"XDG_RUNTIME_DIR": directory}):
            path = Path(control.clipboard_env()["CLIPHIST_DB_PATH"])
            self.assertEqual(path.parent.stat().st_mode & 0o777, 0o700)
            self.assertEqual(path, Path(directory) / "niri-replacements/clipboard.db")

    def test_sensitive_clipboard_is_not_recorded(self):
        with patch.dict(os.environ, {"CLIPBOARD_STATE": "sensitive"}, clear=True), patch.object(control, "command") as run:
            control.clipboard_store()
        run.assert_not_called()

    def test_qr_scan_copies_whole_first_symbol_and_deletes_capture(self):
        payload = b"BEGIN:VCARD\nFN:Person\nEND:VCARD\n"
        selection = subprocess.CompletedProcess([], 0, stdout=b"1,2 20x30\n")
        with tempfile.TemporaryDirectory() as directory, patch.dict(os.environ, {"XDG_RUNTIME_DIR": directory}), \
             patch.object(control, "decode_qr", return_value=[payload, b"second"]), \
             patch.object(control, "command", side_effect=[selection, MagicMock(), MagicMock(), MagicMock()]) as run:
            control.qr_scan()
            self.assertEqual(run.call_args_list[2].kwargs["input"], payload)
            self.assertEqual(list((Path(directory) / "niri-replacements").iterdir()), [])

    def test_actual_qrencode_pyzbar_roundtrip_and_multiple_symbols(self):
        try:
            from PIL import Image
            from pyzbar.pyzbar import decode
            tools_available = shutil.which("qrencode") is not None
        except ImportError:
            tools_available = False
        if not tools_available:
            if os.environ.get("PRECISION_REQUIRE_QR_TOOLS") == "1":
                self.fail("The Nix check must supply qrencode and Python Pillow/PyZbar")
            self.skipTest("qrencode and Pillow/PyZbar are required for this integration test")
        payloads = [b"line one\nline two\n", "Contact: Älice & Bob\r\n<data> ]]>\n".encode()]
        with tempfile.TemporaryDirectory() as directory:
            images = []
            for index, payload in enumerate(payloads):
                path = Path(directory) / f"code-{index}.png"
                subprocess.run(["qrencode", "-8", "-o", str(path), "-s", "10"], input=payload, check=True)
                self.assertEqual(control.decode_qr(path), [payload])
                with Image.open(path) as picture:
                    images.append(picture.convert("RGBA").convert("RGB"))
            combined = Image.new("RGB", (sum(image.width for image in images) + 80,
                                          max(image.height for image in images)), "white")
            combined.paste(images[0], (0, 0))
            combined.paste(images[1], (images[0].width + 80, 0))
            path = Path(directory) / "two-codes.png"
            combined.save(path)
            self.assertEqual(set(control.decode_qr(path)), set(payloads))

    def test_theme_uses_one_shared_helper(self):
        with patch.object(control, "command") as run:
            control.theme("toggle")
        run.assert_called_once_with("switch-theme", "toggle", check=True)

    def test_theme_schedule_handles_midnight_crossing_and_daytime_night(self):
        self.assertTrue(control.is_night(23, 7, 20))
        self.assertTrue(control.is_night(3, 7, 20))
        self.assertFalse(control.is_night(12, 7, 20))
        self.assertTrue(control.is_night(12, 20, 7))
        self.assertFalse(control.is_night(23, 20, 7))

    def test_night_light_only_controls_its_own_unit(self):
        with patch.object(control, "choose", return_value="Turn off until next login"), \
             patch.object(control, "command", return_value=subprocess.CompletedProcess([], 0)) as run, \
             patch.object(control, "notify"):
            control.night_light()
        self.assertEqual(run.call_args_list[1].args,
                         ("systemctl", "--user", "stop", "niri-replacements-night-light.service"))

    def test_absent_battery_never_invokes_privileged_tool(self):
        with patch.object(control, "present_battery", return_value=None), patch.object(control, "notify"), \
             patch.object(control, "command") as run:
            control.charging()
        run.assert_not_called()

    def test_charge_threshold_order_and_invalid_intervals(self):
        with tempfile.TemporaryDirectory() as directory:
            battery = Path(directory) / "BAT0"
            battery.mkdir()
            (battery / "charge_control_start_threshold").write_text("75")
            (battery / "charge_control_end_threshold").write_text("80")
            (battery / "charge_types").write_text("Adaptive [Custom]")
            self.assertEqual(control.charge_command(battery, 50, 60),
                             ["/run/wrappers/bin/pkexec", "/run/current-system/sw/bin/batteryhealthchargingctl",
                              "DELL_BAT0_START_END", "custom", "60", "50"])
            self.assertEqual(control.charge_command(battery, 95, 100)[2:],
                             ["DELL_BAT0_END_START", "custom", "100", "95"])
            with self.assertRaises(ValueError):
                control.charge_command(battery, 85, 80)

    def test_smbios_fallback_is_pinned_and_bounded(self):
        with tempfile.TemporaryDirectory() as directory, patch.dict(os.environ, {
            "NIRI_SMBIOS_COMMAND": "/nix/store/test-libsmbios/sbin/smbios-battery-ctl"
        }):
            battery = Path(directory) / "BAT0"
            self.assertEqual(control.charge_command(battery, 75, 80), [
                "/run/wrappers/bin/pkexec", "/run/current-system/sw/bin/batteryhealthchargingctl", "DELL_SMBIOS_WRITE",
                "/nix/store/test-libsmbios/sbin/smbios-battery-ctl", "75", "80"
            ])

    def test_charging_readback_waits_for_actual_firmware_state(self):
        with tempfile.TemporaryDirectory() as directory, \
             patch.object(control, "charge_thresholds", side_effect=[(75, 80), (50, 60)]), \
             patch.object(control.time, "sleep") as sleep, patch.object(control, "command") as run:
            control.verify_charge(Path(directory), 50, 60, "/fixed/helper")
        sleep.assert_called_once_with(0.1)
        run.assert_not_called()

    def test_smbios_readback_uses_nixos_privilege_wrapper(self):
        result = subprocess.CompletedProcess([], 0, stdout="Charging mode: custom\nCharging interval: (75, 80)\n")
        with tempfile.TemporaryDirectory() as directory, \
             patch.object(control, "charge_thresholds", return_value=None), \
             patch.dict(os.environ, {"NIRI_SMBIOS_COMMAND": "/nix/store/test-libsmbios/sbin/smbios-battery-ctl"}), \
             patch.object(control, "command", return_value=result) as run:
            control.verify_charge(Path(directory), 75, 80, "/run/current-system/sw/bin/batteryhealthchargingctl")
        self.assertEqual(run.call_args.args, (
            "/run/wrappers/bin/pkexec", "/run/current-system/sw/bin/batteryhealthchargingctl",
            "DELL_SMBIOS_READ", "/nix/store/test-libsmbios/sbin/smbios-battery-ctl"
        ))

    def test_headset_write_pins_device_and_rechecks_capability(self):
        device = {"device": "Test", "id_vendor": "0x1234", "id_product": "0x5678", "capabilities": ["CAP_SIDETONE"]}
        with patch.object(control, "headset_devices", return_value=[device]), \
             patch.object(control, "command", return_value=subprocess.CompletedProcess([], 0)) as run, \
             patch.object(control, "notify"):
            control.headset_set("0x1234:0x5678", "CAP_SIDETONE", "--sidetone", "32")
        self.assertEqual(run.call_args.args, ("headsetcontrol", "--device", "0x1234:0x5678", "--sidetone", "32"))
        with patch.object(control, "headset_devices", return_value=[]), patch.object(control, "command") as run:
            with self.assertRaisesRegex(RuntimeError, "changed"):
                control.headset_set("0x1234:0x5678", "CAP_SIDETONE", "--sidetone", "32")
        run.assert_not_called()


class HostChargingTests(unittest.TestCase):
    def test_generic_host_never_probes_or_writes_dell_firmware(self):
        with patch.dict(os.environ, {}, clear=True), patch.object(control, "notify"), \
                patch.object(control, "present_battery") as battery, patch.object(control, "command") as run:
            control.charging()
        battery.assert_not_called()
        run.assert_not_called()

    def test_generic_menu_hides_battery_controls(self):
        with patch.dict(os.environ, {}, clear=True), patch.object(control, "choose", return_value="Cancel") as choose:
            control.menu()
        self.assertNotIn("Battery charging", choose.call_args.args[1])

    def test_asus_opens_rog_without_dell_probe_or_privilege_transition(self):
        with patch.dict(os.environ, {"NIRI_CHARGING_BACKEND": "command", "NIRI_CHARGING_COMMAND": '["rog-open"]'}, clear=True), \
                patch.object(control, "present_battery") as battery, patch.object(control, "command") as run:
            control.charging()
        battery.assert_not_called()
        run.assert_called_once_with("rog-open", check=True)

    def test_inherited_dell_binary_does_not_enable_dell_backend(self):
        with patch.dict(os.environ, {"NIRI_SMBIOS_COMMAND": "/nix/store/test-libsmbios/sbin/smbios-battery-ctl"}, clear=True):
            with self.assertRaisesRegex(RuntimeError, "not enabled"):
                control.charge_command(Path("/sys/class/power_supply/BAT0"), 75, 80)

    def test_invalid_host_command_never_runs_a_shell(self):
        with patch.dict(os.environ, {"NIRI_CHARGING_BACKEND": "command", "NIRI_CHARGING_COMMAND": '"rog-open; anything"'}, clear=True), \
                patch.object(control, "command") as run:
            with self.assertRaisesRegex(RuntimeError, "not configured"):
                control.charging()
        run.assert_not_called()


if __name__ == "__main__":
    unittest.main()

#!/usr/bin/env python3
"""Session-scoped replacements for desktop behavior formerly supplied by GNOME."""
from __future__ import annotations

import datetime as dt
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time


# NixOS supplies the privilege transition through this wrapper. The immutable
# Polkit package binary is not setuid and must never shadow it on a private PATH.
PKEXEC = "/run/wrappers/bin/pkexec"


def command(name: str, *args, **kwargs):
    return subprocess.run([name, *map(str, args)], **kwargs)


def notify(title: str, body: str) -> None:
    command("notify-send", f"--app-name=Niri replacements", title, body, check=False)


def require_niri() -> None:
    desktops = os.environ.get("XDG_CURRENT_DESKTOP", "").lower().split(":")
    if "niri" not in desktops or not os.environ.get("NIRI_SOCKET"):
        raise RuntimeError("run this command inside the Niri session")


def runtime_dir() -> Path:
    root = os.environ.get("XDG_RUNTIME_DIR")
    if not root:
        raise RuntimeError("XDG_RUNTIME_DIR is missing")
    directory = Path(root) / "niri-replacements"
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    directory.chmod(0o700)
    return directory


def clipboard_env() -> dict[str, str]:
    return dict(os.environ, CLIPHIST_DB_PATH=str(runtime_dir() / "clipboard.db"))


def clipboard_store() -> None:
    if os.environ.get("CLIPBOARD_STATE") in {"sensitive", "nil", "clear"}:
        return
    command("cliphist", "store", env=clipboard_env(), input=sys.stdin.buffer.read(), check=True)


def clipboard_watch() -> None:
    require_niri()
    clipboard_env()
    helper = os.environ.get("NIRI_REPLACEMENTS_SELF")
    if not helper:
        raise RuntimeError("replacement helper path is missing")
    os.execvp("wl-paste", ["wl-paste", "--watch", helper, "clipboard-store"])


def choose(prompt: str, choices: list[str]) -> str:
    config = Path.home() / ".config/unified-theme/niri/fuzzel.ini"
    style = ["--config", str(config)] if config.is_file() else []
    result = command(
        "fuzzel", *style, "--dmenu", "--prompt", prompt + ": ", "--lines", str(min(12, len(choices))),
        input=("\n".join(choices) + "\n").encode(), stdout=subprocess.PIPE, check=False,
    )
    return result.stdout.decode().rstrip("\n") if result.returncode == 0 else ""


def clipboard() -> None:
    env = clipboard_env()
    listing = command("cliphist", "list", env=env, stdout=subprocess.PIPE, check=False)
    if not listing.stdout:
        notify("Clipboard", "History is empty. New copies stay private to this Niri login.")
        return
    selected = command("fuzzel", "--config", str(Path.home() / ".config/unified-theme/niri/fuzzel.ini"),
                       "--dmenu", "--prompt", "Clipboard: ", input=listing.stdout, stdout=subprocess.PIPE, check=False)
    if selected.returncode != 0 or not selected.stdout:
        return
    decoded = command("cliphist", "decode", env=env, input=selected.stdout, stdout=subprocess.PIPE, check=True)
    command("wl-copy", input=decoded.stdout, check=True)


def bluetooth() -> None:
    command("overskride", check=True)


def kdeconnect() -> None:
    command("kdeconnect-app", check=True)


def theme(name: str) -> None:
    if name not in {"dark", "light", "toggle"}:
        raise ValueError("theme must be dark, light or toggle")
    command("switch-theme", name, check=True)


def is_night(hour: int, light_hour: int, dark_hour: int) -> bool:
    if light_hour < dark_hour:
        return hour < light_hour or hour >= dark_hour
    return dark_hour <= hour < light_hour


def theme_watch() -> None:
    # Compatibility entry point; the common service owns scheduling on every DE.
    require_niri()
    command("switch-theme", "watch", check=True)


def qr_file(name: str) -> Path:
    fd, name = tempfile.mkstemp(prefix=name + "-", suffix=".png", dir=runtime_dir())
    os.close(fd)
    return Path(name)


def qr_encode() -> None:
    text = command("wl-paste", "--type", "text", "--no-newline", stdout=subprocess.PIPE, check=False).stdout
    if not text:
        notify("QR code", "Copy some text before making a QR code.")
        return
    path = qr_file("clipboard-qr")
    try:
        command("qrencode", "-8", "-o", str(path), "-s", "10", input=text, check=True)
        command("swayimg", str(path), check=True)
    finally:
        path.unlink(missing_ok=True)


def decode_qr(path: Path) -> list[bytes]:
    """Use symbol objects, avoiding line splitting and CLI XML serialization."""
    from PIL import Image
    from pyzbar.pyzbar import ZBarSymbol, decode
    with Image.open(path) as picture:
        if picture.mode == "P":
            picture = picture.convert("RGBA")
        return [symbol.data for symbol in decode(picture, symbols=[ZBarSymbol.QRCODE])]


def qr_scan() -> None:
    region = command("slurp", stdout=subprocess.PIPE, check=False)
    if region.returncode != 0 or not region.stdout.strip():
        return
    path = qr_file("scan-qr")
    try:
        command("grim", "-g", region.stdout.decode().strip(), str(path), check=True)
        values = decode_qr(path)
        if not values:
            notify("QR code", "No QR code was found in the selected area.")
            return
        command("wl-copy", input=values[0], check=True)
        notify("QR code", "Copied decoded QR content to the clipboard.")
    finally:
        path.unlink(missing_ok=True)


def night_light() -> None:
    unit = "niri-replacements-night-light.service"
    active = command("systemctl", "--user", "is-active", "--quiet", unit, check=False).returncode == 0
    schedule = os.environ.get("NIRI_NIGHT_LIGHT_SCHEDULE", "20:00–06:00 at 3509 K")
    action = choose("Night Light · " + ("schedule active" if active else "off"),
                    ["Use schedule: " + schedule, "Turn off until next login", "Cancel"])
    if action.startswith("Use schedule: "):
        command("systemctl", "--user", "start", unit, check=True)
        notify("Night Light", "Schedule enabled: " + schedule)
    elif action == "Turn off until next login":
        command("systemctl", "--user", "stop", unit, check=True)
        notify("Night Light", "Off for this login. The schedule returns at the next Niri login.")


def headset_devices() -> list[dict]:
    result = command("headsetcontrol", "-o", "json", stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                     timeout=20, check=False)
    if not result.stdout.strip():
        raise RuntimeError("HeadsetControl could not query a supported USB headset. Check its connection and access permissions.")
    data = json.loads(result.stdout)
    if not isinstance(data, dict) or not isinstance(data.get("devices", []), list):
        raise RuntimeError("Invalid HeadsetControl device report")
    if not str(data.get("api_version", "")).startswith("1."):
        raise RuntimeError("Unsupported HeadsetControl output version")
    return [device for device in data.get("devices", []) if isinstance(device, dict)]


def headset_id(device: dict) -> str:
    parts = [device.get("id_vendor", ""), device.get("id_product", "")]
    if not all(isinstance(part, str) and re.fullmatch(r"0x[0-9a-fA-F]{4}", part) for part in parts):
        raise ValueError("HeadsetControl returned an invalid USB identity")
    return ":".join(parts).lower()


HEADSET_CONTROLS = {
    "Sidetone": ("CAP_SIDETONE", "--sidetone", (0, 16, 32, 64, 96, 128)),
    "Lights": ("CAP_LIGHTS", "--light", (0, 1)),
    "Auto-off minutes": ("CAP_INACTIVE_TIME", "--inactive-time", (0, 5, 15, 30, 60, 90)),
    "Voice prompts": ("CAP_VOICE_PROMPTS", "--voice-prompt", (0, 1)),
    "Rotate to mute": ("CAP_ROTATE_TO_MUTE", "--rotate-to-mute", (0, 1)),
    "Microphone level": ("CAP_MICROPHONE_VOLUME", "--microphone-volume", (0, 32, 64, 96, 128)),
    "Mute LED brightness": ("CAP_MICROPHONE_MUTE_LED_BRIGHTNESS", "--microphone-mute-led-brightness", (0, 1, 2, 3)),
    "Volume limiter": ("CAP_VOLUME_LIMITER", "--volume-limiter", (0, 1)),
    "Bluetooth on power-on": ("CAP_BT_WHEN_POWERED_ON", "--bt-when-powered-on", (0, 1)),
    "Bluetooth call volume": ("CAP_BT_CALL_VOLUME", "--bt-call-volume", (0, 1, 2)),
}


def headset_set(identity: str, capability: str, option: str, value: str) -> None:
    # Re-query before a write. Never send an unfiltered command or raw HID data.
    matching = [device for device in headset_devices() if headset_id(device) == identity]
    if len(matching) != 1 or capability not in matching[0].get("capabilities", []):
        raise RuntimeError("The selected headset changed or no longer supports this control")
    result = command("headsetcontrol", "--device", identity, option, value,
                     stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=20, check=False)
    if result.returncode:
        raise RuntimeError("The headset did not accept this setting; its connection or permissions may have changed")
    notify("Headset", "Setting applied to " + str(matching[0].get("device", identity)))


def headset() -> None:
    devices = headset_devices()
    if not devices:
        notify("Headset", "No USB headset supported by the pinned HeadsetControl version is connected.")
        return
    labels = {f"{device.get('device', 'Headset')} · {headset_id(device)}": device for device in devices}
    selected = choose("Headset", list(labels))
    if selected not in labels:
        return
    device = labels[selected]
    identity = headset_id(device)
    capabilities = set(device.get("capabilities", []))
    available = {label: spec for label, spec in HEADSET_CONTROLS.items() if spec[0] in capabilities}
    presets = device.get("equalizer_presets", {})
    if "CAP_EQUALIZER_PRESET" in capabilities and isinstance(presets, dict) and presets:
        available["Equalizer preset"] = ("CAP_EQUALIZER_PRESET", "--equalizer-preset", ())
    action = choose(str(device.get("device", "Headset")), ["Battery and status", *available, "Cancel"])
    if action == "Battery and status":
        battery = device.get("battery", {})
        level = battery.get("level", -1)
        state = battery.get("status", "unavailable")
        charge = f"{level}%" if isinstance(level, (int, float)) and 0 <= level <= 100 else "level unavailable"
        notify(str(device.get("device", "Headset")), f"{charge} · {state}\n" + ", ".join(device.get("capabilities_str", [])))
    elif action in available:
        capability, option, choices = available[action]
        if action == "Equalizer preset":
            names = list(presets)
            choice = choose(action, names)
            if choice in names:
                headset_set(identity, capability, option, str(names.index(choice)))
        else:
            choices = [str(value) for value in choices]
            choice = choose(action + (" · 0 = off, 1 = on" if choices == ["0", "1"] else ""), choices)
            if choice in choices:
                headset_set(identity, capability, option, choice)


def present_battery(root=Path("/sys/class/power_supply")) -> Path | None:
    for name in ("BAT0", "BAT1"):
        path = root / name
        try:
            if (path / "type").read_text().strip() == "Battery" and (path / "present").read_text().strip() == "1":
                return path
        except OSError:
            continue
    return None


def charge_thresholds(path: Path) -> tuple[int, int] | None:
    try:
        return (int((path / "charge_control_start_threshold").read_text()),
                int((path / "charge_control_end_threshold").read_text()))
    except (OSError, ValueError):
        return None


def charge_command(path: Path, start: int, end: int) -> list[str]:
    if os.environ.get("NIRI_CHARGING_BACKEND", "none") != "dell":
        raise RuntimeError("Dell charging controls are not enabled on this host")
    if path.name not in {"BAT0", "BAT1"} or not (50 <= start <= 95 and start + 5 <= end <= 100):
        raise ValueError("Unsupported battery or invalid charging interval")
    helper = "/run/current-system/sw/bin/batteryhealthchargingctl"
    previous = charge_thresholds(path)
    if previous is not None and (path / "charge_types").is_file():
        order = "END_START" if start >= previous[1] else "START_END"
        return [PKEXEC, helper, f"DELL_{path.name}_{order}", "custom", str(end), str(start)]
    smbios = os.environ.get("NIRI_SMBIOS_COMMAND")
    if not smbios or not smbios.startswith("/nix/store/") or not smbios.endswith("/sbin/smbios-battery-ctl"):
        raise RuntimeError("The pinned Dell charging tool is missing")
    return [PKEXEC, helper, "DELL_SMBIOS_WRITE", smbios, str(start), str(end)]


def charging() -> None:
    backend = os.environ.get("NIRI_CHARGING_BACKEND", "none")
    if backend == "command":
        args = json.loads(os.environ.get("NIRI_CHARGING_COMMAND", "[]"))
        if not isinstance(args, list) or not args or any(not isinstance(arg, str) or not arg for arg in args):
            raise RuntimeError("The host charging application is not configured")
        command(*args, check=True)
        return
    if backend != "dell":
        notify("Battery charging", "Use this host's configured power management tools.")
        return
    battery = present_battery()
    if battery is None:
        notify("Battery charging", "No battery is installed. Charging controls are unavailable.")
        return
    previous = charge_thresholds(battery)
    description = f"Battery charging · {previous[0]}–{previous[1]}%" if previous else "Battery charging"
    defaults = (int(os.environ.get("NIRI_CHARGE_START", "75")), int(os.environ.get("NIRI_CHARGE_END", "80")))
    default_label = f"{defaults[0]}–{defaults[1]}%"
    choices = {default_label + " · configured default": defaults, "50–60% · temporary": (50, 60),
               "95–100% · temporary full charge": (95, 100)}
    selected = choose(description, [*choices, "Cancel"])
    if selected not in choices:
        return
    start, end = choices[selected]
    args = charge_command(battery, start, end)
    command(*args, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=30)
    verify_charge(battery, start, end, args[1])
    notify("Battery charging", f"Applied {start}–{end}%. The configured {default_label} default may return when power policy reapplies.")


def verify_charge(battery: Path, start: int, end: int, helper: str) -> None:
    if os.environ.get("NIRI_CHARGING_BACKEND", "none") != "dell":
        raise RuntimeError("Dell charging controls are not enabled on this host")
    # Dell's existing extension also waits for firmware/sysfs readback to catch up.
    for attempt in range(4):
        actual = charge_thresholds(battery)
        if actual is not None:
            mode = (battery / "charge_types").read_text() if (battery / "charge_types").is_file() else "[Custom]"
            if actual == (start, end) and "[Custom]" in mode:
                return
        else:
            result = command(PKEXEC, helper, "DELL_SMBIOS_READ", os.environ["NIRI_SMBIOS_COMMAND"],
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, check=True, timeout=30)
            match = re.search(r"Charging interval:\s*\((\d+),\s*(\d+)\)", result.stdout)
            if match and tuple(map(int, match.groups())) == (start, end) and re.search(r"Charging mode:\s*custom\b", result.stdout):
                return
        if attempt < 3:
            time.sleep(0.1)
    raise RuntimeError("The Dell firmware did not confirm the requested custom charging interval")


def menu() -> None:
    actions = {"Bluetooth": bluetooth, "Phone connection": kdeconnect,
               "Toggle light / dark theme": lambda: theme("toggle"), "Night Light": night_light,
               "Headset controls": headset,
               "Clipboard history": clipboard, "QR from clipboard": qr_encode, "Scan QR": qr_scan}
    if os.environ.get("NIRI_CHARGING_BACKEND", "none") in {"dell", "command"}:
        actions["Battery charging"] = charging
    selected = choose("Appearance and devices", [*actions, "Cancel"])
    if selected in actions:
        actions[selected]()


def main() -> int:
    args = sys.argv[1:]
    action = args[0] if args else "menu"
    commands = {
        "menu": menu,
        "bluetooth": bluetooth,
        "kdeconnect": kdeconnect,
        "clipboard": clipboard,
        "clipboard-store": clipboard_store,
        "clipboard-watch": clipboard_watch,
        "theme-dark": lambda: theme("dark"),
        "theme-light": lambda: theme("light"),
        "theme-toggle": lambda: theme("toggle"),
        "theme-watch": theme_watch,
        "night-light": night_light,
        "headset": headset,
        "charging": charging,
        "qr-encode": qr_encode,
        "qr-scan": qr_scan,
    }
    try:
        if action in commands:
            if action != "clipboard-store":
                require_niri()
            commands[action]()
        else:
            print("Usage: niri-replacements " + "|".join(commands), file=sys.stderr)
            return 2
    except (OSError, RuntimeError, ValueError, KeyError, subprocess.SubprocessError) as error:
        print(f"niri-replacements: {error}", file=sys.stderr)
        if action not in {"clipboard-store", "theme-watch"}:
            notify("Niri replacement failed", str(error))
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

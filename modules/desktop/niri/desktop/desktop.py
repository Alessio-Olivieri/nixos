#!/usr/bin/env python3
"""Shared session controls with explicit per-host hardware actions."""
from __future__ import annotations

import fcntl
import html
import json
import os
from pathlib import Path
import subprocess
import sys
import time


TRIAL_CONFIG = Path.home() / ".config/unified-theme/niri"
BACKLIGHT_ROOT = Path("/sys/class/backlight")



def desktop_settings():
    """Read the immutable host adapter supplied by the Nix launcher."""
    data = {
        "integratedGpuName": "Integrated", "powerProfileCommand": [],
        "powerProfileLabel": "Power profile", "settingsActions": {},
        "chargingEnabled": False,
    }
    path = os.environ.get("NIRI_DESKTOP_SETTINGS")
    if path:
        supplied = json.loads(Path(path).read_text())
        if not isinstance(supplied, dict):
            raise ValueError("Invalid Niri host settings")
        data.update(supplied)
    for name in ("integratedGpuName", "powerProfileLabel"):
        if not isinstance(data[name], str):
            raise ValueError(f"Invalid Niri host setting: {name}")
    commands = [data["powerProfileCommand"]]
    if not isinstance(data["settingsActions"], dict):
        raise ValueError("Invalid Niri host actions")
    for label, command in data["settingsActions"].items():
        if not isinstance(label, str) or not command:
            raise ValueError("Invalid Niri host action")
        commands.append(command)
    if any(not isinstance(command, list) or any(not isinstance(arg, str) or not arg for arg in command)
           for command in commands):
        raise ValueError("Niri host commands must be argument lists")
    if type(data["chargingEnabled"]) is not bool:
        raise ValueError("Invalid Niri charging setting")
    return data

def run(*args, **kwargs):
    return subprocess.run(args, check=True, **kwargs)


def notify(title, body):
    subprocess.run(["notify-send", "--app-name=Niri", title, body], check=False)


def choose(title, choices):
    result = subprocess.run(
        ["fuzzel", "--config", str(TRIAL_CONFIG / "fuzzel.ini"), "--dmenu", "--prompt", title + ": ", "--lines", str(min(12, len(choices)))],
        input="\n".join(choices) + "\n", text=True, capture_output=True, check=False,
    )
    return result.stdout.rstrip("\n") if result.returncode == 0 else ""


def launcher():
    run("fuzzel", "--config", str(TRIAL_CONFIG / "fuzzel.ini"))


def lock():
    # Type=forking and swaylock --daemonize provide lock readiness before return.
    run("systemctl", "--user", "start", "niri-trial-lock.service")


def sleep(action):
    if action not in {"suspend", "hibernate"}:
        raise ValueError("Unsupported sleep action")
    # A failed locker start must never be followed by a sleep request.
    lock()
    run("systemctl", "--check-inhibitors=yes", action)


def hibernate():
    sleep("hibernate")


def power():
    selection = choose("Session", ["Lock", "Suspend", "Hibernate", "Log out to login screen", "Reboot", "Power off"])
    if not selection:
        return
    if selection == "Lock":
        lock()
        return
    if choose(selection, ["Cancel", "Confirm"]) != "Confirm":
        return
    if selection == "Log out to login screen":
        run("niri", "msg", "action", "quit", "--skip-confirmation")
        return
    if selection in {"Suspend", "Hibernate"}:
        sleep(selection.lower())
        return
    action = {"Suspend": "suspend", "Hibernate": "hibernate", "Reboot": "reboot", "Power off": "poweroff"}[selection]
    run("systemctl", "--check-inhibitors=yes", action)


def brightness_directory():
    runtime = os.environ.get("XDG_RUNTIME_DIR")
    if not runtime:
        raise RuntimeError("XDG_RUNTIME_DIR is missing; start Niri through the login screen.")
    directory = Path(runtime) / "niri-trial-backlight"
    directory.mkdir(mode=0o700, exist_ok=True)
    return directory


def backlights():
    """Read only actual backlight devices, without guessing a laptop node name."""
    devices = {}
    for path in BACKLIGHT_ROOT.iterdir():
        try:
            maximum = int((path / "max_brightness").read_text())
            current = int((path / "brightness").read_text())
            if maximum > 0 and 0 <= current <= maximum:
                devices[path.name] = (current, maximum)
        except (OSError, ValueError):
            continue
    return devices


def dim():
    """Dim after four idle minutes; keep the original level until activity returns."""
    directory = brightness_directory()
    state = directory / "levels.json"
    with (directory / "lock").open("a") as guard:
        fcntl.flock(guard, fcntl.LOCK_EX)
        if state.exists():
            return
        levels = {}
        for name, (current, maximum) in backlights().items():
            target = max(1, maximum * 15 // 100)
            # Never brighten a display the user already set below the idle level.
            if current > target:
                levels[name] = {"original": current, "dimmed": target}
        if not levels:
            return
        temporary = directory / f".levels.{os.getpid()}.tmp"
        try:
            temporary.write_text(json.dumps(levels))
            temporary.chmod(0o600)
            temporary.replace(state)
        finally:
            temporary.unlink(missing_ok=True)
        # Persist the recovery state before the first hardware operation.
        for name, values in levels.items():
            run("brightnessctl", "--device", name, "set", str(values["dimmed"]), timeout=5)


def restore_brightness():
    directory = brightness_directory()
    state = directory / "levels.json"
    with (directory / "lock").open("a") as guard:
        fcntl.flock(guard, fcntl.LOCK_EX)
        if not state.exists():
            return
        levels = json.loads(state.read_text())
        if not isinstance(levels, dict):
            raise ValueError("Invalid saved backlight state")
        devices = backlights()
        for name, values in levels.items():
            if name not in devices:
                continue
            current, maximum = devices[name]
            if (not isinstance(values, dict)
                    or type(values.get("original")) is not int
                    or type(values.get("dimmed")) is not int
                    or not 0 < values["dimmed"] < values["original"] <= maximum):
                raise ValueError("Invalid saved backlight level")
            # Respect brightness keys or another user's adjustment during idle.
            if current == values["dimmed"]:
                run("brightnessctl", "--device", name, "set", str(values["original"]), timeout=5)
        state.unlink()


def on_battery(root=Path("/sys/class/power_supply")):
    discharging = False
    try:
        supplies = list(root.iterdir())
    except OSError:
        return False
    for supply in supplies:
        try:
            kind = (supply / "type").read_text().strip()
            if kind == "Battery":
                present = supply / "present"
                if present.exists() and present.read_text().strip() != "1":
                    continue
                status = (supply / "status").read_text().strip()
                if status in {"Charging", "Full"}:
                    return False
                if status == "Discharging":
                    discharging = True
            elif (supply / "online").exists() and (supply / "online").read_text().strip() == "1":
                return False
        except OSError:
            return False
    return discharging


def idle_hibernate():
    if not on_battery():
        return
    permitted = subprocess.run(
        ["busctl", "call", "org.freedesktop.login1", "/org/freedesktop/login1",
         "org.freedesktop.login1.Manager", "CanHibernate"],
        text=True, capture_output=True, check=False,
    )
    if permitted.returncode != 0 or permitted.stdout.strip() != 's "yes"':
        return
    lock()
    # An application may inhibit sleep without implementing Wayland idle inhibit.
    result = subprocess.run(["systemctl", "--check-inhibitors=yes", "hibernate"], check=False)
    if result.returncode:
        notify("Automatic hibernation skipped", "The session stays locked. Hibernate was inhibited or unavailable.")


def gpu_status(data, now=None):
    now = time.time() if now is None else now
    if now - float(data.get("updated_at", 0)) > max(20, 3 * float(data.get("interval", 5))):
        return {"text": "GPU ?", "class": "stale", "tooltip": "GPU status is stale; check gpu-indicator.service."}
    state = data.get("state", "unknown")
    label = {"intel": desktop_settings()["integratedGpuName"], "nvidia": "NVIDIA", "passthrough": "VM GPU"}.get(state, "GPU ?")
    css = "integrated" if state == "intel" else state if state in {"nvidia", "passthrough"} else "unknown"
    apps = [html.escape(str(app.get("name", "Unknown"))) for app in data.get("applications", [])]
    detail = html.escape(str(data.get("detail", "GPU status unavailable.")))
    tooltip = detail + ("\n\nDevice users:\n" + "\n".join(apps) if apps else "")
    return {"text": label, "class": css, "tooltip": tooltip}


def gpu():
    try:
        status = gpu_status(json.loads(Path("/run/gpu-indicator/status.json").read_text()))
    except (OSError, ValueError, TypeError, AttributeError):
        status = {"text": "GPU ?", "class": "unknown", "tooltip": "GPU collector is unavailable."}
    print(json.dumps(status))


def profile_value():
    try:
        return Path("/sys/firmware/acpi/platform_profile").read_text().strip()
    except OSError:
        return ""


def profile_status():
    current = profile_value()
    print(json.dumps({
        "text": current or "Unavailable",
        "tooltip": desktop_settings()["powerProfileLabel"] + " · click to cycle",
    }))


def profile():
    args = desktop_settings()["powerProfileCommand"]
    if not args:
        notify("Power profile", "This host has no desktop profile control configured.")
        return
    run(*args)


def profile_watch():
    title = desktop_settings()["powerProfileLabel"]
    last = None
    while True:
        current = profile_value()
        if current and last and current != last:
            notify(title, current.capitalize())
        last = current
        time.sleep(2)


def bluetooth():
    # Use BlueZ directly; GNOME's panel also requires its session Rfkill service.
    # Overskride provides its own pairing dialogs while its window is open.
    run("niri-replacements", "bluetooth")


def settings():
    actions = {
        "Network / VPN": ["nm-connection-editor"],
        "Bluetooth": None,
        "Phone / KDE Connect": ["niri-replacements", "kdeconnect"],
        "Appearance and device controls": ["niri-replacements", "menu"],
        "Toggle light / dark theme": ["niri-replacements", "theme-toggle"],
        "Night Light": ["niri-replacements", "night-light"],
        "Sound and microphones": ["pavucontrol"],
        "Headset controls": ["niri-replacements", "headset"],
        "Displays (this session)": ["wdisplays"],
        "Files": ["nautilus"],
        "System monitor": ["missioncenter"],
        "Power and session": None,
    }
    host = desktop_settings()
    if host["chargingEnabled"]:
        actions["Battery charging limits"] = ["niri-replacements", "charging"]
    if host["powerProfileCommand"]:
        actions["Cycle " + host["powerProfileLabel"].lower()] = host["powerProfileCommand"]
    actions.update(host["settingsActions"])
    selection = choose("Niri desktop", list(actions))
    if selection == "Bluetooth":
        bluetooth()
    elif selection == "Power and session":
        power()
    elif selection in actions and actions[selection]:
        run(*actions[selection])


def main():
    args = sys.argv[1:]
    command = args[0] if args else "settings"
    dispatch = {
        "settings": settings, "launcher": launcher, "power": power, "lock": lock,
        "hibernate": hibernate, "dim": dim, "restore-brightness": restore_brightness,
        "idle-hibernate": idle_hibernate, "gpu": gpu, "profile-watch": profile_watch,
        "profile": profile, "profile-status": profile_status,
        "bluetooth": bluetooth,
    }
    if command not in dispatch:
        print("Usage: niri-trial-desktop " + "|".join(dispatch), file=sys.stderr)
        return 2
    desktops = os.environ.get("XDG_CURRENT_DESKTOP", "").lower().split(":")
    # ExecStopPost restores our saved level after Niri has exited. It does not
    # start a desktop service and never overwrites a subsequently changed level.
    if command != "restore-brightness" and ("niri" not in desktops or not os.environ.get("NIRI_SOCKET")):
        print("niri-trial-desktop: run this command inside the Niri session.", file=sys.stderr)
        return 1
    try:
        dispatch[command]()
    except (OSError, ValueError, KeyError, subprocess.SubprocessError, RuntimeError) as error:
        print(f"niri-trial-desktop: {error}", file=sys.stderr)
        if command != "gpu":
            notify("Niri action failed", str(error))
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

# Shared Niri desktop across the four laptops

The 30 November 2026 refactor enables the same Niri desktop on `asus-fa608up`,
`precision`, `msi-laptop`, and `nixos` (VivoBook). GNOME/PaperWM remains available
through GDM. Shared Home Manager continues to provide Catppuccin Latte/Mocha
with Lavender accents, VS Code/VSCodium, Firefox, terminal and application themes.

## ASUS: pull, rebuild, select the session

After the source has been committed and pushed from the source machine:

```bash
cd /etc/nixos
git pull --ff-only
sudo nixos-rebuild switch --flake .#asus-fa608up --no-write-lock-file
```

Save work, log out completely, and select **Niri** in GDM's session menu before
logging back in. GDM can remember the last GNOME selection even though Niri is
the configured default for new selections. A rebuild does not transform the
currently running GNOME session. Reboot if the rebuild also changes the kernel
or graphics driver. Avoid simultaneous same-user GNOME/Niri sessions.

The ASUS uses its verified AMD render node, Italian layout, existing NVIDIA
offload policy, asusd, NAS/Defender configuration and encrypted disk settings.
Its ROG/Aura launch keys are bound in Niri. The physical Fan and keyboard-light
brightness keys remain firmware-owned and are not bound a second time.
The GPU widget displays **AMD** for integrated rendering. The power-profile
widget cycles profiles through `asusctl profile next`; battery controls open
the existing ROG application. Dell firmware controls and Precision Windows GPU
handoff are not enabled by the ASUS adapter.

ASUS Niri locking uses the account password. Its existing Howdy configuration
for login/sudo is preserved; this refactor does not add face unlock to swaylock.
The Precision retains its existing reviewed face-authentication broker.

## Where settings belong

| Setting | Source |
|---|---|
| Shared session and validation | `modules/desktop/niri/default.nix` |
| Common layout, scrolling, shortcuts and window rules | `modules/desktop/niri/desktop/config.kdl` |
| Panel, launcher, idle and lock services | `modules/desktop/niri/home.nix` |
| Niri appearance | `modules/desktop/niri/theme.nix` and `desktop/theme-files.nix` |
| ASUS renderer, ROG keys and menu | `hosts/asus-fa608up/niri.nix` |
| ASUS output/custom settings | `hosts/asus-fa608up/niri/outputs.kdl` and `local.kdl` |
| Precision controls and Windows wiring | `modules/precision-niri/default.nix` |
| Precision Intel pin and LG mode | `modules/precision-niri/desktop/config.kdl` |
| Existing Precision output/custom settings | `modules/precision-niri/desktop/outputs.kdl` and `local.kdl` |
| MSI adapter and overrides | `hosts/msi-laptop/niri.nix` and `hosts/msi-laptop/niri/` |
| VivoBook adapter and overrides | `hosts/nixos/niri.nix` and `hosts/nixos/niri/` |
| Applications and appearance schedule | `home/home.nix`, `home/modules/unified-theme.nix` |

The Precision's existing `outputs.kdl` and `local.kdl` source bytes are preserved.
Each other host has its own initially empty overrides. No Precision monitor
model, Windows GPU include, or Intel renderer address is copied onto the ASUS.
MSI keeps its existing Intel rendering and legacy NVIDIA/udev policy; this change
does not enable outputs that its existing hardware policy suppresses.

The installed namespace remains `~/.config/niri-trial/` and the user units retain
`niri-trial-*` names for compatibility with existing controller and theme hooks.
This is the normal configured desktop, despite the historical name. Edit the
repository and rebuild; Home Manager owns the installed links. It does not
force-overwrite mutable custom files. If an existing local file blocks Home
Manager activation, retain it and incorporate its settings into the matching
host source before trying again.

## Daily controls

| Shortcut | Action |
|---|---|
| Super+T / Super+Enter | Kitty |
| Super+D | Application launcher |
| Super+B | Firefox |
| Super+E | Files |
| Super+S | Desktop settings |
| Super+Q | Close window |
| Super+O | Overview |
| Super+Shift+T | Toggle light/dark |
| Super+V | Clipboard history |
| Super+Shift+B | Bluetooth |
| Super+Alt+L | Lock screen |
| Super+Shift+E | Power/session menu |
| Super+Shift+S / Print | Screenshot selector |
| ASUS Armoury / Aura keys | ROG Control Center / keyboard colours |
| Precision F9 | Existing Dell profile-cycle helper |

`switch-theme status` shows the current appearance state. Automatic switching
remains 07:00/20:00 in the machine's local time; a manual choice lasts until the
next scheduled boundary.

## Validate before activation

```bash
# From the updated repository on a Nix-enabled machine:
bash maintenance/validate-unified-niri.sh asus-fa608up

# Evaluation only:
bash maintenance/validate-unified-niri.sh precision --eval-only
```

The helper evaluates one host's full system/Home Manager derivation and the host
isolation assertions, then builds its Niri/Fuzzel configuration check and runs
the shared helper tests. It never activates a generation or updates the lock.
It checks only the requested host, avoiding unrelated historical trial builds.
The complete system build is still performed by `nixos-rebuild`.

## Precision continuity

`#precision` remains the default isolated EGL-worker desktop. `#precision-base`
and the existing worker/driver-trial targets retain their previous roles.
Worker patches, compositor implementation, GPU handoff/controller sources,
driver selection, camera broker, disks and VM definitions are not modified.

Generated desktop store paths change. After rebuilding the Precision, log out
completely and start a fresh Niri session before Windows Gaming. Run the existing
`precision-windows qualify-niri` workflow again: its guard pins the exact adopted
configuration. No older qualification result is claimed for the new generation.

## Recovery

Log out and select GNOME in GDM for an immediate desktop fallback. If a new
system cannot boot, select a previous generation in the boot menu. The ZIP
installer records a source backup and supports a guarded rollback. Source
rollback needs a subsequent rebuild to affect the running system and does not
rewrite Git history. Do not run garbage collection as part of deployment.

## Integration references

The implementation uses the existing `flake.lock`, with no input update:

- [Niri integration](https://niri-wm.github.io/niri/Integrating-niri.html)
- [Niri includes and merging](https://niri-wm.github.io/niri/Configuration:-Include.html)
- [Niri systemd services](https://niri-wm.github.io/niri/Example-systemd-Setup.html)
- [Official NixOS integration](https://wiki.nixos.org/wiki/Niri)
- [Pinned NixOS module](https://github.com/NixOS/nixpkgs/blob/a0374025a863d007d98e3297f6aa46cc3141c2f0/nixos/modules/programs/wayland/niri.nix)
- [Pinned asusctl 6.3.7 source](https://gitlab.com/asus-linux/asusctl/-/tree/6.3.7)

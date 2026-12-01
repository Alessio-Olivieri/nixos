# Laptop NixOS configurations

## Shared Niri desktop

Niri and the unified Catppuccin application themes are enabled on all four daily
hosts: `precision`, `asus-fa608up`, `msi-laptop`, and `nixos` (VivoBook).
GNOME/PaperWM remains available in GDM. Host adapters retain each machine's
graphics, keyboard, power controls and Windows configuration.

For ASUS, after pulling the committed source:

```sh
sudo nixos-rebuild switch --flake .#asus-fa608up --no-write-lock-file
```

Log out fully and choose **Niri** at the login screen once. See the
[shared Niri guide](docs/unified-desktop/NIRI.md) for controls, source paths,
validation and fallback. ASUS Niri uses password unlock; its existing login/sudo
Howdy configuration is preserved. Precision keeps its existing face broker.

## Dell Precision 7560

**`#precision` now includes the working isolated EGL worker by default.**
Use the normal rebuild command for both the Linux desktop and Windows Gaming:

```sh
sudo nixos-rebuild switch --flake path:/etc/nixos#precision --no-write-lock-file
```

No `--specialisation` flag or separate worker boot selection is needed for new
`#precision` generations. To prepare a generation without activating it, replace
`switch` with `boot`, then boot that generation's normal entry. Niri is not
restarted during a switch; an updated compositor executable takes effect at the
next Niri login, and kernel/driver updates require a reboot.

The worker implementation passed three same-session RTX A4000 round trips on
generation 195 with Looking Glass and HDMI. Generation 196 added the automatic
1080p at 74.973 Hz rule for the LG. Those are the recorded physical checkpoints;
promoting the same implementation to the default does not claim another hardware
test or an activation on the laptop.

- [Windows Gaming and Light: launch, play and shut down](WINDOWS-GUIDE.md)
- [Documentation and code index](docs/README.md)
- [Worker architecture, physical evidence and rollback](docs/niri/EGL-WORKER.md)

| Target | Purpose |
|---|---|
| `precision` | Daily desktop with the working EGL worker and matching Windows controller |
| `precision-base` | Previous ordinary desktop without the worker; explicit fallback |
| `precision-egl-worker` | Compatibility target with the old `egl-worker` specialisation |
| `precision-egl595`, `precision-egl620` | Historical native-renderer driver experiments, still based on `precision-base` |

Linux owns NVIDIA normally; Gaming uses the existing guarded handoff. No GPU is
reserved for Windows at boot. GDM, GNOME and PaperWM remain available. To prepare
the previous desktop as a fallback, use `nixos-rebuild boot` with
`--flake path:/etc/nixos#precision-base`, then reboot into its normal entry.
Existing known-good generations remain available; this change performs no cleanup.

## Other laptops

For a map of all four hosts, shared modules, and editing guidelines, start at
the [configuration index](docs/INDEX.md).

ASUS TUF Gaming A16 FA608UP (240 W adapter, Italian keyboard):
see [setup and feature guide](hosts/asus-fa608up/README.md), then use
`sudo nixos-rebuild build --flake .#asus-fa608up`.
The guide includes a helper to collect this laptop's disk configuration and GPU
addresses before the first build.

```sh
sudo nixos-rebuild switch --flake .#nixos
sudo nixos-rebuild switch --flake .#msi-laptop
```

Hardware is selected by the flake target: `precision` retains Intel/RTX A4000, its own disks,
German layout and Precision VM modules; `asus-fa608up` uses AMD/RTX 5070,
its own encrypted LVM disks, Italian layout and ASUS controls. Applications in
`configuration.nix` and `home/home.nix` are shared. ROG Control Center/asusctl,
Armoury/Aura shortcuts and the ROG background service are ASUS-only. The ASUS
Defender enablement remains host-specific; Cryptomator and CIFS tools are shared.

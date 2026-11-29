# Laptop NixOS configurations

## Dell Precision 7560

For Windows Gaming under Niri, use the **`egl-worker` boot specialization**
of `#precision-egl-worker`, not the ordinary `#precision` desktop. Generation
195 passed three same-session RTX A4000 round trips with Looking Glass and
HDMI. Generation 196 adds automatic 1080p at 74.973 Hz for the LG; it is
installed for boot but was not boot-tested at the 29 November 2026 checkpoint.

- [Windows Gaming and Light: launch, play and shut down](WINDOWS-GUIDE.md)
- [Documentation and code index](docs/README.md)
- [Worker architecture, physical evidence and rollback](docs/niri/EGL-WORKER.md)

The ordinary Precision configuration is `#precision`; it keeps Linux as the
default and GNOME/PaperWM as a fallback. Selecting a worker specialization
does not reserve the GPU for Windows at boot.

## Other laptops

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
Defender enablement and NAS mount remain host-specific; Cryptomator and CIFS
tools are shared. NAS credentials are referenced locally, never committed.

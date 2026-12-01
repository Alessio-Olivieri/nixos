# NixOS configuration index

Pick the row for your host or task. If ownership is unclear, check that target's
`nixosConfigurations` entry in [flake.nix](../flake.nix).

| Flake target | Machine | Where to look first |
| --- | --- | --- |
| `asus-fa608up` | ASUS TUF Gaming A16 | [Host module](../hosts/asus-fa608up/default.nix) and [setup and controls guide](../hosts/asus-fa608up/README.md) |
| `nixos` | ASUS Vivobook | [Hardware](../hardware-vivobook.nix) and [battery policy](../vivobook-battery-optimizations.nix). This is a different target from the TUF. |
| `msi-laptop` | MSI laptop | [Hardware](../hardware-msi.nix) and [MSI settings](../msi-specific.nix) |
| `precision` | Dell Precision 7560 | [Hardware](../hardware-configuration.nix), [NVIDIA](../precision-nvidia.nix), and [camera](../precision-camera.nix). Additional storage settings live directly in the flake. |

## Find the owner of a change

| Task | Start here |
| --- | --- |
| System packages, desktop, services | [Shared configuration](../configuration.nix) or [system modules](../modules/) |
| User applications and settings | [App modules](../home/modules/), [local packages](../home/packages/), [shared Home Manager entry](../home/home.nix) |
| Precision Windows VM | [Usage](../WINDOWS-GUIDE.md), [configuration](../precision-windows.nix), [implementation/tests](../modules/precision-windows/) |
| TUF Windows VM | [Usage](../hosts/asus-fa608up/windows.md) or [configuration](../hosts/asus-fa608up/windows.nix) |
| Precision display experiments | [GPU/VM handoff](../gpu-vm-handoff.md) or [operator notes](../maintenance/OPERATOR-NOTES.md); candidate builds differ from `precision`. |
| Inputs or checks | [Declarations](../flake.nix); [locked revisions](../flake.lock) only for version questions |

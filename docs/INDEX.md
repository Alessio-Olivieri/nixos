# NixOS configuration index

Start with the **flake target**, not the hardware filename. The
`nixosConfigurations` section of [flake.nix](../flake.nix) lists the modules
each machine actually loads. Follow their `imports` for the rest of the tree.
See [best practices](BEST-PRACTICES.md) for how to edit and validate a target.

| Flake target | Machine | Where to look first |
| --- | --- | --- |
| `asus-fa608up` | ASUS TUF Gaming A16 | [Host module](../hosts/asus-fa608up/default.nix) and [setup and controls guide](../hosts/asus-fa608up/README.md) |
| `nixos` | ASUS Vivobook | [Hardware](../hardware-vivobook.nix) and [battery policy](../vivobook-battery-optimizations.nix). This is a different target from the TUF. |
| `msi-laptop` | MSI laptop | [Hardware](../hardware-msi.nix) and [MSI settings](../msi-specific.nix) |
| `precision` | Dell Precision 7560 | [Hardware](../hardware-configuration.nix), [NVIDIA](../precision-nvidia.nix), and [camera](../precision-camera.nix). Additional storage settings live directly in the flake. |

## Find the owner of a change

| Task | Start here |
| --- | --- |
| Change a shared system package, desktop default, or service | [configuration.nix](../configuration.nix), then the relevant [system module](../modules/). Check which hosts import it before editing. |
| Change a user's shell, editor, or application settings | [home/home.nix](../home/home.nix) imports [Home Manager modules](../home/modules/); [home/packages/](../home/packages/) contains local package definitions. All four targets load the same Home Manager entry point. |
| Change Windows VM behavior | For Precision, start with the [Windows guide](../WINDOWS-GUIDE.md), then [precision-windows.nix](../precision-windows.nix) and its [implementation and tests](../modules/precision-windows/). For the TUF, use the [ASUS Windows guide](../hosts/asus-fa608up/windows.md) and [ASUS VM module](../hosts/asus-fa608up/windows.nix). |
| Investigate Precision GPU or display experiments | Read the [GPU/VM handoff](../gpu-vm-handoff.md) and [maintenance notes](../maintenance/OPERATOR-NOTES.md). Check the flake to distinguish candidate builds from the normal `precision` output. |
| Find inputs, versions, or automated checks | [flake.nix](../flake.nix) declares inputs and names the checks; [flake.lock](../flake.lock) records resolved revisions. |

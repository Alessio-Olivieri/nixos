# Precision: four graphics packages pinned, the system follows main

## Policy

All four hosts use the main `nixpkgs` NixOS modules and the main Home Manager
input. The Precision alone exports four packages from the fixed June input:

| Package | Preserved baseline | Reason |
| --- | --- | --- |
| Niri | 26.04 plus the existing cleanup and isolated EGL-worker layers | Keep the reviewed GPU-release implementation and controller identity |
| Xwayland Satellite | 0.8.1 plus the existing global-removal backport | Keep the reviewed Xwayland fix |
| Mutter | 50.1 plus the existing lifecycle patches | Preserve the GNOME Gaming fallback |
| GNOME Shell | 50.1, built against the final selected Mutter | Keep Shell's linked libraries, introspection data and schemas compatible |

`nixpkgs-precision` remains fixed to
`a0374025a863d007d98e3297f6aa46cc3141c2f0`. It supplies packages only; it no longer
constructs the Precision NixOS system. `home-manager-precision` is removed.
The ordinary kernel, NVIDIA driver, system services, stable applications,
Home Manager, GDM and GNOME Session use the main inputs. Shared unstable
applications and the VS Code extension overlay keep their existing inputs.
No host disk configuration, boot configuration, theme, monitor override, user
profile or VM image is copied between laptops.

The four pinned derivations retain their own June build/runtime dependencies
in `/nix/store`. That includes libraries used by those programs; it does not
replace the main system's default libc or Python. Side-by-side old and new
closures use more disk space. The EGL worker retains June libglvnd/libgbm and
Python through the same recipe. Its runtime driver loading still crosses into
`/run/opengl-driver`, which is supplied by the upgraded host.

## Why this overlay is arranged this way

`modules/precision-graphics-pins.nix` is imported only by `precision-base`, so
all Precision variants inherit it and the ASUS/MSI/VivoBook do not. It uses
`lib.mkBefore` to provide the raw June packages before the existing patch
layers. The pinned Shell uses `mutter = final.mutter`, ensuring both daily and
historical candidate desktops actually load their selected patched Mutter.
The existing version assertions and Windows compositor guards remain intact.

The patch recipes use `maintenance/precision-graphics-pkgs.nix` to obtain June
tools and dependencies explicitly. The main NixOS/Home Manager package set
remains current. Historical standalone compositor packages keep the June
source; their VM tests use modern NixOS with an explicitly matched June Shell.
The default validation does not build historical system variants.

## Install the downloaded bundle

From the extracted `precision-package-pins` directory:

```bash
bash install.sh /etc/nixos --dry-run
bash install.sh /etc/nixos
```

The second command applies the source migration, reconciles the lock without
updating retained input revisions, evaluates package/host assertions, then
builds focused checks and both complete daily systems sequentially. It leaves
a private source backup and validation logs outside `/etc/nixos`. It never
activates a generation, restarts a session, reboots, deletes generations,
stages files, commits, or pushes. The preview is optional.

For source installation and evaluation only:

```bash
bash install.sh /etc/nixos --eval-only
```

That mode does not prove that the packages build. Resume the full validation
later with:

```bash
bash /etc/nixos/maintenance/validate-precision-package-pins.sh /etc/nixos
```

The installer accepts both the original uploaded source and the earlier
whole-host compatibility-pin patch. It applies only matching patch hunks and
retains unrelated edits and the Git index. If a target hunk or an existing new
payload file has diverged, it stops before writing source files. Reapplying
the installed source migration is harmless. Source backups include the original
lock as a reference; the installer does not overwrite your configuration with
the old uploaded archive.

## Lock policy and Git

The lock step is `nix flake lock`, not an unrestricted `nix flake update`.
The installer checks the proposed lock graph before accepting it: retained
root inputs must keep their exact locked sources, including transitive inputs;
only adding the fixed June package input and removing the obsolete pinned
Home Manager input is allowed. Existing source/lock changes remain yours.

The main input must already have been updated from the June baseline. If the
report says it is still June, update the main inputs deliberately, without
changing the fixed graphics URL:

```bash
cd /etc/nixos
nix flake update nixpkgs home-manager nixpkgs-unstable nix-vscode-extensions
bash maintenance/validate-precision-package-pins.sh /etc/nixos
```

Validation uses `path:/etc/nixos` so newly installed files are visible before
staging. Git-backed flakes omit untracked files. Review and add all files in
the bundle's `CHANGED-FILES.txt`, plus the reconciled `flake.lock`, before
committing and pushing. `git diff --cached` may also contain work you had staged
before installation: review it instead of blindly committing unrelated work.

## Validation and activation

The report verifies the main host source/revision, ordinary systemd/libc,
current default kernel source, current kernel-coupled NVIDIA selection, exact
patched June derivations, common controller/session package ownership, and
ASUS isolation. It also checks the Shell/Mutter connection of retained
historical candidates without building those systems. A libc major/minor
boundary crossing is blocked pending review because driver loading crosses
between the pinned programs and current host libraries.

The full validator builds only the two daily system targets, with one local
build job at a time. Successful system outputs get external GC roots so they
survive ordinary garbage collection. Logs and `report.json` are under the
printed per-user `~/.local/state/nixos-package-pins/validation-*` directory
(or the corresponding XDG state directory). These links retain storage until
you intentionally remove them; the validator does not perform cleanup.

After the full validator succeeds, save work and stop any Windows VM. On the
Precision, choose the new generation for the next boot:

```bash
sudo nixos-rebuild boot --flake path:/etc/nixos#precision --no-update-lock-file
sudo reboot
```

`boot` builds/installs a boot generation and leaves the running system alone.
The reboot loads the selected kernel, its matching NVIDIA module, and a fresh
desktop session together. `switch` is also available for deliberate live
activation, but a kernel/driver change still needs a reboot to take effect.

After logging back in, check the panel/external display, audio, lock/unlock,
resume, and the existing Windows GPU release/return workflow. Use the existing
WINDOWS-GUIDE.md qualification procedure; no qualification flag is bypassed.
The previous physical GPU results cover the old kernel/driver combination,
not this updated host. A successful build establishes package compatibility
at build time, not successful physical GPU transfer.

After reviewing the change and completing your host checks, commit and push.
On the ASUS, the usual workflow remains:

```bash
cd /etc/nixos
git pull --ff-only
sudo nixos-rebuild switch --flake path:/etc/nixos#asus-fa608up --no-update-lock-file
```

## Verify what changed

```bash
nixos-version
uname -r
niri --version
nvidia-smi
cd /etc/nixos
nix eval --json --no-update-lock-file path:/etc/nixos#precisionPackagePinsReport
```

The NixOS revision should now follow the main input rather than the June pin.
Niri should still identify itself as the existing `precision-egl-worker-1`.
The report records exact revisions, versions and derivation paths; it is more
informative than the visible NixOS version alone.

## Rollback

Source rollback and generation rollback are separate operations. To revert
this source migration before committing, pass the exact backup directory
printed by the installer:

```bash
bash rollback.sh /absolute/path/to/printed-backup --dry-run
bash rollback.sh /absolute/path/to/printed-backup
cd /etc/nixos
nix flake lock
```

Rollback checks all changed files first and refuses to overwrite subsequent
source edits. It leaves the Git index and current lock in place; `nix flake lock`
reconciles the restored input declarations. The original lock is also in the
backup for inspection. No runtime system change happens during source rollback.

If the new system has already been selected/booted and is unusable, choose a
known-good earlier generation from the boot menu. Restoring source alone does
not replace the active kernel or compositor. Keep existing generations while
qualifying this upgrade.

## Verification limits of this bundle

The author checked Nix grammar, migration application, source preservation,
idempotence, rollback and validator orchestration in a separate workspace.
A real Nix evaluator/build daemon and the laptop's graphics hardware were not
available there. The included validator is the actual Nix evaluation/build gate
on your laptop. Neither a source patch nor a mock-Nix test proves the complete
system builds or that GPU handoff works.

## References

- Nixpkgs overlays/overrides: https://nixos.org/manual/nixpkgs/stable/#chap-overlays
- Nix flake lock (existing locked inputs are retained): https://nix.dev/manual/nix/stable/command-ref/new-cli/nix3-flake-lock.html
- NixOS rebuild modes: https://nixos.org/manual/nixos/stable/#sec-changing-config
- Exact June GNOME Shell recipe (Mutter/GJS linkage): https://github.com/NixOS/nixpkgs/blob/a0374025a863d007d98e3297f6aa46cc3141c2f0/pkgs/by-name/gn/gnome-shell/package.nix

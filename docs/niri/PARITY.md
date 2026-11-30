# Precision Niri feature parity

## Current integration

The normal `#precision` configuration includes the isolated EGL worker and owns
this Niri desktop, its Home Manager configuration, authentication broker, and
device controls. `#precision-base` retains the previous desktop without the worker.
The Windows controller pins the same Niri package as the session. It uses the existing
machine inputs and Windows installation. It does not depend on the trial folder
in Downloads or on an external `machine` flake input.

GNOME, GDM and PaperWM remain available while this candidate is qualified. This is
an integrated candidate with replacement features, not evidence that every
feature has passed on the physical Precision 7560. Earlier trial observations do
not automatically validate this changed generation. Final automated build/test
results belong in `STATUS.md`; the operator checklist is `VALIDATION.md`.

The input lock is unchanged from the uploaded baseline:

```text
7600e332101bd7a4623313d5042f06df0e0da68280abcd86ec61585f6f139ace
```

The fresh 28 November 2026 candidate is `2026-11-28.3`: Niri is
`/nix/store/jy3q0bdvjzfc0958fvlbdzxh7v176q40-niri-26.04`, its runtime marker is
`precision-gpu-diagnostic-3`, and fix `79aaba68930a674540f7deac8a5dd6106cf15dd7`
is included. Generated KDL selects the exact
`/nix/store/94szinmsbvz65kils63xax38csbinly8-xwayland-satellite-0.8.1/bin/xwayland-satellite`
binary and parses successfully. The guarded update touched exactly 8 paths;
validator exit was 0 and 239 focused cases, the full toplevel and normal checks
passed. `flake.lock` and the 30-second deadline are unchanged.

Generation 192 is boot-prepared at
`/nix/store/hyrr56jf2r6cx151dwkb6z2cskmf0dsn-nixos-system-precision7560-niri-26.05.20260611.a037402`.
`/run/booted-system` and `/run/current-system` remain generation 191 with
historical marker `precision-gpu-diagnostic-2`. No activation or hardware
release/run occurred. The prior 30-second owner-release failure and earlier X11
exit remain historical failures, not candidate-192 results. NVIDIA release and
hardware remain unqualified. The separate helper acknowledgment gap—accepting an
already-matching output layout before GPU re-add ends—remains distinct. Stale
bundle references to `diagnostic-2`/`.2` are historical discrepancy only, not
configuration proof.

## Feature matrix

“Present” below describes the candidate source and policy. Physical acceptance
remains pending unless a dated observation for this exact generation is recorded
in `VALIDATION.md`.

| Feature | Candidate implementation | Remaining physical acceptance |
| --- | --- | --- |
| Session and login | Niri session selected through retained GDM; GNOME/PaperWM fallback retained | Boot identity, login, full logout/session round trip |
| Desktop essentials | Waybar, Fuzzel, Mako, wallpaper, tray, settings and power menus | One bar/daemon instance, working launchers and notifications |
| PaperWM-style navigation | Scrolling columns, ten named workspaces, movement, overview, width presets, tabbed and floating layouts | German keyboard, actual shortcuts, preferred layout behavior |
| Displays | Intel render device pinned; NVIDIA remains available for Linux-connected displays outside Gaming | Each connector, hotplug, scale, placement, focus and recovery |
| Audio and input | Existing PipeWire/WirePlumber; volume, mute, microphone, media and brightness controls | Speakers, headset, microphone, keys and post-resume state |
| Bluetooth | Overskride talks to inherited BlueZ; existing power-on-boot policy retained | Pairing, accessory operation, reconnect, suspend/resume |
| Phone integration | Niri-bound KDE Connect daemon and indicator; required ports declared | Pairing, discovery and transfers; GSConnect-specific state is not migrated automatically |
| Themes | Shared safe `switch-theme` implementation, Catppuccin Mocha/Latte and Papirus; Niri schedule selects light at 07:00 and dark at 20:00 local time | GTK application rendering, existing custom CSS preservation, GNOME round trip; no application should be killed to switch theme |
| Night Light | Niri-bound wlsunset schedule, 20:00–06:00 local time at 3509 K; menu can disable it until next login | Real gamma change on each Linux-owned display; neutral color after disabling/logout |
| Clipboard and QR | One private runtime clipboard history; marked-sensitive offers excluded; QR encode and selected-screen decode | Text/image selection, marked-sensitive exclusion, logout clearing, QR content and temporary-file cleanup |
| Headset controls | Pinned HeadsetControl integration with device/capability-aware menu and device access rules | The actual supported headset, battery report, supported settings and disconnect handling |
| Charging controls | Existing Dell charging helper exposed through the desktop menu; configured 75–80% default retained; temporary choices require firmware readback | N/A while the battery is removed; no-battery message should work now |
| Power/profile | F9 profile helper retained; dim at four minutes, lock at five, displays off at ten; battery-only hibernate at fifteen minutes; keep-awake support | Brightness restoration, inhibitors, lock readiness, separate suspend and hibernate resumes |
| Physical power button | Niri delegates the key to logind's hibernate policy | One controlled press, hibernate capability, lock/resume and inhibitors |
| Niri face unlock | Unprivileged Swaylock uses a bounded root face-authentication broker; Enter starts an attempt; normal password path retained | Camera/IR, enrollment, correct/wrong face, failed or absent broker/camera, ordinary password and post-sleep unlock |
| Other authentication | Reviewed Howdy-before-password GDM/login/sudo policy; additional PAM services are explicit opt-ins | Face and password behavior for each enabled service, keyring behavior |
| File chooser, capture and secrets | GTK file chooser, GNOME screencast portal and GNOME keyring retained for the Niri session | Application file dialogs, OBS/browser sharing, secrets and removable-media access |
| Windows Light | Existing guest through QXL/SPICE; NVIDIA stays with Linux | Resize, input, audio, USB, clean shutdown and unchanged Linux displays |
| Windows Gaming in GNOME | Established repaired-Mutter path preserved | Regression cycle after this integration |
| Windows Gaming in Niri | Guarded release/recovery implementation; **explicit diagnostic opt-in is enabled but remains unqualified** | Keep AC connected, deliberately boot generation 192, verify the active marker, then one disposable X11 window release/return cycle only if desktop/X11 is healthy; no Windows; stop if NVIDIA ownership remains or health is uncertain, then collect with `collect.sh` |
| Looking Glass | Existing pinned client/guest/kvmfr combination retained for Gaming | Native Wayland frames, capture/release, audio, reconnect and clean shutdown |
| TI-Nspire and DualShock USB | Existing automatic forwarding retained in both Windows modes; exact device identities and active-session access rules | Attach before launch, insert/reinsert, port changes, two gamepads, pause/resume and return to Linux |

Clipboard exclusion can only use the sensitivity metadata applications provide.
It is not a guarantee that arbitrary applications mark every password or secret.
Charging presets are temporary firmware choices; edit the existing declarative
power policy to change the persistent default. Theme state is intentionally shared
with GNOME, while the Niri watcher and other Niri desktop daemons stop with the
Niri session.

## Authentication boundary

The root broker authenticates only the existing `lexyo` account through one
fixed face-only PAM service and an account-validity check. It resolves the
non-root UID from the installed account database and pins that identity throughout
the attempt; it does not assign a new UID or accept a caller-selected account. It verifies the
socket peer and the intended active local Niri lock session. The client verifies
the root-owned socket and peer. No password, username selector, command, face
model or reusable token crosses this protocol. Camera/model access remains with
the bounded root worker; Swaylock is not made setuid and models remain root-owned.

The face rule is sufficient, followed by the ordinary password and final-denial
rules. Missing models, camera errors, incorrect faces, unavailable workers and
timeouts must preserve password recovery. Face authentication is a convenience
factor; it does not provide a password token for the keyring. A separate keyring
password prompt may therefore be expected after face login.

Enrollment is an operator action through the restricted `precision-howdy-enroll`
launcher. No rebuild enrolls faces or copies biometric data into the repository or
Nix store. The camera remains the inherited `/dev/video2` assignment until the
operator verifies its IR identity; the node number alone does not prove that.

## Windows and GPU invariants

Both modes retain `/home/lexyo/windows-11`, its disk, OVMF variables and TPM state.
The controller keeps one installation lock and refuses another copy of that guest.
Light uses its existing 8 GiB QXL/SPICE configuration. Gaming retains 16 GiB,
the existing Looking Glass configuration and 128 MiB `/dev/kvmfr0` allocation.

Only the NVIDIA graphics and audio functions `0000:01:00.0` and `0000:01:00.1`
enter the Gaming handoff. The Intel internal panel must remain active for Niri
qualification. A monitor connected to a NVIDIA-wired port cannot simultaneously
be a Linux display while Windows owns that GPU. Looking Glass displays the guest
on the Linux side; it does not share ownership of the physical NVIDIA connector.
Other connectors must be identified from the actual laptop topology rather than
assumed to use either GPU.

TI-Nspire CX II forwarding stays constrained to `0451:e022`; DualShock 4 forwarding
stays constrained to `054c:09cc`. The calculator's automatic/pause/resume control
and independent gamepad reconciliation remain. No whole USB controller is added
to passthrough. Gamepad player ordering can change after reconnection.

For Gaming, the controller and privileged helper independently check admission.
Niri admission pins the service executable and generated configuration, rejects
ambiguous sessions, verifies IPC ownership, and requires the internal Intel
output. Candidate KDL is parsed before the controlled runtime include changes.
The root helper still requires the expected PCI/IOMMU/driver topology and zero
GPU owners before unforced driver handoff. It does not kill Linux applications
to obtain the GPU.

After the guest actually exits, the existing driver/DRM/CUDA/power recovery runs,
then the same Niri session and output layout must be recovered. GPU failure and
display failure remain separate persistent states. A failed compensating display
restore during initial detachment is also retained, rather than reported as an
ordinary stopped VM. A missing or empty controlled include is normalized safely;
unknown contents are never overwritten automatically.

The current explicit diagnostic setting is:

```nix
services.precision-windows.niriGamingEnabled = true;
```

This is independent of launcher filtering and is only permission to perform a
supervised qualification check; Gaming remains **unqualified** after the
30-second owner-release failure. The next release/return check must stop before
Windows if an NVIDIA owner remains or desktop/X11 health is uncertain. That workflow is defined in `VALIDATION.md`. No Windows is part of this next
check, and successful builds or source tests do not authorize starting it. To
withdraw generation 192's boot preparation, use
`sudo nixos-rebuild boot --rollback` without switching or rebooting as part of
documentation work.

## Repository ownership and remaining migration work

- `modules/precision-niri/` owns the compositor, desktop integration and power helper.
- `modules/niri-replacements/` owns the replacement device/appearance controls and shared theme helper.
- `precision-camera.nix` imports `modules/niri-auth/`, which owns the authentication policy and broker.
- `modules/precision-windows/` and `precision-windows.nix` retain guest/GPU/USB ownership.
- `modules/precision-niri/desktop/outputs.kdl` and `local.kdl` hold reviewed persistent customization. Do not edit generated store files.
- `~/.config/niri-trial/windows-gpu.kdl` is the controlled mutable exception used only during the GPU lifecycle; it is not a personal customization file.

GNOME removal is a later change after this generation's desktop, authentication,
Windows and hardware checklist passes. Keep package ownership for file managers,
portals, keyrings and shared tools explicit when that removal is prepared. The
continued GNOME fallback here must not be presented as a completed GNOME removal.

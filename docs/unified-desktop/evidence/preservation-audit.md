# V2 preservation audit — third archive

**Result: PASS for source preservation.** The V2 working tree retains the supplied default worker desktop and its matching Windows/GPU infrastructure. This audit performs no activation or physical test.

## Baseline change since V1

Compared `validation/baseline-manifest.json` for `nixos-config(3).zip` with the previous package’s `evidence/baseline-manifest.json`. Both describe 286 files. Exactly ten existing files changed; none was added or removed. The current manifest’s content hashes, sizes and modes were independently checked against the extracted third archive.

| Changed baseline file | Meaning in the supplied third archive |
|---|---|
| `flake.nix` | Daily `precision` now extends `precision-base` with the isolated worker. Recovery and legacy targets explicitly use `precision-base`. |
| `maintenance/egl-worker-host.nix` | Shared worker overlay/tag module for the default desktop and legacy specialisation. |
| `README.md` | Updated upstream baseline documentation for default selection, evidence or recovery. |
| `WINDOWS-GUIDE.md` | Updated upstream baseline documentation for default selection, evidence or recovery. |
| `docs/README.md` | Updated upstream baseline documentation for default selection, evidence or recovery. |
| `docs/niri/EGL-WORKER.md` | Updated upstream baseline documentation for default selection, evidence or recovery. |
| `docs/niri/PARITY.md` | Updated upstream baseline documentation for default selection, evidence or recovery. |
| `docs/niri/PLAN.md` | Updated upstream baseline documentation for default selection, evidence or recovery. |
| `docs/niri/STATUS.md` | Updated upstream baseline documentation for default selection, evidence or recovery. |
| `docs/niri/VALIDATION.md` | Updated upstream baseline documentation for default selection, evidence or recovery. |

The worker implementation, Rust bridge, Niri/Smithay patches, Windows controller/qualification logic, Looking Glass and hardware sources did not change between the recorded baselines apart from the explicit worker-host module above. The file-level hashes are retained in the JSON companion.

## Eight output definitions preserved

Removing only V2’s pinned `zen-browser` input block from the patched `flake.nix` reproduces the third archive’s complete file byte-for-byte. Thus every output, base relationship and historical candidate-package definition is preserved. Existing lock nodes and original root inputs are unchanged; `zen-browser` is the sole added node/input.

| Output | Preserved role |
|---|---|
| `precision` | Daily Precision desktop; precision-base plus maintenance/egl-worker-host.nix directly; no specialisation selection needed |
| `precision-base` | Previous ordinary Precision desktop and shared hardware/application base; explicit Linux recovery target |
| `precision-egl-worker` | precision-base plus legacy egl-worker specialisation |
| `precision-egl595` | precision-base plus historical egl595 native-renderer driver-trial specialisation |
| `precision-egl620` | precision-base plus historical egl620 native-renderer driver-trial specialisation |
| `nixos` | VivoBook |
| `msi-laptop` | MSI laptop |
| `asus-fa608up` | ASUS FA608UP |

`precision` applies the worker directly, so a new normal Precision generation does not require a specialisation selection. `precision-egl-worker`, `precision-egl595` and `precision-egl620` retain their original specialisations on `precision-base`; the worker is not overlaid twice. Historical lifecycle/scanout/HDMI candidate packages also remain based on `precision-base`.

## Protected source groups

| Group | Files checked | Result |
|---|---:|---|
| egl worker and trials | 31 | Exact content and mode match between archive3 and V2 |
| windows controller and looking glass | 31 | Exact content and mode match between archive3 and V2 |
| hardware and gpu policy | 11 | Exact content and mode match between archive3 and V2 |
| niri foundation and output overrides | 5 | Exact content and mode match between archive3 and V2 |

The JSON lists every checked path and its SHA-256. These groups include `precision-nvidia.nix`, all hardware files recorded in the manifest, `modules/precision-desktop-gpu.nix`, `precision-windows.nix`, `precision-vfio.nix`, the complete `modules/precision-windows/` tree, the worker implementation and tests, and Niri’s output/local override files.

The unchanged worker package advertises `precisionIsolatedOutput = true`; the unchanged Windows package uses that flag to select the worker-specific preflight-pause and restore-ack controller patches. `precision-windows.nix` still pins the guard to the configured Niri executable and configuration. The existing Intel-only browser wrapper target is reused; NVIDIA ownership and admission rules are not changed.

## Narrow adjacent changes

| File | Reviewed scope |
|---|---|
| `modules/precision-gpu-indicator/collector.py` | Only four Zen process aliases; application classification, not ownership or admission logic |
| `modules/precision-gpu-indicator/extension/stylesheet.css` | Appearance uses system/theme semantic colors |
| `modules/precision-niri/default.nix` | Theme validation inputs and both palette parser checks; session launcher/render policy remains unchanged |
| `modules/precision-niri/home.nix` | Runtime theme file paths, live Waybar style reload, theme import and appearance include |
| `modules/precision-niri/desktop/config.kdl` | Focus colors moved to appearance include, Zen browser shortcut and PiP matching; output/local and windows-gpu.kdl includes retained |
| `modules/precision-niri/desktop/desktop.py` | Private appearance-directory path only |
| `modules/precision-niri/desktop/waybar.css` | Palette reference/template only; generated light/dark styles supplied by the theme adapter |

The GPU collector comparison was additionally checked by removing exactly the four Zen alias entries and comparing the complete file to the baseline. Niri’s exact optional `windows-gpu.kdl` include remains present. Niri session execution, output handling and the admission/restore mechanisms remain unchanged; its appearance inputs and generated configuration paths can still change as part of the requested theme integration.

Across paths already present in archive3, V2 changes 27 and removes 5. The five removals are three superseded Kitty theme files and the two retired GTK4 blanket-override validation files. No protected GPU/hardware file is removed. Newly added theme/browser implementation files are outside that baseline-path count.

## Physical evidence and rollback

The user reports passing checks up to the Windows Gaming, Looking Glass, GPU-release and Linux GPU-reinitialization stage. Completion of that named stage is not assumed. The supplied baseline documentation separately preserves its generation-195/196 physical history. This source audit does not establish acceptance of a newly activated theme/browser generation or bypass the existing running-session qualification guards.

**V2 source rollback restores the third archive’s worker-based `precision`.** It does not recreate the second archive’s former default. Selecting `precision-base` is a distinct recovery decision that returns to the earlier native-renderer Linux desktop; worker Gaming qualification does not automatically apply to it. Generation rollback and browser-profile restoration remain separate operations.

Local evidence: `preservation-audit.json`, `baseline-manifest.json`, the compared `flake.nix` / `flake.lock`, and the protected source paths enumerated in the JSON. Full derivation evaluation and other execution results are reported separately in `VALIDATION.md`.

## Evaluated worker identity

`worker-identity.json` independently confirms that archive3 and V2 select exactly the same Niri worker, NVIDIA driver and Intel-only wrapper outputs, the same `niri`/`egl-worker` tags, and the same enabled Gaming settings. Generated appearance/browser configuration paths still change, so the running session must satisfy the existing guard after activation.

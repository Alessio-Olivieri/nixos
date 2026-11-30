> Historical V2 validation, before the Firefox-only follow-up. This evidence does not establish a successful build or hardware test of the follow-up. Dedicated removed-browser evidence files have been retired.

# Validation report — V2, 30 November 2026

V2 targets **`nixos-config(3).zip`**, preserving its worker-based `#precision` default. Your latest update reports passing the checks up to the Windows Gaming, Looking Glass, GPU-release and Linux GPU-reinitialization stage. This report does not assume that the named stage has also passed. All agent checks below ran in a separate validation environment. No real browser profile was migrated, no target NixOS generation was activated, and no target desktop or Windows VM was started.

## Fixes proved with executable checks

### 1. Code/Codium package collision

The original equal-priority combination was built as a negative control and reproduced an actual `buildEnv` collision under `lib/vscode` (the first conflicting path in this run was `resources.pak`; the user's failure named `locales/zh-CN.pak`).

The corrected environment uses the actual evaluated Home Manager packages and normal `ignoreCollisions = false`, with only Codium given `lib.lowPrio`. **That combined environment built successfully.** VS Code was built from the pinned binary archive and Codium was substituted. Both installed profile commands subsequently returned exit 0 from isolated `--version` checks: Code **1.119.0**, Codium **1.116.02821**.

Inspection of both actual launchers confirmed their own immutable `VSCODE_PATH`, runtime and CLI. Both commands, all four application/URL-handler desktop entries, the same twelve managed extensions per editor, mutable extension directories and shared settings link remain intact. Codium's complete private locale file remains present even where Code supplies the merged profile link.

Evidence: `evidence/VSCODE-COLLISION-FIX.md`, `vscode-check-summary.json`, `vscode-profile-check.json`, `vscode-fixed-build.json` and the successful/expected-failure logs.

### 2. Migration tests with running browsers

The transaction fixtures now isolate the imported process guard instead of consulting unrelated real desktop processes. Independent tests still exercise the **unchanged production guard**, including refusal before copying and immediately before commit. Actual migration continues to require closed browsers.

The suite ran with harmless same-user processes named `firefox` and `zen` alive throughout. The real production guard rejected those processes while the isolated fixture transactions succeeded. **All 32 browser/migration tests passed on both Python 3.12.14 and Python 3.13.13.** ResourceWarnings were treated as errors and none appeared. The SQLite fixture now explicitly closes connections; production SQLite validation already did so and was not weakened or changed.

Evidence: `evidence/migration-test-fix.md`, `migration-tests-summary.json`, and both interpreter logs.

### 3. Actual Zen/ABDM build and bounded browser smoke test

The selected **Zen 1.24.3b final package**, **AB Download Manager 1.11.0**, and installed **unified-zen-tools** all built successfully. The prior release's disk-capacity failure is superseded by this V2 build. The actual browser returns `Mozilla Zen 1.24.3b` with exit 0.

The installed native-host checker passes against the real built files: manifest name `com.abdownloadmanager`, `stdio` type, exact `firefox-integration@abdownloadmanager.com` allowlist, absolute executable path and available browser launcher. An offline headless `about:blank` run with an explicit disposable profile also exits 0 and produces a valid 800×600 PNG. No personal profile, website account, sandbox-disable flag or native-host ping was used. The blank screenshot is an intermediate test output, not a deliverable.

This establishes package startup and manifest configuration. It does **not** establish a real Wayland session, Intel/NVIDIA selection, visible theme behavior, or the browser extension's end-to-end native connection. Those remain local checks below.

Evidence: `evidence/zen-closure-build.json`, `zen-runtime-smoke.json`, `zen-native-manifest.json`, `zen-headless.json` and related logs.

### 4. Native-messaging ownership across host updates

The actual Zen wrapper's imperative registration was found to replace Home
Manager's per-file link. The current manifest still worked, but the pinned
Home Manager collision checker rejected a changed host manifest on a later
activation, including with the configured `HOME_MANAGER_BACKUP_EXT=hm-bak`.
The negative-control fixture reproduced that failure.

V2 disables Zen's duplicate registration writer and retains Home Manager's
existing shared Mozilla registration through the required Firefox module.
The rebuilt wrapper leaves the managed symlink untouched. Both unchanged- and
changed-host activation fixtures now pass, and the final package's version,
installed manifest checker and offline headless smoke checks pass again.
Firefox need not be running. No private browser state or actual Home Manager
activation was used in these fixtures.

Evidence: `zen-native-hm-conflict.json` and
`zen-native-hm-conflict-fixed.json`, with their logs and the browser validation
summary.

## Source and evaluation results

| Check | V2 result | Scope |
|---|---|---|
| All Nix source files | **92 parsed successfully** | Actual Nix 2.31.2 `nix-instantiate --parse` |
| Python source files | **78 parsed successfully** | AST parse without import-time side effects |
| Shell syntax | **7 scripts passed** | Repository/distribution entry points and evaluated launcher evidence |
| Four main outputs | **All evaluated** | Full `config.system.build.toplevel.drvPath`, including Home Manager: `precision`, `nixos`, `msi-laptop`, `asus-fa608up` |
| Recovery output | **Evaluated** | `precision-base` |
| Three legacy Precision outputs | **All evaluated** | `precision-egl-worker`, `precision-egl595`, `precision-egl620` |
| Applicable specialisations | **All three evaluated** | `egl-worker`, `egl595`, `egl620` |
| Zen enable/default | **Evaluated for all eight outputs** | Browser enabled and `BROWSER=zen-beta` |
| Worker/driver/Intel-wrapper identity | **Exactly unchanged** | Baseline and V2 resolve identical package paths, tags and Gaming-enable settings; `evidence/worker-identity.json` |
| Protected source preservation | **78 files identical** | Worker patches/source, compositor foundation, controller, Looking Glass, drivers, hardware and GPU policy |
| Previous flake inputs | **Preserved** | Original nodes/root mappings unchanged; only the pinned Zen input added |
| Installer fixtures | **13 passed** | Real temporary Git repositories, conflict refusal, path/mode safety, dirty/staged/untracked work and rollback |
| Final patch | **Applied and rolled back on the exact third archive** | Full before/after bytes and modes, repeat no-op, exact Git index preservation, direct `git apply` and reverse verification |

Full evaluation uses the final working modules with the exact locked dependency graph from the materialized input snapshot, avoiding repeated full repository copies. Local `path:/etc/nixos#…` commands below use the normal flake interface. No dependencies were silently updated.

`#precision` resolves to the same worker package as the third archive:

```text
Niri:       /nix/store/77wvj13nwfvmj5nvb8p3z6d4j0kzbq70-niri-26.04
NVIDIA:     /nix/store/rfacrwa133a0xibh0qig0lrva3n51bhz-nvidia-x11-595.71.05
Intel-only: /nix/store/1gb4v5bi9jkf8h1yjxi8738md9l4k45x-intel-only
```

The `niri` and `egl-worker` tags, `gamingEnabled=true` and `niriGamingEnabled=true` also match exactly. Generated Niri configuration paths can change as appearance and browser bindings change; the existing guard must validate the newly adopted session.

## Regression suites rerun for V2

| Suite | Total | Passed | Skipped | Blocked/error |
|---|---:|---:|---:|---:|
| Browser helpers and migration — Python 3.12 | 32 | 32 | 0 | 0 |
| Same browser suite — Python 3.13 | 32 | 32 | 0 | 0 |
| Niri replacements/common theme controller | 26 | 25 | 1 | 0 |
| Obsidian appearance merge | 3 | 3 | 0 | 0 |
| Niri desktop helpers | 9 | 9 | 0 | 0 |
| GPU indicator | 17 | 17 | 0 | 0 |
| Existing Windows infrastructure | 122 | 115 | 0 | 7 |
| Distribution installer fixtures | 13 | 13 | 0 | 0 |

The optional QR-renderer test is skipped because its renderer is unavailable. The seven original Windows tests still encounter this environment's `PermissionError: [Errno 1] Operation not permitted` when creating AF_UNIX sockets. They are recorded as blocked, not passes. The Windows implementation and tests were not altered to hide the restriction. Your reported progress on the physical machine is separate from these fixture results; the named Gaming/Looking Glass/GPU-handoff stage is not counted as passed.

## Unchanged theme evidence carried forward

The actual generated-asset build, customized Catppuccin extension build, palette checks, Starship non-palette equality and light/dark Niri/Fuzzel parser checks from **29 November** are retained as prior-release evidence. Their source implementation is unchanged in V2; the affected regression suites were rerun as shown above. These are not represented as new visible application tests.

The earlier asset derivation built at `c55hh07mbxfxivbvan7dy29dbzk27fgf-unified-catppuccin-assets`. The customized extension 3.19.0 built at `kd4a5gfzdw2mfg8b8mgn4z1zrviw8whk-vscode-extension-catppuccin-catppuccin-vsc-3.19.0`: 26 UI accent keys changed in each flavor, original syntax `tokenColors` unchanged, focus colors Latte `#7287fd` / Mocha `#b4befe`. Both palette variants passed the cached Niri 26.04 and Fuzzel 1.14.1 parsers. See `evidence/prior-theme-checks/` and the architecture guide.

## Remaining local checks and limits

| Item | Status |
|---|---|
| Complete Home Manager/NixOS system closure | **Not built here.** The reported editor collision is reproduced and fixed in the actual paired environment; Zen/ABDM/tools build separately. Perform the full local build before activation. |
| Desktop windows and live appearance | **Not visually tested.** Headless browser startup is not a graphical theme check. |
| ABDM extension connection | **Installed manifest check passes.** Actual native-host ping and browser extension discovery/permissions remain local. |
| Current compatibility of every AMO add-on | The prior bulk external identifier lookup was rejected by automatic approval review for disclosing installed-addon metadata. No new bulk lookup was attempted. Inspect local `about:addons` / `about:policies`. |
| Real Firefox profile migration | **Not performed.** Only synthetic fixtures were used; the local command retains its closed-browser and backup safeguards. |
| Intel renderer and NVIDIA release with Zen open | **Not physically tested.** Same worker/driver/Intel wrapper identity is verified, but inspect browser/device ownership locally. |
| Gaming/Looking Glass/reinitialization | **Your update reaches this stage; completion is not assumed.** Complete any outstanding baseline checks before Zen, then verify the new deployment locally. No physical test was performed by the agent. |
| Login, reboot, suspend/resume | No physical cycle here; state/schedule recovery is exercised in the unchanged controller fixtures. |
| RFP/Dark Reader/website behavior | Privacy hardening remains; Resist Fingerprinting may mask a site's preferred color scheme. No protection was disabled for appearance. |

## Exact local evaluation and build commands

After applying the patch, keep new files visible to Nix by using `path:` until you have reviewed and staged them yourself. Do not run an unrestricted `nix flake update` for this change.

```bash
cd /etc/nixos
git status --short
~/Downloads/unified-catppuccin-zen-v2/validate-local.sh /etc/nixos
```

The script evaluates all eight outputs and their specialisations, then runs the focused Python regression suites. It does not build, activate, migrate profiles or reboot. Build the output appropriate to the current machine:

```bash
# Dell Precision 7560
sudo nixos-rebuild build --flake path:/etc/nixos#precision

# VivoBook (run on that machine)
sudo nixos-rebuild build --flake path:/etc/nixos#nixos

# MSI (run on that machine)
sudo nixos-rebuild build --flake path:/etc/nixos#msi-laptop

# ASUS FA608UP (run on that machine)
sudo nixos-rebuild build --flake path:/etc/nixos#asus-fa608up
```

Use `#precision` for the supplied daily worker desktop. `#precision-base` is the deliberately retained native-renderer recovery output; the three legacy explicit worker/driver-trial outputs remain available unchanged. Do not select an old trial output to install the theme. After a successful build, replace `build` with `switch` when you choose to activate. No command in the installer activates automatically.

The original Windows tests can be run on a normal local Linux session:

```bash
cd /etc/nixos
python3 -B -m unittest discover -s modules/precision-windows/tests -p 'test_*.py'
```

## Theme and desktop session checks

Run these as the desktop user after activation, inside the graphical session. Save your work and start a fresh Niri login session once before Gaming validation: the existing guard pins `NIRI_CONFIG` to the generated immutable configuration, whose path changes with the new bindings. The compositor is intentionally not restarted automatically. Subsequent theme changes require no new session:

```bash
systemctl --user status unified-theme.service --no-pager
switch-theme status
switch-theme light
gsettings get org.gnome.desktop.interface color-scheme
gdbus call --session --dest org.freedesktop.portal.Desktop \
  --object-path /org/freedesktop/portal/desktop \
  --method org.freedesktop.portal.Settings.Read \
  org.freedesktop.appearance color-scheme
switch-theme dark
gsettings get org.gnome.desktop.interface color-scheme
switch-theme status
journalctl --user -u unified-theme.service -b --no-pager
```

Expected GSettings values are `prefer-light` and `prefer-dark`. The portal appearance value is normally `2` for light and `1` for dark; a nested variant in `gdbus` output is normal. If portal output does not follow GSettings, inspect the existing portal backend/session services before judging individual applications. No global `GTK_THEME` override is required.

Keep an existing terminal, Code, Codium, a GTK application, a Libadwaita application (including Overskride), a Qt application, and both browsers open. Switch both ways, confirm all windows remain open and inspect the application matrix in `THEME-ARCHITECTURE.md`. Some apps require selecting their own **System** appearance once; others only reload safely on their own next launch. The controller never kills them to produce a cosmetic result.

Check the following details explicitly:

1. In Niri: focus ring, Waybar, Fuzzel, notifications and OSD change while geometry, shortcuts and GPU/outputs includes remain functional. Run `niri validate` in the active session if desired.
2. In GNOME: Shell and panels change without replacing the native layout. Existing extensions still work. GNOME Settings uses the supported native appearance path.
3. Trigger `Super+Shift+T` twice. A manual mode persists through `systemctl --user restart unified-theme.service` and expires at the next 07:00/20:00 boundary. `switch-theme reset` immediately returns to the schedule. Resume after a boundary and allow about fifteen seconds for reconciliation.
4. Existing Starship shells show the next-prompt palette without changing symbols/layout. For shells still using the old path, `~/.config/starship.toml` points to the active generated file. New Bash sessions also refresh FZF/Bat/completion colors from the shared state.
5. Existing Kitty/Ghostty windows may need their normal config reload once after initial deployment. Subsequent supported appearance transitions use native theme mechanisms.
6. Code and Codium use automatic color-scheme detection, Latte/Mocha color themes and Lavender UI accents. Existing extensions/profiles/settings remain present; semantic syntax/diff colors are not replaced by a single accent.
7. Quit Obsidian normally before its one-time setup. If activation deferred while it was open, follow the Obsidian section in the architecture guide. Confirm existing vault content and later appearance customization survive another rebuild.
8. Lock the session using your existing action and verify the correct current palette, then unlock normally. An already active lock screen is not restarted when the theme changes; the wrapper has an immutable fallback if runtime state is missing.

## Zen, migration and native integration

Before first ordinary use, follow `BROWSER-MIGRATION.md`. Quit both browsers normally, run the read-only plan, then explicitly apply it as the desktop user. Never use sudo for profile migration.

```bash
firefox-to-zen --list
firefox-to-zen
firefox-to-zen --apply
xdg-settings get default-web-browser
xdg-mime query default x-scheme-handler/http
xdg-mime query default x-scheme-handler/https
xdg-mime query default text/html
zen-check-native-messaging
zen-check-native-messaging --ping
zen-beta
```

The four desktop queries should return `zen-beta.desktop`. The static native-host check validates the installed manifest, its exact allowed add-on ID and executable path. `--ping` sends the documented framed native-message ping and may launch AB Download Manager, but requests no download. Then check the extension's connection UI and a small download of your own choosing; a direct host ping alone cannot prove browser discovery.

In Zen, inspect `about:policies`, `about:addons`, and `about:support`. Confirm the native Wayland window protocol, required extensions, no Privacy Badger/doqment, functioning native messaging, the normal top address bar, floating hover sidebar, rectangular webpage content, three initial workspaces and their separate containers. Test Glance with Alt+click and normal navigation without Alt. Retain ordinary multiple-tab/quit warnings.

After supported Tabliss/Dark Reader imports, preserve any newer live exceptions and verify their actual behavior on your usual sites. Firefox should remain independently launchable with Privacy Badger/doqment retained. Sign into Sync normally; read the sync matrix before assuming complete sessions or all container settings synchronize.

Rename a workspace, add one harmless test bookmark, change an ordinary mutable preference, restart Zen and later rebuild. Those changes should survive. When testing restore, use saved/test work: verify independent windows, tabs, container assignments and workspaces. Migrated Firefox profiles intentionally disable Zen's same-machine Window Sync to preserve separate window arrangements; device Sync is a separate feature.

```bash
zen-review-old-tabs
systemctl --user status zen-inactive-tab-review.timer --no-pager
```

The timer is a private daily **review**, not an automatic closer. Open the reported HTML file locally. History/bookmarks/session files remain untouched. Memory-pressure unloading is native Gecko behavior with a 30-minute minimum inactive age, not a periodic discard timer; inspect `about:unloads` if the selected browser exposes it.

## Precision 7560: local GPU checks

Keep the existing output/driver/session variant. Start each browser normally through its installed launcher, then inspect `about:support`: window protocol should be Wayland, and the active renderer/driver should correspond to Intel when the platform supports it. Native Wayland alone does not prove Intel rendering.

Useful read-only diagnostics while both browsers are open:

```bash
pgrep -af 'zen|firefox'
niri msg windows
ls -l /dev/dri/by-path
precision-windows status
journalctl --user -u precision-windows -b --no-pager
```

To list processes actually holding NVIDIA/DRM nodes without guessing wildcard paths:

```bash
python3 - <<'PY'
import glob, shutil, subprocess
nodes = sorted(set(glob.glob('/dev/nvidia*') + glob.glob('/dev/dri/card*') + glob.glob('/dev/dri/renderD*')))
if not shutil.which('fuser'):
    raise SystemExit('Install/use your existing psmisc fuser before this ownership check.')
if nodes:
    subprocess.run(['sudo', 'fuser', '-v', *nodes], check=False)
PY
```

Correlate held nodes with the PCI symlinks and browser PIDs. Treat a browser NVIDIA handle as a remaining blocker to investigate; do not infer GPU release merely from `nvidia-smi` output. The maintainable launch configuration reuses `precisionIntelOnly`, sets the existing Intel DRM path and `LIBVA_DRIVER_NAME=iHD`, and does not globally disable acceleration.

Only after the read-only checks, follow your existing `WINDOWS-GUIDE.md` and `docs/niri/` qualification procedure for Windows Light/Gaming. `precision-windows qualify-niri` is an existing active qualification command and can affect compositor/GPU state; it is not part of the read-only checks above. Existing Gaming safety gates remain in force. The download preserves the supplied enabled Gaming settings and guards. Your update reaches the Gaming, Looking Glass, release and reinitialization stage. Complete it on the third-archive baseline if it is still outstanding, and verify the newly adopted session after deploying Zen. No physical success with Zen running is claimed here.

## Interpretation

A passing derivation evaluation establishes that the pinned options and module combinations compose. A passing parser establishes that generated configuration is accepted by that parser. Headless fixtures establish only the behaviors they exercise. The remaining visual, profile-data, native-extension and hardware checks require the target desktop. Unsupported interfaces and deliberate safe fallbacks are listed separately in the application matrix and migration guide.

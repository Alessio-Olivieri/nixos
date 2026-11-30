# Theme architecture and application verification

## Ownership and integration

- Common HM import: `home/modules/unified-theme.nix` exposes `config.unified-theme.package` and defaults enabled.
- The existing executable remains `switch-theme`; source remains `modules/niri-replacements/theme.py`, packaging remains `theme.nix`. The old optional `gnome-theme-switcher.nix` becomes a compatibility import only.
- Commands: `light`, `dark`, `toggle` set a manual appearance until the next 07:00/20:00 boundary. `auto` reconciles and respects a current override. `reset` cancels the override. `watch` handles login/schedule/external GSettings changes/resume; `init` prepares generated files without requiring D-Bus; `status` prints current mode, flavor, override expiry, preserved custom files and failed adapters.
- Authoritative palette: `home/modules/unified-theme/palettes.nix`, exactly 26 colors each, Latte/Mocha and Lavender. It is converted to JSON and rendered by `generate.py` in a Nix derivation, with no new upstream fetches.
- Authoritative appearance state: `$XDG_STATE_HOME/unified-theme/state.json`; `$XDG_STATE_HOME/unified-theme/mode` is its prompt-facing projection. Settings and mode writes are atomic. A file lock serializes manual commands, service and activation.
- Hooks: executable `~/.config/unified-theme/hooks.d/*`, arguments `[mode]`, env `UNIFIED_THEME_PALETTE` selects immutable palette JSON and `UNIFIED_THEME_STATE_DIR` points at runtime state. The GNOME/Niri modules own their appearance-only hooks.
- Activation entry is `home.activation.unifiedTheme`, after `linkGeneration`. Core user service `unified-theme.service` is tied to `graphical-session.target`. A 15-second interval reconciles schedule and catches resume; wall-clock jumps trigger adapters. This is not a claim of exactly millisecond-timed transitions.

## Preservation and supported adapters

- GTK3/GTK4 settings: changes only the appearance keys; preserves fonts, unrelated keys and comments. Global user CSS is never overwritten unless it exactly matches a known legacy generated theme import/full theme. Known overrides are backed up and retired to an empty comment-only file so they no longer override Libadwaita layout styling. Custom CSS is retained and reported.
- Current packaged `catppuccin-gtk` 1.0.3 physically inspected in cached build output: gtk-3.0, gtk-4.0, gnome-shell present; no gtk-2.0 directory. GTK2 therefore receives a generated native rc color style using GTK2's own color slots, without an obsolete engine dependency; existing rc fonts/preferences stay. GTK1 is unsupported and no dependency is installed.
- Libadwaita: supported explicit system `prefer-light`/`prefer-dark` and nearest GNOME `purple` accent, not exact Catppuccin CSS. No global GTK_THEME environment override. No app is killed to simulate live switching.
- Qt5/Qt6: Home Manager's inspected `qt.platformTheme.name="qtct"` installs both compatible plugins. Runtime preserves fonts/dialog settings while updating Fusion, palette path and icon theme. Two complete 22-role QPalette variants are generated; Qt5 consumes its supported roles. Widgets that honor the plugin can reload its configuration. Applications with independent QtQuick/custom rendering may ignore it. Actual graphical behavior must be checked locally.
- Kitty: replaces the existing auto-theme files with generated Latte/Mocha/Lavender including all 16 ANSI colors, selection/cursor/tab/focus colors. Baseline already has auto files. Native portal scheme notifications drive changes. After this initial deployment, if a running Kitty cached the prior themes, reload its configuration once using its normal shortcut; do not close terminal sessions.
- Ghostty: installs generated named light/dark themes and updates only the `theme` setting in its config. Once the config has been adopted (existing windows may need the normal explicit config reload once), native system scheme changes switch live.
- Starship: existing layout/modules/symbols preserved exactly; only palette section replaced. Both mode files are pre-generated. Runtime updates `unified-theme/starship.toml` atomically; old `~/.config/starship.toml` remains an out-of-store symlink to it so *existing shells* with the old STARSHIP_CONFIG pick up the palette at their next prompt. New shells additionally have a prompt hook, with exit-status preservation and duplicate-hook protection.
- Bash completions retain semantic ANSI colors. FZF and Bat are installed (explicitly requested); FZF colors/BAT_THEME update at the next prompt/new invocation. Bat XML syntax styles preserve semantic distinction. Existing FZF or Bat views do not get restarted.
- Zellij retains the full existing settings/layout/keys and selects one `unified-catppuccin` theme. The runtime updates the named theme file in the watched theme directory. Uses legacy palette syntax supported by pinned Zellij 0.44.3, rather than copying current 0.46-only auto-theme preferences. No session is killed/detached.
- Tmux changes only status, pane, message and selection colors. Existing `.tmux.conf` gets one include; all original keys/status strings remain. It safely sources only colors into an already running server. Custom config symlinks are preserved and reported, but an already-running server still receives colors.
- Btop gets generated light/dark colors and only its `color_theme` key changes. No restart/signal is sent. A running view may require its own theme reload/reopen; new views receive current mode.
- Yazi module exists but is not imported/enabled in baseline; Neovim and other terminal editors are not installed/configured in active home. Do not claim they were live-tested or silently add large applications.
- VS Code and VSCodium now use separate actual `programs.vscode`/`programs.vscodium` modules, preserving the existing Codium extension list and editable shared settings path. Both retain the complete prior managed development extension list and have Catppuccin color+icon extensions; the old `package=vscodium` setup wrote into Code's extension directory, so retaining that list in both avoids deleting Code's prior managed extensions. Dark/Light prefs are Mocha/Latte and `window.autoDetectColorScheme=true`. Workbench accent is patched at extension derivation build time from the shared palette, because asking the extension to regenerate theme files in the immutable Nix store is unreliable. Only a whitelist of UI accent `colors` entries matching the upstream accent changes; syntax token colors and semantic ANSI/debug/diff colors stay unchanged. Icon theme is Catppuccin Mocha; flavor-specific automatic icon switching is not implemented. Existing manually installed extensions/profiles are preserved (mutable extension dirs).
- No browser or GPU/EGL/VFIO logic is modified by the theme component.

## Theme verification and V2 validation

The theme generation and parser checks below were performed for the first release on 29 November; their implementation files are unchanged in V2. The regression suites and all-host evaluation were rerun for V2 on 30 November. V2 adds the actual editor-package collision test described below.

1. 12 tests in `modules/niri-replacements/tests/test_theme.py`: all passed. Covers known CSS backup/retirement, custom CSS and symlink preservation, unrelated INI keys/comments, repeated same-mode idempotence, duplicate setting handling, symlinked parent refusal, 07:00/20:00 boundary behavior, manual override survival across init/watch, explicit reset, and catch-up after missed transitions.
2. Imported all owned Nix modules with actual Nix 2.31.2, forcing syntax parse: passed.
3. Evaluated central palettes with Nix and executed `generate.py`: succeeded. The actual Nix asset derivation subsequently built successfully at `/nix/store/c55hh07mbxfxivbvan7dy29dbzk27fgf-unified-catppuccin-assets`.
4. Both generated modes: TOML parses, XML plist parses, Kitty has exactly 16 ANSI entries, each Qt scheme has exactly 22 roles: passed.
5. Parsed original and both generated Starship TOML with palette tables removed: all remaining data exactly equal (layout, symbols and modules): passed.
6. Ran isolated full runtime adapters in temporary home with subprocesses mocked, light/dark/light/dark: state and Qt paths changed, custom Qt fonts survived, existing Tmux mouse option survived, Tmux include stayed single, existing GTK2 font survived and managed include block stayed single: passed.
7. Accent adapter isolated fixture passed. The actual customized VS Code extension 3.19.0 subsequently built successfully at `/nix/store/kd4a5gfzdw2mfg8b8mgn4z1zrviw8whk-vscode-extension-catppuccin-catppuccin-vsc-3.19.0`. Comparison against the original VSIX confirmed 26 UI accent keys changed in each of Latte and Mocha, all `tokenColors` stayed identical, and focus colors are `#7287fd` / `#b4befe`. Evidence: `vscode-actual-build.json` in the packaged validation evidence.
8. Generated shell files `bash -n`: passed.
9. Full NixOS toplevel evaluation passed for all eight flake outputs (the four hosts, `precision-base`, and three retained Precision variants) and their three applicable specialisations, in the historical V2 configuration, before the Firefox-only follow-up. This is evaluation, not a complete system closure build. Evidence: `all-hosts-eval.json` in the packaged validation evidence.
10. Both generated light and dark Niri configurations passed the actual Niri 26.04 parser; both Fuzzel variants passed the actual Fuzzel 1.14.1 parser. Evidence: `desktop-parse-summary.json` and its four parser logs in the packaged validation evidence.

### V2 editor package coexistence

The first release exposed Code and Codium with equal profile-link priority, so Home Manager's `buildEnv` stopped on overlapping `lib/vscode` files. V2 gives only `programs.vscodium.package` `lib.lowPrio`, preserving ordinary collision checks for everything else. This changes package priority metadata, not either editor's derivation output or private files. Both commands and each editor's distinct desktop/URL-handler entries remain present.

The actual pinned two-editor `buildEnv` was built with `ignoreCollisions = false`: it passes. A negative control using the same packages at equal priority reproduces the collision. Both generated profile commands also execute `--version` successfully. Inspection of the actual wrapper scripts confirms each hardcodes its own store `VSCODE_PATH` and launches its own runtime/CLI. Codium does not read Code's locale files through the merged profile. Both managed extension sets, mutable extension directories and shared settings source remain unchanged. Evidence is in `evidence/VSCODE-COLLISION-FIX.md` and the matching JSON/logs.

No actual GNOME/Niri/GTK/Qt/Kitty/Ghostty/editor windows were opened. Full host and Home Manager evaluation/build results are recorded in VALIDATION.md. Physical login/reboot/suspend and hardware are untested.

## Primary upstream evidence inspected

- Official palettes (all values): https://catppuccin.com/palette/?flavor=latte.
- Kitty automatic scheme files and live native OS tracking: https://sw.kovidgoyal.net/kitty/kittens/themes/.
- Ghostty separate light/dark syntax and automatic system following: https://ghostty.org/docs/features/theme.
- GTK platform setting transport via Wayland portal / XSettings and fallback INI: https://docs.gtk.org/gtk4/class.Settings.html.
- GTK_THEME is primarily debugging, not a reliable global theming architecture: https://docs.gtk.org/gtk4/running.html.
- GTK user CSS precedence: https://docs.gtk.org/gtk4/class.CssProvider.html and https://docs.gtk.org/gtk4/class.StyleContext.html.
- Qt6ct accepts `qt5ct` as the compatibility plugin name: https://github.com/trialuser02/qt6ct/blob/master/README. Qt5 plugin: https://github.com/desktop-app/qt5ct/blob/master/README.
- Official Catppuccin qt5ct/qt6ct integration and format: https://github.com/catppuccin/qt5ct. This implementation uses generated QPalette values instead of adding another fetch dependency.
- Zellij watched theme directory updates without session restart, current docs also distinguish new 0.46 auto mode (not used with 0.44): https://zellij.dev/documentation/themes.
- VS Code native color-scheme and preferred theme settings: https://code.visualstudio.com/docs/configure/themes and https://code.visualstudio.com/updates/v1_89. Documentation alone is not a local Linux test.
- Catppuccin VS Code accent configuration and Nix custom build support: https://github.com/catppuccin/vscode/blob/main/README.md.
- Catppuccin icons rewrite files on customization and may need a user reload: https://github.com/catppuccin/vscode-icons.
- Actual Home Manager qt, vscodium, vscode/mkVscodeModule and Starship option definitions were inspected in the cached dependency source used by parent validation.

## Targeted Overskride investigation

The actual cached package is Overskride 0.6.6 at `/nix/store/m5fswpc6kahxkz0fdy66j2ahh7kfjwpy-overskride-0.6.6` (mapped beneath `/workspace/scratch/dfe71fa7cee3/validation-runtime/nixroot`). Its installed `share/gsettings-schemas/overskride-0.6.6/glib-2.0/schemas/io.github.kaii_lb.Overskride.gschema.xml` defines eight keys: window width/height/maximized, current/original Bluetooth adapter name, transfer store folder, first auto-accept, and hide unknown devices. It defines no appearance, theme or color-scheme setting. There is consequently no supported per-app “system” key for this adapter to write. No speculative dconf key was added.

Read-only inspection of the packaged executable found no imported `adw_style_manager_*` functions, no `gtk-application-prefer-dark-theme`, `color-scheme`, `prefer-dark` or `force-dark` string. This is supporting evidence, not a claim of a complete source audit: the package's source output is absent from the cached store, and direct upstream source retrieval was unavailable. Its extracted GResource `gtk/style.css` only removes the operations-list background and supplies four semantic battery-level colors; it does not impose a whole-window dark palette.

The existing supported fix is the explicit desktop `prefer-light` / `prefer-dark` policy plus retirement of recognized previous global GTK4 CSS. An isolated mocked-command check verified both explicit values; XML inspection verified all eight keys. No application was installed, run, terminated, or reset. Live light/dark tracking in Overskride still depends on Libadwaita receiving the session appearance preference and must be checked on the target desktop; this investigation does not claim that the previous failure was reproduced or visually fixed. An unknown custom GTK4 stylesheet is deliberately retained and reported, so it can still influence an affected session.


## Desktop adapters and separation from GPU work

`home/modules/gnome-appearance.nix` generates two color-only GNOME Shell overlays using the existing User Themes extension. GNOME's own default stylesheet continues supplying layout and behavior. The overlay covers the panel, menus, notifications, quick settings and OSD colors without replacing PaperWM/Just Perfection geometry. The obsolete Night Theme Switcher appearance schedule is removed; GNOME's separate Night Light color-temperature schedule is retained.

`modules/precision-niri/theme.nix` registers an appearance hook. Its generated KDL only changes focus-ring color/width. It never edits `windows-gpu.kdl`, the renderer device, output definitions or local overrides. The optional KDL include and Waybar CSS are watched for changes. Mako reloads through its supported command, including retries after transient failure. Fuzzel reads its current configuration on the next invocation. Existing wallpaper selection is retained.

The screen locker is independent of appearance failures. Its launcher reads only the current mode and selects a known immutable light or dark Swaylock configuration; corrupt/missing mode data falls back to dark. It does not call the full theme controller as a precondition and never restarts an already active lock screen.

## Application verification matrix

“Generated/static” means configuration generation, schema/source inspection, parser checks or fixture tests. It never means that a visible window was tested. Exact observations are in VALIDATION.md.

| Application | Light theme | Dark theme | System theme integration | Live switching | Tested | Limitations |
|---|---|---|---|---|---|---|
| Niri focus ring | Latte/Lavender | Mocha/Lavender | Watched appearance-only KDL | Supported reload | Both generated modes parsed by Niri 26.04 | Physical session/GPU ownership untested |
| GNOME Shell panel/menus/OSD/notifications | Latte color overlay | Mocha color overlay | User Themes hook | Supported stylesheet reload | Generated/static, upstream API inspected | GDM is separate; extension-specific custom styling can override |
| Waybar and workspace indicators | Latte | Mocha | Watched generated CSS | Supported native CSS reload | Generated/static | Visual spacing retained, no live display test |
| Fuzzel/app/clipboard/QR menus | Latte | Mocha | Generated configuration | On each invocation | Both variants pass Fuzzel 1.14.1 parser | An already-open short-lived menu is not restarted |
| Mako notifications | Latte | Mocha | Shared hook + `makoctl reload` | Supported reload | Generated/static; retry fault simulation | Native D-Bus notification session untested |
| Swaylock | Latte | Mocha | Read current mode at lock start | Next lock only | Generated; immutable fallback reviewed | A running security-sensitive locker is never restarted |
| GDM login screen | Native supported appearance | Native supported appearance | System greeter defaults retained | No per-user mode injection | Configuration preserved | Exact Catppuccin/time synchronization not implemented; no unsupported greeter patch |
| Wallpaper / Variety | Existing wallpapers | Existing wallpapers | Existing behavior retained | Existing wallpaper application | File preservation verified | No new wallpaper schedule competes with appearance |
| GTK3 applications | Catppuccin Latte | Catppuccin Mocha | GTK settings + portal/GSettings | Toolkit-supported changes | Generated/static | Per-app forced themes/custom CSS can override |
| Plain GTK4 applications | Installed Latte where respected | Installed Mocha where respected | GTK theme and explicit appearance | Toolkit-dependent | Generated/static | Distinct from Libadwaita; no global full-theme CSS injection |
| Libadwaita: Nautilus, Calculator, Mission Center and GNOME utilities | Native light, nearest supported accent | Native dark, nearest supported accent | Explicit prefer-light/prefer-dark | Native when app follows system | Toolkit/source inspection | Exact Catppuccin skin unsupported by this safe integration |
| Overskride Bluetooth | Native light | Native dark | Libadwaita/system appearance | Requires local acceptance check | Actual 0.6.6 schema and bundled CSS inspected | No app appearance key exists; custom retained GTK CSS may still interfere |
| GTK2 | Generated Latte rc colors | Generated Mocha rc colors | Managed rc include | App-dependent; often reopen | Generated/static, preservation tests | No GTK2 assets in pinned Catppuccin package; palette adaptation only |
| GTK1 | Unsupported | Unsupported | None | Unsupported | No dependency added | No obsolete toolkit installed merely for coverage |
| Qt5/Qt6 standard widgets | Generated Latte QPalette | Generated Mocha QPalette | `qtct` platform plugin + Fusion | Plugin/application-dependent | Options and palette formats checked | QtQuick/custom widgets may ignore it |
| KDE Connect / KDE utilities | Latte widget palette | Mocha widget palette | Qt adapter | App-dependent | Configuration only | Tray/UI and QtQuick surfaces require local checks |
| Anki, LibreOffice Qt, XnViewMP, VLC and other Qt/embedded views | Toolkit palette where respected | Toolkit palette where respected | Qt adapter; own app settings retained | Partial/application-dependent | Configuration only | Documents, webviews and application-specific skins are not globally recolored |
| GTK file/network/archive/screenshot utilities, GIMP/wxGTK apps | Toolkit light palette | Toolkit dark palette | Native toolkit path | Toolkit/app-dependent | Configuration only | Canvas, image content and semantic status colors preserved |
| Kitty | Generated Latte/Lavender | Generated Mocha/Lavender | Native automatic theme files | Supported after initial config adoption | Palette/ANSI generation checked | Initial running windows may need normal config reload once |
| Ghostty | Generated Latte/Lavender | Generated Mocha/Lavender | Native light/dark theme pair | Supported after initial config adoption | Syntax/generation/source checked | Initial running windows may need normal config reload once |
| Starship | Latte palette | Mocha palette | Atomic current config + next prompt hook | Next prompt, including old config alias | Original layout/modules/symbols equality checked | No prompt structure changes |
| Bash completion / FZF / Bat | Semantic Latte colors | Semantic Mocha colors | Prompt/new invocation | New prompt/view | Shell/TOML/XML generation checked | Existing pagers/fuzzy-search views are not restarted |
| Bash command-line syntax highlighting | Not configured | Not configured | No separate highlighter in active baseline | Not implemented | Active Bash configuration inspected | Completion, FZF and Bat styling is separate; no new command-line editing/highlighter plugin added |
| Zellij | Generated Latte | Generated Mocha | Watched named theme | Supported theme reload | Generated against pinned 0.44 schema | Terminal session not restarted; actual redraw untested |
| Tmux | Generated Latte colors | Generated Mocha colors | Config include + source colors into server | Supported | Preservation/isolated runtime checked | Existing custom config symlinks retained and reported |
| Btop / terminal monitoring utilities | Generated Btop/terminal colors | Generated Btop/terminal colors | Current palette/ANSI | Btop may need its own reload | Generated/static | No forced restart of a running monitor |
| VS Code | Catppuccin Latte/Lavender | Catppuccin Mocha/Lavender | OS auto detection + preferred themes | Native theme switch | Actual customized 3.19.0 extension built; 26 UI accents per flavor; syntax tokens unchanged | Nondefault editor profiles can override settings; visible switching untested |
| VSCodium | Catppuccin Latte/Lavender | Catppuccin Mocha/Lavender | Same authority, separate HM module | Native theme switch | Same actual extension build and palette comparison as VS Code | Original development extensions retained in both products; visible switching untested |
| Editor file icons | Catppuccin Mocha icons | Catppuccin Mocha icons | Installed icon theme | Static icon flavor | Configuration only | Automatic Latte/Mocha icon-flavor switching is not implemented |
| Obsidian | Catppuccin Latte/Lavender | Catppuccin Mocha/Lavender | Native system theme + dual snippet | Native after initial adoption | 3 preservation/deferral fixtures | Setup waits for normal app exit; per-vault later choices stay mutable |
| Firefox | Latte/Lavender chrome/internal pages | Mocha/Lavender chrome/internal pages | Same palette and system mode | Supported source mechanism | Module evaluation | Existing profile data/extensions remain; graphical behavior untested |
| Browser PDF viewer / developer tools | System light + scoped variables | System dark + scoped variables | Native auto plus scoped internal CSS | Component-dependent | Configuration/source inspection | Document content is not recolored; exact component appearance needs local check |
| Tabliss | Supplied export | Supplied export | Existing widget/background choices restored through Import | No general external palette API used | Export bytes preserved | No claim of full live Catppuccin conversion of every widget |
| Dark Reader / websites | Native website daytime styles | Mocha where extension applies | System OnOff automation + native-dark detection | After supported settings import | Export/config inspected | Existing RFP can mask system preference; some websites have own theme choices |
| Chromium | Native/app-selected system UI | Native/app-selected system UI | Existing Ozone/toolkit/portal environment | Browser-dependent | Package preserved | No external profile rewrite or forced Catppuccin extension |
| Discord, Slack, Zoom, LocalSend, Pear Desktop and other custom/Electron apps | System option where app offers it | System option where app offers it | OS preference available; own settings retained | Application-dependent | Inventory/configuration only | Select System inside apps where needed; exact palette injection unsupported |
| AB Download Manager / JDownloader / Cryptomator / Java UIs | App-supported light option | App-supported dark option | No verified common external palette API | Application-dependent | Integration/configuration inspected; Cryptomator's JavaFX package confirmed | Native messaging is addressed separately; no Java UI patch |
| Steam, Lutris, PrismLauncher, VM consoles and Looking Glass | Existing skin/toolkit where supported | Existing skin/toolkit where supported | Toolkit/terminal adapters only | Application-dependent | Preserved; GPU tests separate | Game/guest content and custom skins are not recolored |
| Flatpak applications | Portal light preference | Portal dark preference | Existing desktop portal | Toolkit/app-dependent | Host configuration preserved | Sandbox theme availability varies; no blanket filesystem permissions granted |
| XWayland applications | Toolkit/XSettings/terminal colors | Toolkit/XSettings/terminal colors | Existing desktop services + adapters | Application-dependent | Configuration only | Apps ignoring settings may need manual reload; no global environment force |
| Yazi, Neovim and other absent editors | Not enabled in active baseline | Not enabled in active baseline | No unsolicited installation | Not applicable | Repository inventory | Yazi module exists but is not imported; no active Neovim configuration found |

## Managed versus mutable

The immutable source contains palettes, generated adapters, package installations, Firefox extension/security policies. Runtime state selects a mode; it is not a second independent palette definition. The service writes only owned generated files or targeted application appearance keys and reports preserved custom files/failing adapters.

Firefox bookmarks, history, cookies, logins, sessions, containers and ordinary preferences remain profile data. Security, system-theme integration, close warnings and the original expand-on-hover sidebar are declaratively configured. Rebuilds do not migrate or replace browsing databases. An intentional user choice inside another application can still override its native system preference; applications without a supported external control are documented rather than patched blindly.

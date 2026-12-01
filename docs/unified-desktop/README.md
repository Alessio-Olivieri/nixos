# Unified Catppuccin desktop — Firefox only

Niri is now shared across all four daily hosts. See [the shared Niri guide](NIRI.md)
for ASUS rollout, host-specific settings, shortcuts and recovery.

The Firefox-only follow-up removes the extra browser, its package input, profile-provisioning and migration tools, tab-review timer and desktop integration. Firefox is again the default browser. Its original expand-on-hover sidebar, extensions, close warnings and existing userChrome rules are retained, together with the unified Latte/Mocha Lavender palette, Intel-only Precision launcher and native messaging registration.

The shared theme controller, terminal and application palettes, VS Code/VSCodium collision fix, MSI pinned hardware input and all eight host outputs remain. `precision` still uses the EGL worker by default; `precision-base` remains the explicit recovery desktop. Local layout/scroll/strut edits are not part of this follow-up.

## Build and activate

```sh
sudo nixos-rebuild build --flake path:/etc/nixos#precision
sudo nixos-rebuild switch --flake path:/etc/nixos#precision
```

Use the appropriate host output on other machines. Use `path:` while files are untracked. No unrestricted flake update is needed. Save work and start a fresh Niri login session before testing Windows Gaming, because the session guard checks the generated Niri configuration identity.

## Daily use

`Super+B` launches Firefox; `Super+Shift+T` toggles the unified theme. The existing 07:00/20:00 schedule and manual override remain. Optional Tabliss and Dark Reader imports are at `~/.config/unified-theme/browser-imports/`; existing extension databases are not overwritten.

Check `xdg-settings get default-web-browser`, `xdg-mime query default x-scheme-handler/https`, `switch-theme status`, Firefox `about:profiles` and `about:policies`. The browser default should be `firefox.desktop`. The current Firefox profile is not migrated or replaced; select your usual profile in `about:profiles` if necessary.

Old browser profile data and migration backups are intentionally left on disk. No cleanup of private profile files, historical system generations or the Nix store is performed. Mixed V2 validation records are historical; they are not a fresh system build or physical GPU test of this follow-up.

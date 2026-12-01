# Editing and validating this configuration

1. **Find the setting before reading whole files.** For example, from `/etc/nixos`
   run `git grep -n -F 'programs.vscode' -- home/` for the editor definition.
   Read the matching block; follow imports only as needed to confirm scope.
   Skip logs, backups and maintenance reports unless the task points there.
   Check `git status --short` before editing to preserve unrelated work.
2. **Edit the narrowest owner.** Put a change for one machine in its host
   module, not in shared system or Home Manager defaults. Don't copy disk IDs,
   GPU addresses, or boot settings between laptops. Edit the declarative source,
   not `result/`, a backup, or a generated file in a user's home directory.
3. **Keep inputs and secrets out of incidental changes.** Don't update
   `flake.lock` for an unrelated setting. Never put passwords or tokens in a Nix
   expression: its contents can end up in the readable Nix store. When adding
   an imported module, make sure Git knows about that specific file; Git-backed
   flakes omit untracked files. Don't stage unrelated work.
4. **Validate without activating.** Run the smallest check that covers the
   edit. For shared changes, include each affected target. Documentation-only
   edits do not require a system build.

From `/etc/nixos`, these examples show three distinct checks:

```sh
# Evaluate the Precision system definition without building or activating it.
nix eval --raw .#nixosConfigurations.precision.config.system.build.toplevel.drvPath

# Run the check for a Precision Windows change.
nix build --no-link .#checks.x86_64-linux.precision-windows-safety

# Build the complete TUF system without switching it or replacing result/.
nix build --no-link .#nixosConfigurations.asus-fa608up.config.system.build.toplevel
```

Replace the example host or check with the relevant output from `flake.nix`.
A successful build does not verify physical hardware behavior. Get explicit
approval before `nixos-rebuild test`, `switch`, or `boot`: these activate
changes now or select them for the next boot. Likewise, read maintenance
scripts before using them; some affect live sessions or guests.

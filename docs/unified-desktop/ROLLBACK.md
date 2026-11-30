# Rollback — Firefox-only follow-up

Source rollback and generation rollback are separate operations. Use the exact source rollback command printed by the follow-up installer, or reverse its Git patch only when `git apply --reverse --check` passes and later edits are preserved. The installer stores affected source files (including local edits to the removed browser module) in a private backup outside the repository. It does not back up or modify live browser profiles.

If activation fails and the immediately preceding generation is the desired one:

```sh
sudo nixos-rebuild switch --rollback
```

Rebuilding the checkout again uses its current source, not the source of the previous generation. Both the V2 and Firefox-only source configurations preserve worker-based `#precision`. `#precision-base` is a distinct recovery target, not a required part of this rollback.

Save work before changing Niri sessions. Follow the existing GPU qualification and restoration checks before Windows Gaming. No reboot, compositor restart, Nix garbage collection or browser-profile deletion is performed by the source installer.

Private migration backups and the previous browser profile remain available for recovery. Never copy passwords, cookie databases or session files over an open browser profile. No reverse migration into Firefox is performed.

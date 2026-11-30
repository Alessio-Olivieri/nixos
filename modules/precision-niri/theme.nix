{ config, lib, pkgs, ... }:
let
  files = import ./desktop/theme-files.nix { inherit pkgs; };
  manifest = pkgs.writeText "niri-appearance-files.json" (builtins.toJSON files);
  hook = pkgs.writeShellApplication {
    name = "unified-theme-niri";
    runtimeInputs = [ pkgs.python3 pkgs.systemd pkgs.mako ];
    text = ''
      exec ${pkgs.python3}/bin/python3 ${./desktop/theme.py} "$1" ${manifest}
    '';
  };
  locker = pkgs.writeShellScript "niri-unified-lock" ''
    # Appearance failures must never prevent a security-sensitive screen lock.
    lock_mode=dark
    mode_file=${lib.escapeShellArg "${config.xdg.stateHome}/unified-theme/mode"}
    if [ -r "$mode_file" ]; then IFS= read -r lock_mode < "$mode_file" || true; fi
    case "$lock_mode" in
      light) lock_config=${files.light."swaylock.conf"} ;;
      *) lock_config=${files.dark."swaylock.conf"} ;;
    esac
    exec ${pkgs.swaylock}/bin/swaylock --config "$lock_config" -f
  '';
in {
  xdg.configFile."unified-theme/hooks.d/20-niri" = {
    source = "${hook}/bin/unified-theme-niri";
    executable = true;
  };
  # Ensure generated files exist before the readers start concurrently at login.
  systemd.user.services.niri-trial-waybar.Service.ExecStartPre =
    "${config.unified-theme.package}/bin/switch-theme auto";
  systemd.user.services.niri-trial-notifications.Service.ExecStartPre =
    "${config.unified-theme.package}/bin/switch-theme auto";
  systemd.user.services.niri-trial-lock.Service.ExecStart = lib.mkForce "${locker}";
}

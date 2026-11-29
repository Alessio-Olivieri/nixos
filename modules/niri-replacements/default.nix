{ config, lib, pkgs, ... }:
let
  cfg = config.niri-replacements;
in
{
  options.niri-replacements = {
    enable = lib.mkEnableOption "GNOME-independent Niri replacement services";
  };

  config = lib.mkIf cfg.enable {
    # KDE Connect and GSConnect use the same protocol range. Opening the range
    # here is additive to the existing firewall; it does not replace GSConnect.
    networking.firewall.allowedTCPPortRanges = [ { from = 1714; to = 1764; } ];
    networking.firewall.allowedUDPPortRanges = [ { from = 1714; to = 1764; } ];

    # The pinned 3.1.0 package installs 70-headsets.rules before 73-seat-late.rules.
    # Exact supported VID/PID pairs receive uaccess for the active local session;
    # the rules contain no global MODE/chmod permission.
    services.udev.packages = [ pkgs.headsetcontrol ];

    assertions = [
      {
        assertion = config.programs.niri.enable;
        message = "niri-replacements requires the repository's Niri session module.";
      }
      {
        assertion = config.hardware.bluetooth.enable;
        message = "niri-replacements requires the inherited BlueZ service; it does not own Bluetooth policy.";
      }
      {
        assertion = config.services.displayManager.gdm.enable
          && config.services.desktopManager.gnome.enable;
        message = "niri-replacements is additive: keep GDM and GNOME enabled as the fallback session.";
      }
    ];

    system.build.niriReplacementsSystemCheck = pkgs.writeText "niri-replacements-system-check-ok" ''
      GNOME fallback, BlueZ, Niri and KDE Connect firewall ranges evaluated.
    '';
  };
}

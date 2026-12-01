# Precision adapter for the shared desktop. The EGL worker, Windows controller,
# Intel renderer, face broker and monitor policy remain owned by this host.
{ config, lib, pkgs, ... }:
let
  home = config.home-manager.users.lexyo;
  gamingLauncher = lib.findFirst
    (package: (package.name or "") == "windows-gaming.desktop")
    (throw "The Precision Windows Gaming launcher is missing")
    home.home.packages;
  gamingLauncherCheck = gamingLauncher.overrideAttrs (old: {
    text = builtins.unsafeDiscardStringContext old.text;
  });
  configCheck = pkgs.runCommand "precision-niri-config-check" { } ''
    test -f ${config.system.build.unifiedNiriCheck}
    test -f ${gamingLauncherCheck}/share/applications/windows-gaming.desktop
    touch "$out"
  '';
in {
  imports = [ ../desktop/niri ];
  desktop.niri = {
    enable = true;
    customConfigDirectory = ./desktop;
    hostConfig = ./desktop/config.kdl;
    integratedGpuName = "Intel";
    extraBindings = ''
      F9 hotkey-overlay-title="Cycle Precision power profile" { spawn "precision-profile-next"; }
    '';
    powerProfileCommand = [ "precision-profile-next" ];
    powerProfileLabel = "Precision power profile";
    settingsActions."Windows Light" = [ "precision-windows" "light" ];
    windowsGpuInclude = true;
  };
  services.logind.settings.Login.HandlePowerKey = "hibernate";
  home-manager.users.lexyo = {
    niri-replacements.charging.backend = "dell";
    # Keep Gaming GNOME-only until the existing explicit Niri qualification.
    xdg.desktopEntries.windows-gaming.settings =
      lib.optionalAttrs (!config.services.precision-windows.niriGamingEnabled) {
        OnlyShowIn = "GNOME;";
      };
  };
  system.build = {
    # The privileged handoff guard still pins this exact generated config.
    precisionNiriConfig = config.system.build.unifiedNiriConfig;
    precisionNiriCheck = configCheck;
    niriTrialConfigCheck = configCheck;
  };
  system.extraDependencies = [ configCheck ];
  assertions = [
    {
      assertion = config.networking.hostName == "precision7560";
      message = "The Precision Niri adapter belongs only to the Precision 7560.";
    }
    {
      assertion = config.services.precision-windows.useHostCompositorBaseline;
      message = "Keep the Precision's repaired Mutter baseline with the shared Niri desktop.";
    }
  ];
}

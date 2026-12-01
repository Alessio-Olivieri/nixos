# Evaluate real host wiring before running the actual generated KDL/theme check.
{ configuration, pkgs, lib }:
let
  c = configuration.config;
  cfg = c.desktop.niri;
  home = c.home-manager.users.${cfg.user};
  text = home.xdg.configFile."niri-trial/config.kdl".text;
  services = home.systemd.user.services;
  precision = c.networking.hostName == "precision7560";
  asus = c.networking.hostName == "asus-fa608up";
  scoped = [
    "niri-trial-waybar" "niri-trial-notifications" "niri-trial-wallpaper"
    "niri-trial-idle" "niri-trial-polkit" "niri-trial-network"
    "niri-trial-lock" "niri-replacements-clipboard"
    "niri-replacements-kdeconnect-daemon" "niri-replacements-night-light"
  ];
in
assert cfg.enable && c.programs.niri.enable;
assert c.services.displayManager.gdm.enable && c.services.desktopManager.gnome.enable;
assert !c.systemd.user.services.niri.restartIfChanged;
assert !c.systemd.user.services.niri.enableDefaultPath;
assert home.unified-theme.enable && home.gnome-manager.enable;
assert !c.security.pam.services.swaylock.allowNullPassword;
assert lib.all (name: services.${name}.Unit.BindsTo == [ "niri.service" ]
  && services.${name}.Unit.PartOf == [ "niri.service" ]) scoped;
assert lib.hasInfix ("layout " + builtins.toJSON c.services.xserver.xkb.layout) text;
assert lib.hasInfix "@DESKTOP_HELPER@" text == false;
assert lib.hasInfix "@HOST_CONFIG@" text == false;
assert cfg.windowsGpuInclude == precision;
assert lib.hasInfix "windows-gpu.kdl" text == precision;
assert !precision -> !(c.system.build ? precisionNiriConfig);
assert !precision -> home.niri-replacements.charging.backend != "dell";
assert precision -> home.niri-replacements.charging.backend == "dell";
assert precision -> lib.hasInfix "pci-0000:00:02.0-render" text;
assert precision -> lib.hasInfix "1920x1080@74.973" text;
assert asus -> c.services.xserver.xkb.layout == "it";
assert asus -> cfg.integratedGpuName == "AMD";
assert asus -> lib.hasInfix ("pci-" + c.hardware.asus-fa608up.amdPciAddress + "-render") text;
assert asus -> !(lib.hasInfix "pci-0000:00:02.0-render" text);
assert asus -> !(lib.hasInfix "LG Electronics" text);
assert asus -> lib.hasInfix "XF86Launch3" text && lib.hasInfix "XF86Launch4" text;
assert asus -> c.services.asusd.enable && !c.services.power-profiles-daemon.enable;
assert asus -> home.niri-replacements.charging.backend == "command";
assert asus -> home.niri-replacements.charging.command == [ "rog-open" ];
assert asus -> !(c.systemd.sockets ? precision-niri-face);
assert asus -> !c.security.pam.services.swaylock.howdy.enable;
c.system.build.unifiedNiriCheck

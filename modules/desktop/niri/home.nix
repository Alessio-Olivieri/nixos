# Shared desktop integration. GNOME settings, MIME associations and
# autostarts remain owned by the existing Home Manager configuration; desktop
# daemons start only in Niri. Keep the established niri-trial runtime namespace.
{ config, lib, pkgs, osConfig, ... }:
let
  cfg = osConfig.desktop.niri;
  hasProfileControl = cfg.powerProfileCommand != [ ];
  desktopSettings = pkgs.writeText "niri-desktop-settings.json" (builtins.toJSON {
    inherit (cfg) integratedGpuName powerProfileCommand powerProfileLabel settingsActions;
    chargingEnabled = config.niri-replacements.charging.backend != "none";
  });
  niri = osConfig.programs.niri.package;
  xkb = osConfig.services.xserver.xkb;
  hasGpuCollector = osConfig.services.gpu-indicator.enable or false;
  wallpaper = ./desktop/wallpaper.png;
  # Copy the source directory as one store tree so reviewed relative includes
  # in local.kdl/outputs.kdl can refer to additional repository-owned files.
  desktopSources = cfg.customConfigDirectory;
  desktop = pkgs.writeShellApplication {
    name = "niri-trial-desktop";
    runtimeInputs = with pkgs; [
      python3 systemd coreutils libnotify fuzzel brightnessctl
      networkmanagerapplet pavucontrol wdisplays
      mission-center
    ] ++ [ niri config.niri-replacements.package ];
    text = ''
      export NIRI_DESKTOP_SETTINGS=${lib.escapeShellArg (toString desktopSettings)}
      exec ${pkgs.python3}/bin/python3 ${./desktop/desktop.py} "$@"
    '';
  };
  helper = "${desktop}/bin/niri-trial-desktop";
  privateConfig = name: if lib.elem name [ "waybar.css" "fuzzel.ini" "mako.conf" "swaylock.conf" ]
    then "${config.xdg.configHome}/unified-theme/niri/${name}"
    else config.xdg.configFile."niri-trial/${name}".source;
  sessionService = description: command: {
    Unit = {
      Description = description;
      After = [ "niri.service" ];
      PartOf = [ "niri.service" ];
      BindsTo = [ "niri.service" ];
      Requisite = [ "niri.service" ];
    };
    Service = { ExecStart = command; Restart = "on-failure"; RestartSec = 2; };
    Install.WantedBy = [ "niri.service" ];
  };
  idleCommand = lib.concatStringsSep " " [
    "${pkgs.swayidle}/bin/swayidle -w"
    "timeout 240 '${helper} dim' resume '${helper} restore-brightness'"
    "timeout 300 '${helper} lock'"
    "timeout 600 '${niri}/bin/niri msg action power-off-monitors'"
    "resume '${niri}/bin/niri msg action power-on-monitors'"
    (lib.optionalString cfg.idleHibernate "timeout 900 '${helper} idle-hibernate'")
    "before-sleep '${helper} lock'"
    "after-resume '${niri}/bin/niri msg action power-on-monitors'"
    "lock '${helper} lock'"
  ];
  waybar = {
    layer = "top";
    position = "top";
    height = 32;
    spacing = 2;
    reload_style_on_change = true;
    "modules-left" = [ "custom/launcher" "niri/workspaces" "niri/window" ];
    "modules-center" = [ "clock" ];
    "modules-right" = lib.optional hasGpuCollector "custom/gpu"
      ++ lib.optional hasProfileControl "custom/profile" ++ [
      "idle_inhibitor" "tray" "network" "bluetooth"
      "pulseaudio" "backlight" "battery" "custom/notifications" "custom/settings" "custom/power"
    ];
    "custom/launcher" = { format = "󱄅"; "tooltip-format" = "Applications · Super+D"; "on-click" = "${helper} launcher"; };
    "niri/workspaces" = { format = "{index}"; "all-outputs" = false; "disable-click" = false; };
    "niri/window" = { format = "{title}"; "max-length" = 30; "separate-outputs" = true; };
    clock = { format = "{:%a %d %b · %H:%M}"; "tooltip-format" = "<tt><small>{calendar}</small></tt>"; };
    "custom/gpu" = { exec = "${helper} gpu"; "return-type" = "json"; interval = 5; tooltip = true; };
    "custom/profile" = {
      exec = "${helper} profile-status";
      "return-type" = "json";
      interval = 2;
      format = "󰓅 {}";
      "tooltip-format" = "${cfg.powerProfileLabel} · click to cycle";
      "on-click" = "${helper} profile";
    };
    idle_inhibitor = {
      format = "{icon}";
      "format-icons" = { activated = "󰅶"; deactivated = "󰾪"; };
      "tooltip-format-activated" = "Keep awake enabled · click to allow idle locking";
      "tooltip-format-deactivated" = "Normal idle policy · click to keep awake";
    };
    tray = { spacing = 8; "icon-size" = 16; };
    network = {
      "format-wifi" = "󰖩 {signalStrength}%";
      "format-ethernet" = "󰈀";
      "format-disconnected" = "󰖪";
      "tooltip-format" = "{ifname}: {ipaddr}\n{essid}";
      "on-click" = "${pkgs.networkmanagerapplet}/bin/nm-connection-editor";
    };
    bluetooth = {
      format = "󰂯";
      "format-disabled" = "󰂲";
      "format-connected" = "󰂱 {num_connections}";
      "tooltip-format" = "Bluetooth · click to manage devices";
      "on-click" = "${helper} bluetooth";
    };
    pulseaudio = {
      format = "{icon} {volume}%";
      "format-muted" = "󰝟";
      "format-icons" = { default = [ "󰕿" "󰖀" "󰕾" ]; };
      "scroll-step" = 5;
      "on-click" = "${pkgs.pavucontrol}/bin/pavucontrol";
      "on-click-right" = "${pkgs.wireplumber}/bin/wpctl set-mute @DEFAULT_AUDIO_SINK@ toggle";
    };
    backlight = {
      format = "󰃠 {percent}%";
      "on-scroll-up" = "${pkgs.brightnessctl}/bin/brightnessctl --class=backlight set +5%";
      "on-scroll-down" = "${pkgs.brightnessctl}/bin/brightnessctl --class=backlight --min-value=1 set 5%-";
    };
    battery = {
      states = { warning = 25; critical = 10; };
      format = "{icon} {capacity}%";
      "format-charging" = "󰂄 {capacity}%";
      "format-plugged" = "󰚥 {capacity}%";
      "format-icons" = [ "󰂎" "󰁺" "󰁼" "󰁾" "󰂀" "󰁹" ];
      "tooltip-format" = "{timeTo}";
    };
    "custom/notifications" = {
      format = "󰂚";
      "tooltip-format" = "Left: dismiss notifications · Right: restore last";
      "on-click" = "${pkgs.mako}/bin/makoctl dismiss --all";
      "on-click-right" = "${pkgs.mako}/bin/makoctl restore";
    };
    "custom/settings" = { format = "󰒓"; "tooltip-format" = "Desktop controls · Super+S"; "on-click" = "${helper} settings"; };
    "custom/power" = { format = "󰐥"; "tooltip-format" = "Power and session"; "on-click" = "${helper} power"; };
  };
in {
  imports = [ ./theme.nix ];
  # Only the namespaced helper is linked into the user profile. Other programs
  # run by absolute store path or the helper's private PATH, so their desktop
  # files, autostarts and D-Bus activation registrations are not newly exposed
  # to the existing GNOME session.
  home.packages = [ desktop ];

  home.activation.niriTrialScreenshots = lib.hm.dag.entryAfter [ "writeBoundary" ] ''
    run mkdir -p "$HOME/Pictures/NiriTrial"
    run mkdir -p "$HOME/.config/niri-trial"
    ${lib.optionalString cfg.windowsGpuInclude ''
      if [ ! -e "$HOME/.config/niri-trial/windows-gpu.kdl" ]; then
        run /bin/sh -c 'umask 077; printf "%s\n" "// Managed by precision-windows; empty while Linux owns the NVIDIA GPU." > "$HOME/.config/niri-trial/windows-gpu.kdl"'
      fi
    ''}
  '';

  xdg.configFile = {
    "niri-trial/config.kdl".text = builtins.replaceStrings
      [ "@KEYBOARD_LAYOUT@" "@KEYBOARD_VARIANT@" "@KEYBOARD_OPTIONS@" "@DESKTOP_HELPER@" "@WPCTL@" "@PLAYERCTL@" "@BRIGHTNESSCTL@" "@OUTPUTS_CONFIG@" "@FEATURE_BINDINGS@" "@LOCAL_CONFIG@" "@XWAYLAND_SATELLITE@" "@APPEARANCE_CONFIG@"
        "@HOST_CONFIG@" "@RENDER_CONFIG@" "@HOST_BINDINGS@" "@WINDOWS_GPU_INCLUDE@" ]
      [ (builtins.toJSON xkb.layout) (builtins.toJSON xkb.variant) (builtins.toJSON xkb.options) helper
        "${pkgs.wireplumber}/bin/wpctl" "${pkgs.playerctl}/bin/playerctl" "${pkgs.brightnessctl}/bin/brightnessctl"
        (builtins.toJSON "${config.xdg.configFile."niri-trial/outputs.kdl".source}")
        (builtins.toJSON "${config.xdg.configFile."niri-replacements/bindings.kdl".source}")
        (builtins.toJSON "${config.xdg.configFile."niri-trial/local.kdl".source}")
        (builtins.toJSON "${pkgs.xwayland-satellite}/bin/xwayland-satellite")
        (builtins.toJSON "${config.xdg.configHome}/unified-theme/niri/appearance.kdl")
        (if cfg.hostConfig == null then "" else builtins.readFile cfg.hostConfig)
        (lib.optionalString (cfg.renderDevice != null) ''
          debug { render-drm-device ${builtins.toJSON cfg.renderDevice}; }
        '')
        (builtins.replaceStrings [ "@DESKTOP_HELPER@" ] [ helper ] cfg.extraBindings)
        (lib.optionalString cfg.windowsGpuInclude ''
          include optional=true "~/.config/niri-trial/windows-gpu.kdl"
        '') ]
      (builtins.readFile ./desktop/config.kdl);
    # Local Codex must first inspect/capture the actual laptop's existing files
    # into these repository sources. These distributed templates are empty.
    # Preserve existing mutable files in timestamped backups before activation;
    # do not force-overwrite them with Home Manager links.
    "niri-trial/outputs.kdl".source = "${desktopSources}/outputs.kdl";
    "niri-trial/local.kdl".source = "${desktopSources}/local.kdl";
    "niri-trial/waybar.json".text = builtins.toJSON waybar;

  };

  systemd.user.services = {
    niri-trial-waybar = sessionService "Niri panel" "${pkgs.waybar}/bin/waybar --config ${privateConfig "waybar.json"} --style ${privateConfig "waybar.css"}";
    niri-trial-notifications = sessionService "Niri notifications" "${pkgs.mako}/bin/mako --config ${privateConfig "mako.conf"}";
    niri-trial-wallpaper = sessionService "Niri wallpaper" "${pkgs.swaybg}/bin/swaybg -i ${wallpaper} -m fill";
    niri-trial-idle = lib.recursiveUpdate
      (sessionService "Niri lock, dimming and idle policy" idleCommand) {
        Service = {
          RuntimeDirectory = "niri-trial-backlight";
          RuntimeDirectoryMode = "0700";
          UMask = "0077";
          ExecStopPost = "${helper} restore-brightness";
        };
      };
    niri-trial-polkit = sessionService "Niri authentication dialogs" "${pkgs.polkit_gnome}/libexec/polkit-gnome-authentication-agent-1";
    niri-trial-network = sessionService "Niri network authentication and tray" "${pkgs.networkmanagerapplet}/bin/nm-applet --indicator";
    niri-trial-profile = lib.mkIf hasProfileControl
      (sessionService "${cfg.powerProfileLabel} notifications in Niri" "${helper} profile-watch");
    niri-trial-lock = {
      Unit = {
        Description = "Niri screen lock";
        After = [ "niri.service" ];
        PartOf = [ "niri.service" ];
        BindsTo = [ "niri.service" ];
        Requisite = [ "niri.service" ];
      };
      Service = {
        Type = "forking";
        ExecStart = "${pkgs.swaylock}/bin/swaylock --config ${privateConfig "swaylock.conf"} -f";
        TimeoutStartSec = 15;
        Restart = "no";
      };
    };
  };
}

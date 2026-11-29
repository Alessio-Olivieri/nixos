# Additive Precision desktop integration. GNOME settings, MIME associations and
# autostarts remain owned by the existing Home Manager configuration; desktop
# daemons start only in Niri. Keep the established niri-trial runtime namespace.
{ config, lib, pkgs, osConfig, ... }:
let
  niri = osConfig.programs.niri.package;
  xkb = osConfig.services.xserver.xkb;
  hasGpuCollector = osConfig.services.gpu-indicator.enable or false;
  wallpaper = ./desktop/wallpaper.png;
  # Copy the source directory as one store tree so reviewed relative includes
  # in local.kdl/outputs.kdl can refer to additional repository-owned files.
  desktopSources = ./desktop;
  desktop = pkgs.writeShellApplication {
    name = "niri-trial-desktop";
    runtimeInputs = with pkgs; [
      python3 systemd coreutils libnotify fuzzel brightnessctl
      networkmanagerapplet pavucontrol wdisplays
      mission-center niri
    ] ++ [ config.niri-replacements.package ];
    text = ''
      exec ${pkgs.python3}/bin/python3 ${./desktop/desktop.py} "$@"
    '';
  };
  helper = "${desktop}/bin/niri-trial-desktop";
  privateConfig = name: config.xdg.configFile."niri-trial/${name}".source;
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
    "timeout 900 '${helper} idle-hibernate'"
    "before-sleep '${helper} lock'"
    "after-resume '${niri}/bin/niri msg action power-on-monitors'"
    "lock '${helper} lock'"
  ];
  waybar = {
    layer = "top";
    position = "top";
    height = 32;
    spacing = 2;
    "modules-left" = [ "custom/launcher" "niri/workspaces" "niri/window" ];
    "modules-center" = [ "clock" ];
    "modules-right" = lib.optional hasGpuCollector "custom/gpu" ++ [
      "custom/profile" "idle_inhibitor" "tray" "network" "bluetooth"
      "pulseaudio" "backlight" "battery" "custom/notifications" "custom/settings" "custom/power"
    ];
    "custom/launcher" = { format = "󱄅"; "tooltip-format" = "Applications · Super+D"; "on-click" = "${helper} launcher"; };
    "niri/workspaces" = { format = "{index}"; "all-outputs" = false; "disable-click" = false; };
    "niri/window" = { format = "{title}"; "max-length" = 30; "separate-outputs" = true; };
    clock = { format = "{:%a %d %b · %H:%M}"; "tooltip-format" = "<tt><small>{calendar}</small></tt>"; };
    "custom/gpu" = { exec = "${helper} gpu"; "return-type" = "json"; interval = 5; tooltip = true; };
    "custom/profile" = {
      exec = "${pkgs.coreutils}/bin/cat /sys/firmware/acpi/platform_profile";
      interval = 2;
      format = "󰓅 {}";
      "tooltip-format" = "Precision power profile · click or F9 to cycle";
      "on-click" = "precision-profile-next";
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
  # Only the namespaced helper is linked into the user profile. Other programs
  # run by absolute store path or the helper's private PATH, so their desktop
  # files, autostarts and D-Bus activation registrations are not newly exposed
  # to the existing GNOME session.
  home.packages = [ desktop ];

  home.activation.niriTrialScreenshots = lib.hm.dag.entryAfter [ "writeBoundary" ] ''
    run mkdir -p "$HOME/Pictures/NiriTrial"
    run mkdir -p "$HOME/.config/niri-trial"
    if [ ! -e "$HOME/.config/niri-trial/windows-gpu.kdl" ]; then
      run /bin/sh -c 'umask 077; printf "%s\n" "// Managed by precision-windows; empty while Linux owns the NVIDIA GPU." > "$HOME/.config/niri-trial/windows-gpu.kdl"'
    fi
  '';

  xdg.configFile = {
    "niri-trial/config.kdl".text = builtins.replaceStrings
      [ "@KEYBOARD_LAYOUT@" "@KEYBOARD_VARIANT@" "@KEYBOARD_OPTIONS@" "@DESKTOP_HELPER@" "@WPCTL@" "@PLAYERCTL@" "@BRIGHTNESSCTL@" "@OUTPUTS_CONFIG@" "@FEATURE_BINDINGS@" "@LOCAL_CONFIG@" "@XWAYLAND_SATELLITE@" ]
      [ (builtins.toJSON xkb.layout) (builtins.toJSON xkb.variant) (builtins.toJSON xkb.options) helper
        "${pkgs.wireplumber}/bin/wpctl" "${pkgs.playerctl}/bin/playerctl" "${pkgs.brightnessctl}/bin/brightnessctl"
        (builtins.toJSON "${config.xdg.configFile."niri-trial/outputs.kdl".source}")
        (builtins.toJSON "${config.xdg.configFile."niri-replacements/bindings.kdl".source}")
        (builtins.toJSON "${config.xdg.configFile."niri-trial/local.kdl".source}")
        (builtins.toJSON "${pkgs.xwayland-satellite}/bin/xwayland-satellite") ]
      (builtins.readFile ./desktop/config.kdl);
    # Local Codex must first inspect/capture the actual laptop's existing files
    # into these repository sources. These distributed templates are empty.
    # Preserve existing mutable files in timestamped backups before activation;
    # do not force-overwrite them with Home Manager links.
    "niri-trial/outputs.kdl".source = "${desktopSources}/outputs.kdl";
    "niri-trial/local.kdl".source = "${desktopSources}/local.kdl";
    "niri-trial/waybar.json".text = builtins.toJSON waybar;
    "niri-trial/waybar.css".source = ./desktop/waybar.css;
    "niri-trial/fuzzel.ini".text = ''
      [main]
      filter-desktop=yes
      font=JetBrainsMono Nerd Font:size=11
      terminal=${pkgs.kitty}/bin/kitty
      width=55
      lines=12
      horizontal-pad=18
      vertical-pad=12
      inner-pad=8
      icon-theme=Papirus-Dark
      layer=overlay
      [colors]
      background=1e1e2ef2
      text=cdd6f4ff
      match=cba6f7ff
      selection=45475aff
      selection-text=cdd6f4ff
      selection-match=f5c2e7ff
      border=cba6f7ff
      [border]
      width=2
      radius=12
    '';
    "niri-trial/mako.conf".text = ''
      font=JetBrainsMono Nerd Font 10
      background-color=#1e1e2ef2
      text-color=#cdd6f4
      border-color=#cba6f7
      border-size=2
      border-radius=10
      padding=12
      width=360
      margin=12
      default-timeout=7000
      max-visible=5
      anchor=top-right
      layer=overlay
      [urgency=critical]
      border-color=#f38ba8
      default-timeout=0
    '';
    "niri-trial/swaylock.conf".text = ''
      color=1e1e2e
      image=${wallpaper}
      scaling=fill
      font=JetBrainsMono Nerd Font
      indicator-radius=85
      indicator-thickness=5
      inside-color=1e1e2edd
      ring-color=cba6f7
      key-hl-color=89b4fa
      line-color=00000000
      separator-color=00000000
      inside-wrong-color=1e1e2edd
      ring-wrong-color=f38ba8
      text-color=cdd6f4
      show-failed-attempts
    '';
  };

  systemd.user.services = {
    niri-trial-waybar = sessionService "Niri trial panel" "${pkgs.waybar}/bin/waybar --config ${privateConfig "waybar.json"} --style ${privateConfig "waybar.css"}";
    niri-trial-notifications = sessionService "Niri trial notifications" "${pkgs.mako}/bin/mako --config ${privateConfig "mako.conf"}";
    niri-trial-wallpaper = sessionService "Niri trial wallpaper" "${pkgs.swaybg}/bin/swaybg -i ${wallpaper} -m fill";
    niri-trial-idle = lib.recursiveUpdate
      (sessionService "Niri lock, dimming and idle policy" idleCommand) {
        Service = {
          RuntimeDirectory = "niri-trial-backlight";
          RuntimeDirectoryMode = "0700";
          UMask = "0077";
          ExecStopPost = "${helper} restore-brightness";
        };
      };
    niri-trial-polkit = sessionService "Niri trial authentication dialogs" "${pkgs.polkit_gnome}/libexec/polkit-gnome-authentication-agent-1";
    niri-trial-network = sessionService "Niri trial network authentication and tray" "${pkgs.networkmanagerapplet}/bin/nm-applet --indicator";
    niri-trial-profile = sessionService "Precision power profile notifications in Niri" "${helper} profile-watch";
    niri-trial-lock = {
      Unit = {
        Description = "Niri trial screen lock";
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

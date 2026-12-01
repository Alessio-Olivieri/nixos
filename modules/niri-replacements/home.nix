{ config, options, lib, pkgs, osConfig ? { }, ... }:
let
  cfg = config.niri-replacements;
  kdeConnect = pkgs.kdePackages.kdeconnect-kde;
  themeHelper = config.unified-theme.package;
  python = pkgs.python3.withPackages (p: [ p.pyzbar p.pillow ]);
  control = pkgs.writeShellApplication {
    name = "niri-replacements";
    runtimeInputs = with pkgs; [
      libnotify fuzzel overskride kdeConnect
      cliphist wl-clipboard qrencode grim slurp swayimg
      systemd headsetcontrol themeHelper
    ];
    text = ''
      export NIRI_REPLACEMENTS_SELF="$0"
      export NIRI_NIGHT_LIGHT_SCHEDULE="${cfg.nightLight.from}–${cfg.nightLight.to} at ${toString cfg.nightLight.temperature} K"
      export NIRI_CHARGING_BACKEND=${lib.escapeShellArg cfg.charging.backend}
      export NIRI_CHARGING_COMMAND=${lib.escapeShellArg (builtins.toJSON cfg.charging.command)}
      ${if cfg.charging.backend == "dell" then ''
        export NIRI_SMBIOS_COMMAND="${pkgs.libsmbios}/sbin/smbios-battery-ctl"
        export NIRI_CHARGE_START="${toString (osConfig.services.tlp.settings.START_CHARGE_THRESH_BAT0 or 75)}"
        export NIRI_CHARGE_END="${toString (osConfig.services.tlp.settings.STOP_CHARGE_THRESH_BAT0 or 80)}"
      '' else ''
        unset NIRI_SMBIOS_COMMAND NIRI_CHARGE_START NIRI_CHARGE_END
      ''}
      exec ${python}/bin/python3 ${./control.py} "$@"
    '';
  };
  niriService = description: command: {
    Unit = {
      Description = description;
      After = [ "niri.service" ];
      PartOf = [ "niri.service" ];
      BindsTo = [ "niri.service" ];
      Requisite = [ "niri.service" ];
    };
    Service = {
      ExecStart = command;
      Restart = "on-failure";
      RestartSec = 2;
    };
    Install.WantedBy = [ "niri.service" ];
  };
  bindings = ''
    binds {
        Mod+Shift+B hotkey-overlay-title="Bluetooth" { spawn "${control}/bin/niri-replacements" "bluetooth"; }
        Mod+Shift+K hotkey-overlay-title="KDE Connect" { spawn "${control}/bin/niri-replacements" "kdeconnect"; }
        Mod+V hotkey-overlay-title="Clipboard history" { spawn "${control}/bin/niri-replacements" "clipboard"; }
        Mod+Shift+Q hotkey-overlay-title="QR from clipboard" { spawn "${control}/bin/niri-replacements" "qr-encode"; }
        Mod+Ctrl+Shift+Q hotkey-overlay-title="Scan QR into clipboard" { spawn "${control}/bin/niri-replacements" "qr-scan"; }
        Mod+Shift+T hotkey-overlay-title="Toggle light / dark theme" { spawn "${control}/bin/niri-replacements" "theme-toggle"; }
        Mod+Shift+N hotkey-overlay-title="Night Light" { spawn "${control}/bin/niri-replacements" "night-light"; }
    }
  '';
  sessionServiceNames = [
    "niri-replacements-kdeconnect-daemon"
    "niri-replacements-kdeconnect-indicator"
    "niri-replacements-clipboard"
    "niri-replacements-night-light"
  ];
in
{
  options.niri-replacements = {
    enable = lib.mkEnableOption "Niri replacements for GNOME-dependent desktop features";
    package = lib.mkOption {
      type = lib.types.package;
      readOnly = true;
      default = control;
      description = "The pinned helper used by the shared Niri settings menu.";
    };
    charging = {
      backend = lib.mkOption {
        type = lib.types.enum [ "none" "dell" "command" ];
        default = "none";
        description = "Host battery control: explicitly opt in to Dell firmware or a host control application.";
      };
      command = lib.mkOption {
        type = lib.types.listOf lib.types.str;
        default = [ ];
        description = "Argument vector for the host battery control application, without a shell.";
      };
    };
    nightLight = {
      from = lib.mkOption {
        type = lib.types.strMatching "([01][0-9]|2[0-3]):[0-5][0-9]";
        default = "20:00";
        description = "Local start time, matching the inherited manual GNOME Night Light schedule.";
      };
      to = lib.mkOption {
        type = lib.types.strMatching "([01][0-9]|2[0-3]):[0-5][0-9]";
        default = "06:00";
        description = "Local end time for Night Light.";
      };
      temperature = lib.mkOption {
        type = lib.types.ints.between 1000 6499;
        default = 3509;
        description = "Night-time temperature in Kelvin, matching the existing GNOME preference.";
      };
    };
  };

  config = lib.mkIf cfg.enable ({
    home.packages = [ control ];

    xdg.configFile = {
      "niri-replacements/bindings.kdl".text = bindings;
    };

    systemd.user.services = {
      niri-replacements-kdeconnect-daemon = niriService
        "KDE Connect daemon for Niri"
        "${kdeConnect}/bin/kdeconnectd";
      niri-replacements-kdeconnect-indicator = lib.recursiveUpdate
        (niriService "KDE Connect tray indicator for Niri" "${kdeConnect}/bin/kdeconnect-indicator")
        {
          Unit = {
            Requires = [ "niri-replacements-kdeconnect-daemon.service" ];
            After = [ "niri.service" "niri-replacements-kdeconnect-daemon.service" ];
          };
        };
      niri-replacements-clipboard = lib.recursiveUpdate
        (niriService "Private runtime clipboard history for Niri" "${control}/bin/niri-replacements clipboard-watch")
        {
          Service = {
            RuntimeDirectory = "niri-replacements";
            RuntimeDirectoryMode = "0700";
            UMask = "0077";
            Restart = "always";
          };
        };
      # Niri 26.04 implements wlr-gamma-control; keep one gamma client per session.
      # Stopping this unit releases the controls and restores neutral gamma.
      niri-replacements-night-light = niriService
        "Niri Night Light, matching the existing 3509 K manual schedule"
        "${pkgs.wlsunset}/bin/wlsunset -t ${toString cfg.nightLight.temperature} -T 6500 -S ${cfg.nightLight.to} -s ${cfg.nightLight.from}";
    };

    assertions = [
      {
        assertion = cfg.charging.backend != "command" || cfg.charging.command != [ ];
        message = "Niri battery controls using the command backend require a host command.";
      }
      {
        assertion = cfg.nightLight.from != cfg.nightLight.to;
        message = "Night Light start and end times must differ.";
      }
      {
        assertion = lib.all (name: config.systemd.user.services ? ${name}) sessionServiceNames;
        message = "All Niri replacement services must be present.";
      }
    ];
  } // lib.optionalAttrs (options ? gnome-manager.safeThemeSwitching) {
    # Retained compatibility flag; all hosts now use the shared helper.
    gnome-manager.safeThemeSwitching = true;
  });
}

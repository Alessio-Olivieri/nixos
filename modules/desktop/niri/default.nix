# Shared Niri session. Hardware, authentication and Windows GPU handoff belong
# to host adapters; this module owns only desktop services and their config.
{ config, lib, pkgs, ... }:
let
  cfg = config.desktop.niri;
  home = config.home-manager.users.${cfg.user};
  configFile = home.xdg.configFile."niri-trial/config.kdl";
  sessionConfig = configFile.source;
  bindingsConfig = home.xdg.configFile."niri-replacements/bindings.kdl".source;
  parserBindings = pkgs.writeText "unified-niri-feature-bindings-validate.kdl"
    (builtins.unsafeDiscardStringContext home.xdg.configFile."niri-replacements/bindings.kdl".text);
  # Validation needs KDL bytes, not every application named in spawn actions.
  # Retain required include files explicitly below after discarding context.
  parserConfig = pkgs.writeText "unified-niri-${config.networking.hostName}-validate.kdl"
    (builtins.replaceStrings
      [ (builtins.unsafeDiscardStringContext (toString bindingsConfig)) ]
      [ (toString parserBindings) ]
      (builtins.unsafeDiscardStringContext configFile.text));
  outputsConfig = home.xdg.configFile."niri-trial/outputs.kdl".source;
  localConfig = home.xdg.configFile."niri-trial/local.kdl".source;
  themeFiles = import ./desktop/theme-files.nix { inherit pkgs; };
  fuzzelConfig = mode: pkgs.writeText "unified-niri-fuzzel-${mode}-validate.ini"
    (builtins.unsafeDiscardStringContext themeFiles.${mode}."fuzzel.ini".text);
  configCheck = pkgs.runCommand "unified-niri-config-check-${config.networking.hostName}" { } ''
    ${pkgs.python3}/bin/python3 -B -m unittest discover \
      -s ${./desktop} -p 'test_*.py' -v
    test -r ${outputsConfig}
    test -r ${localConfig}
    test -r ${parserBindings}
    ${config.programs.niri.package}/bin/niri validate --config ${parserConfig}
    ${pkgs.fuzzel}/bin/fuzzel --config ${fuzzelConfig "dark"} --check-config
    ${pkgs.fuzzel}/bin/fuzzel --config ${fuzzelConfig "light"} --check-config
    ${config.programs.niri.package}/bin/niri validate --config ${themeFiles.dark."appearance.kdl"}
    ${config.programs.niri.package}/bin/niri validate --config ${themeFiles.light."appearance.kdl"}
    touch "$out"
  '';
in {
  imports = [ ../../niri-replacements ];

  options.desktop.niri = {
    enable = lib.mkEnableOption "the shared Niri desktop alongside GNOME";
    user = lib.mkOption {
      type = lib.types.str;
      default = "lexyo";
      description = "Existing Home Manager account that owns this desktop.";
    };
    customConfigDirectory = lib.mkOption {
      type = lib.types.path;
      default = ./desktop;
      description = "Host directory containing outputs.kdl and local.kdl, including relative dependencies.";
    };
    hostConfig = lib.mkOption {
      type = lib.types.nullOr lib.types.path;
      default = null;
      description = "Optional host-specific KDL fragment, inserted before user customizations.";
    };
    renderDevice = lib.mkOption {
      type = lib.types.nullOr lib.types.str;
      default = null;
      description = "Optional stable DRM render node; other GPUs remain available for outputs.";
    };
    extraBindings = lib.mkOption {
      type = lib.types.lines;
      default = "";
      description = "Entries inside the common binds block; @DESKTOP_HELPER@ resolves to the shared helper.";
    };
    integratedGpuName = lib.mkOption {
      type = lib.types.str;
      default = "Integrated";
      description = "Integrated GPU label for the existing collector protocol.";
    };
    powerProfileCommand = lib.mkOption {
      type = lib.types.listOf lib.types.str;
      default = [ ];
      description = "Host's profile-cycle command as argv; empty disables the profile control.";
    };
    powerProfileLabel = lib.mkOption {
      type = lib.types.str;
      default = "Power profile";
      description = "Title used for host profile notifications.";
    };
    settingsActions = lib.mkOption {
      type = lib.types.attrsOf (lib.types.listOf lib.types.str);
      default = { };
      description = "Host-only settings menu actions, with argv rather than shell commands.";
    };
    windowsGpuInclude = lib.mkOption {
      type = lib.types.bool;
      default = false;
      description = "Enable the existing Precision Windows controller's runtime include.";
    };
    idleHibernate = lib.mkOption {
      type = lib.types.bool;
      default = true;
      description = "Hibernate after 15 idle minutes only on battery, when logind permits and locking succeeds.";
    };
  };

  config = lib.mkIf cfg.enable {
    niri-replacements.enable = true;
    system.nixos.tags = [ "niri" ];
    programs.niri = {
      enable = true;
      useNautilus = false;
    };
    environment.systemPackages = [ pkgs.xwayland-satellite ];
    # GDM remembers a user's last choice; GNOME remains selectable at login.
    services.displayManager.defaultSession = lib.mkDefault "niri";
    xdg.portal.config.niri = {
      "org.freedesktop.impl.portal.ScreenCast" = "gnome";
      "org.freedesktop.impl.portal.FileChooser" = "gtk";
      "org.freedesktop.impl.portal.Secret" = "gnome-keyring";
    };
    # The upstream Wayland module provides the password PAM stack. Hosts may
    # add their reviewed broker; no camera or face-auth policy is shared here.
    security.pam.services.swaylock.allowNullPassword = false;
    systemd.user.services.niri = {
      restartIfChanged = false;
      enableDefaultPath = false;
      serviceConfig.ExecStart = lib.mkForce [
        ""
        # Both EGL vendors must be visible to the compositor on hybrid laptops.
        # This affects Niri only; application offload wrappers stay host-owned.
        "${pkgs.coreutils}/bin/env -u __EGL_VENDOR_LIBRARY_FILENAMES NIRI_CONFIG=${sessionConfig} ${config.programs.niri.package}/bin/niri --session"
      ];
    };
    home-manager.users.${cfg.user} = {
      imports = [ ./home.nix ../../niri-replacements/home.nix ];
      niri-replacements.enable = true;
    };
    system.build = {
      unifiedNiriConfig = sessionConfig;
      unifiedNiriParserConfig = parserConfig;
      unifiedNiriCheck = configCheck;
    };
    system.extraDependencies = [ configCheck ];
    assertions = [
      {
        assertion = config.services.displayManager.gdm.enable
          && config.services.desktopManager.gnome.enable
          && home.gnome-manager.enable;
        message = "The shared Niri desktop requires GDM and the existing GNOME/PaperWM fallback.";
      }
      {
        assertion = home.unified-theme.enable;
        message = "The shared Niri desktop requires the unified Catppuccin appearance module.";
      }
      {
        assertion = !cfg.windowsGpuInclude || config.networking.hostName == "precision7560";
        message = "Only the Precision adapter may enable its Windows GPU runtime include.";
      }
      {
        assertion = lib.versionAtLeast config.programs.niri.package.version "26.04";
        message = "The shared configuration uses Niri 26.04 optional includes and Xwayland integration.";
      }
    ];
  };
}

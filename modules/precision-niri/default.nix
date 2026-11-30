# Self-contained additive module for the Precision configuration. The shared
# flake supplies the existing Home Manager, GNOME/PaperWM, hardware and Windows
# integrations; select Niri at GDM while retaining those fallbacks.
{ config, lib, pkgs, ... }:
let
  configFile = config.home-manager.users.lexyo.xdg.configFile."niri-trial/config.kdl";
  trialConfig = configFile.source;
  home = config.home-manager.users.lexyo;
  outputsConfig = home.xdg.configFile."niri-trial/outputs.kdl".source;
  localConfig = home.xdg.configFile."niri-trial/local.kdl".source;
  featureBindings = home.xdg.configFile."niri-replacements/bindings.kdl".source;
  # The parser needs the exact KDL text, not the executable closures named by
  # spawn actions. Strip dependency context for this validation copy only, so
  # checking syntax does not rebuild the inherited patched GNOME stack. The
  # required include files are retained explicitly in configCheck below. The
  # actual session still uses trialConfig with all normal store references.
  parserConfig = pkgs.writeText "precision-niri-trial-validate.kdl"
    (builtins.unsafeDiscardStringContext configFile.text);
  themeFiles = import ./desktop/theme-files.nix { inherit pkgs; };
  fuzzelConfig = pkgs.writeText "precision-niri-fuzzel-dark-validate.ini"
    (builtins.unsafeDiscardStringContext themeFiles.dark."fuzzel.ini".text);
  fuzzelLightConfig = pkgs.writeText "precision-niri-fuzzel-light-validate.ini"
    (builtins.unsafeDiscardStringContext themeFiles.light."fuzzel.ini".text);
  gamingLauncher = lib.findFirst
    (package: (package.name or "") == "windows-gaming.desktop")
    (throw "The Precision Windows Gaming launcher is missing")
    home.home.packages;
  # Validate the actual generated launcher bytes with Home Manager's existing
  # desktop-file-validate hook, without building its unrelated Exec closure.
  gamingLauncherCheck = gamingLauncher.overrideAttrs (old: {
    text = builtins.unsafeDiscardStringContext old.text;
  });
  configCheck = pkgs.runCommand "precision-niri-config-check" { } ''
    ${pkgs.python3}/bin/python3 -B -m unittest discover \
      -s ${./desktop} -p 'test_*.py' -v
    # These explicit dependencies make the REQUIRED store includes available
    # even though the main validation text's dependency context was stripped.
    test -r ${outputsConfig}
    test -r ${featureBindings}
    test -r ${localConfig}
    ${config.programs.niri.package}/bin/niri validate --config ${parserConfig}
    ${pkgs.fuzzel}/bin/fuzzel --config ${fuzzelConfig} --check-config
    ${pkgs.fuzzel}/bin/fuzzel --config ${fuzzelLightConfig} --check-config
    ${config.programs.niri.package}/bin/niri validate --config ${themeFiles.dark."appearance.kdl"}
    ${config.programs.niri.package}/bin/niri validate --config ${themeFiles.light."appearance.kdl"}
    test -f ${gamingLauncherCheck}/share/applications/windows-gaming.desktop
    touch "$out"
  '';
in {
  imports = [ ../niri-replacements ];

  niri-replacements.enable = true;
  system.nixos.tags = [ "niri" ];

  programs.niri = {
    enable = true;
    # Keep the original GNOME file chooser configuration. Only the Niri
    # portal selector uses GTK, independently of a running Nautilus instance.
    useNautilus = false;
  };

  environment.systemPackages = [ pkgs.xwayland-satellite ];

  # Match this laptop's established GNOME power-button preference. Niri delegates
  # the key to logind; sleep inhibitors (including Windows Gaming) still apply.
  services.logind.settings.Login.HandlePowerKey = "hibernate";

  xdg.portal.config.niri = {
    "org.freedesktop.impl.portal.ScreenCast" = "gnome";
    "org.freedesktop.impl.portal.FileChooser" = "gtk";
    "org.freedesktop.impl.portal.Secret" = "gnome-keyring";
  };

  # Niri's module supplies the GTK/GNOME portal backends, polkit and its
  # systemd session. The machine configuration supplies the keyring, BlueZ
  # and GVfs; the trial's Bluetooth UI talks directly to the existing BlueZ.
  # precision-camera.nix imports the single authentication owner. Its broker
  # supplies face authentication without giving the Wayland locker root access.

  systemd.user.services.niri = {
    # Keep the session alive across rebuilds, like the upstream NixOS module.
    restartIfChanged = false;
    enableDefaultPath = false;
    serviceConfig.ExecStart = lib.mkForce [
      ""
      # Apply this after niri-session has loaded the login environment.
      # Both EGL vendors are available to Niri for hybrid-GPU display paths;
      # the original GNOME environment and GPU helper scripts are unchanged.
      "${pkgs.coreutils}/bin/env -u __EGL_VENDOR_LIBRARY_FILENAMES NIRI_CONFIG=${trialConfig} ${config.programs.niri.package}/bin/niri --session"
    ];
  };

  home-manager.users.lexyo = {
    imports = [ ./home.nix ../niri-replacements/home.nix ];
    niri-replacements.enable = true;
    # Keep Gaming's shortcut GNOME-only until the explicit Niri qualification
    # opt-in. The independent controller/root guards remain authoritative.
    # Use the registered GNOME desktop name: this desktop-file validator does
    # not accept "niri" in NotShowIn, and an "X-niri" name would not match it.
    # Log out fully before changing sessions; concurrent same-user graphical
    # sessions are outside this trial's supported workflow.
    xdg.desktopEntries.windows-gaming.settings =
      lib.optionalAttrs (!config.services.precision-windows.niriGamingEnabled) {
        OnlyShowIn = "GNOME;";
      };
  };

  system.build = {
    # The privileged GPU admission check pins this exact generated configuration,
    # including its reviewed Intel renderer and controlled runtime include.
    precisionNiriConfig = trialConfig;
    precisionNiriCheck = configCheck;
    # Preserve the established check name for existing operator commands.
    niriTrialConfigCheck = configCheck;
  };
  system.extraDependencies = [ configCheck ];

  assertions = [
    {
      assertion = config.networking.hostName == "precision7560";
      message = "This additive Niri module is for the existing Precision 7560 configuration.";
    }
    {
      assertion = config.services.displayManager.gdm.enable
        && config.services.desktopManager.gnome.enable
        && config.home-manager.users.lexyo.gnome-manager.enable;
      message = "The Niri module requires GNOME, GDM and the existing PaperWM Home Manager configuration to remain available.";
    }
    {
      assertion = config.services.precision-windows.useHostCompositorBaseline;
      message = "Keep the Precision's repaired Mutter baseline during the additive Niri trial.";
    }
  ];
}

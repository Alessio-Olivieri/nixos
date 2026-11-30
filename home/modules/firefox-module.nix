{ config, pkgs, lib, inputs, osConfig ? {}, ... }:
  let
    browserTheme = import ./firefox-theme/theme.nix { inherit lib; };
    browserMimeTypes = [
      "text/html" "application/xhtml+xml" "application/x-extension-htm"
      "application/x-extension-html" "application/x-extension-xhtml"
      "x-scheme-handler/http" "x-scheme-handler/https"
      "x-scheme-handler/about" "x-scheme-handler/unknown"
    ];
    palettes = import ./unified-theme/palettes.nix;
    oldDarkReader = builtins.fromJSON (builtins.readFile ../../files/backups/Dark-Reader-Settings.json);
    darkReader = oldDarkReader // {
      enabled = true;
      fetchNews = false;
      changeBrowserTheme = false;
      detectDarkTheme = true;
      enableForPDF = false;
      enableForProtectedPages = false;
      automation = { enabled = true; mode = "system"; behavior = "OnOff"; };
      theme = oldDarkReader.theme // {
        mode = 1;
        engine = "dynamicTheme";
        darkSchemeBackgroundColor = "#${palettes.mocha.base}";
        darkSchemeTextColor = "#${palettes.mocha.text}";
        lightSchemeBackgroundColor = "#${palettes.latte.base}";
        lightSchemeTextColor = "#${palettes.latte.text}";
        darkColorScheme = "Default";
        lightColorScheme = "Default";
        selectionColor = "#${palettes.mocha.lavender}";
      };
    };
    intelOnly = lib.attrByPath [ "system" "build" "precisionIntelOnly" ] null osConfig;
    firefoxLauncher = pkgs.writeShellScriptBin "firefox" ''
      export MOZ_ENABLE_WAYLAND=1
      ${lib.optionalString (intelOnly != null) ''
        export MOZ_DRM_DEVICE=/dev/dri/by-path/pci-0000:00:02.0-render
        export LIBVA_DRIVER_NAME=iHD
      ''}
      exec ${lib.optionalString (intelOnly != null) "${intelOnly}/bin/intel-only "}${config.programs.firefox.finalPackage}/bin/firefox "$@"
    '';
    lock-false = {
      Value = false;
      Status = "locked";
    };
    lock-true = {
      Value = true;
      Status = "locked";
    };
  in
{   
  options = {
    firefox-module.enable = lib.mkEnableOption "Enables Firefox Nix settings";
  };
  # in F12 search for "Add-on "{abcbde6d-57a1-45e3-9654-da805cf3568b}" not found so setting status to UNINSTALLED; exact error: Error: Addon not found"
  config = lib.mkIf config.firefox-module.enable {
    home.packages = [ (lib.hiPrio firefoxLauncher) ];
    home.sessionVariables.BROWSER = "firefox";
    xdg.mimeApps = {
      enable = true;
      defaultApplications = lib.genAttrs browserMimeTypes (_: [ "firefox.desktop" ]);
    };
    # Optional supported imports; do not overwrite existing extension storage.
    xdg.configFile = {
      "unified-theme/browser-imports/tabliss.json".source = ../../files/backups/tabliss.json;
      "unified-theme/browser-imports/Dark-Reader-Settings.json".text = builtins.toJSON darkReader;
    };
    xdg.desktopEntries.firefox = {
      name = "Firefox";
      genericName = "Web Browser";
      exec = "${firefoxLauncher}/bin/firefox %u";
      icon = "firefox";
      terminal = false;
      categories = [ "Network" "WebBrowser" ];
      startupNotify = true;
      mimeType = browserMimeTypes;
      settings.StartupWMClass = "firefox";
      actions = {
        new-window = { name = "New Window"; exec = "${firefoxLauncher}/bin/firefox --new-window %u"; };
        private-window = { name = "New Private Window"; exec = "${firefoxLauncher}/bin/firefox --private-window %u"; };
      };
    };
    programs.firefox = {
      enable = true;
      nativeMessagingHosts = [ (pkgs.callPackage ../packages/ab-download-manager.nix {}) ];
      policies = {
        DisableTelemetry = true;
        DisableFirefoxStudies = true;
        EnableTrackingProtection = {
          Value= true;
          Locked = true;
          Cryptomining = true;
          Fingerprinting = true;
        };
        DisablePocket = true;
        OverrideFirstRunPage = "";
        OverridePostUpdatePage = "";
        DontCheckDefaultBrowser = true;
        Preferences = {
            # Native system appearance is authoritative for the shared palette.
            "extensions.activeThemeID" = { Value = "default-theme@mozilla.org"; Status = "locked"; };
            "browser.theme.toolbar-theme" = { Value = 2; Status = "locked"; };
            "browser.theme.content-theme" = { Value = 2; Status = "locked"; };
            "layout.css.prefers-color-scheme.content-override" = { Value = 2; Status = "locked"; };
            # Confirm before closing multiple tabs or using the quit shortcut.
            "browser.warnOnQuit" = lock-true;
            "browser.warnOnQuitShortcut" = lock-true;
            "browser.tabs.warnOnClose" = lock-true;
            "browser.sessionstore.warnOnQuit" = lock-true;

            "toolkit.legacyUserProfileCustomizations.stylesheets" = lock-true;
            # Native driver detection keeps hardware acceleration enabled where
            # supported. The Precision launcher chooses Intel; no force-enable
            # flag overrides Gecko's driver safety blocklist.
            "layout.css.backdrop-filter.enabled" = lock-true;
            "svg.context-properties.content.enabled" = lock-true;
            "widget.gtk.ignore-bogus-leave-notify" = lock-true;
            "browser.toolbars.bookmarks.visibility" = {Value = "newtab"; Status = "locked";};

            "sidebar.verticalTabs" = lock-true;
            "sidebar.verticalTabs.dragToPinPromo.dismissed" = lock-true;
            "sidebar.animation.expand-on-hover.delay-duration-ms" = {Status="locked"; Value=100;};
            "sidebar.animation.expand-on-hover.duration-ms" = {Status="locked"; Value=200;};
            "sidebar.visibility" = {Status="locked"; Value = "expand-on-hover";};
        };
        /* ---- EXTENSIONS ---- */
        # Check about:support for extension/add-on ID strings.
        # Valid strings for installation_mode are "allowed", "blocked",
        # "force_installed" and "normal_installed".
        ExtensionSettings = {
          "*".installation_mode = "allowed"; # keep additional user-installed add-ons permitted
          #TreeStyleTab
          # "treestyletab@piro.sakura.ne.jp" = {
          #   install_url = "https://addons.mozilla.org/firefox/downloads/latest/tree-style-tab/latest.xpi";
          #   installation_mode = "force_installed";
          #   private_browsing = true;
          # };
          "firefox-integration@abdownloadmanager.com" = {
            install_url = "https://addons.mozilla.org/firefox/downloads/latest/ab-download-manager/latest.xpi";
            installation_mode = "force_installed";
          };
          "uBlock0@raymondhill.net" = {
            install_url = "https://addons.mozilla.org/firefox/downloads/latest/ublock-origin/latest.xpi";
            installation_mode = "force_installed";
            private_browsing = true;
          };
          "extension@tabliss.io" = {
            install_url = "https://addons.mozilla.org/firefox/downloads/latest/tabliss/latest.xpi";
            installation_mode = "force_installed";
            private_browsing = true;            
          }; 
          "@testpilot-containers" = {
            install_url = "https://addons.mozilla.org/firefox/downloads/latest/multi-account-containers/latest.xpi";
            installation_mode = "force_installed";    
          };
          # "Tab-Session-Manager@sienori" = {
          #   install_url = "https://addons.mozilla.org/firefox/downloads/latest/tab-session-manager/latest.xpi";
          #   installation_mode = "force_installed";    
          # };
          "addon@darkreader.org" = {
            install_url = "https://addons.mozilla.org/firefox/downloads/latest/darkreader/latest.xpi";
            installation_mode = "force_installed";
            private_browsing = true;    
          };
          # "tst-indent-line@piro.sakura.ne.jp" = {
          #   install_url = "https://addons.mozilla.org/firefox/downloads/latest/tst-indent-line/latest.xpi";
          #   installation_mode = "force_installed";
          #   private_browsing = true;   
          # };
          "idcac-pub@guus.ninja" = {
            install_url = "https://addons.mozilla.org/firefox/downloads/latest/istilldontcareaboutcookies/latest.xpi";
            installation_mode = "force_installed"; 
            private_browsing = true;
          };
          "jid1-MnnxcxisBPnSXQ@jetpack" = {
            install_url = "https://addons.mozilla.org/firefox/downloads/latest/privacy-badger17/latest.xpi";
            installation_mode = "force_installed";
            private_browsing = true; 
          };
          # Use the system appearance authority, not a second theme schedule.
          # Privacy Badger and doqment below remain installed in Firefox.
          "{9ed7d361-ccd9-4cad-9846-977da2651fb5}" = {
            installation_mode = "blocked";
            blocked_install_message = "System appearance replaces the independent AutomaticDark schedule.";
          };
          "{c827c446-3d00-4160-a992-3ebcbe6d81a6}".installation_mode = "blocked";
          "{5ee380f7-abda-467c-ae9a-d30bf8f0d1d6}".installation_mode = "blocked";
          "it-IT@dictionaries.addons.mozilla.org" = {
            install_url = "https://addons.mozilla.org/firefox/downloads/latest/dizionario-italiano/latest.xpi";
            installation_mode = "force_installed";
            private_browsing = true; 
          };
          "{abcbde6d-57a1-45e3-9654-da805cf3568b}" = {
            install_url = "https://addons.mozilla.org/firefox/downloads/latest/doqment/latest.xpi";
            installation_mode = "force_installed";
            private_browsing = true; 
          };
        };
      };
      profiles = {
        default = {
        id = 0;
        isDefault = true;
        # Here's the key part: define your userChrome and userContent
        userChrome = browserTheme.userChrome + "\n" + builtins.readFile ./submodules/chrome/userChrome.css;
        userContent = browserTheme.userContent;
            # userContent = builtins.readFile ./path/to/your/userContent.css;
        };
      };
    };
  };
}



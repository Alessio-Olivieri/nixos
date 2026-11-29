{ machinePath ? /etc/nixos }:
let
  machine = builtins.getFlake ("path:" + toString machinePath);
  nixos = (machine.nixosConfigurations.precision.extendModules {
    modules = [
      {
        niri-replacements.enable = true;
        programs.niri.enable = true;
      }
    ];
  }).config;
  home = machine.inputs.home-manager.lib.homeManagerConfiguration {
    inherit (machine.nixosConfigurations.precision) pkgs;
    modules = [
      ../home.nix
      {
        _module.args.osConfig = nixos;
        home.username = "lexyo";
        home.homeDirectory = "/home/lexyo";
        home.stateVersion = "26.05";
        niri-replacements.enable = true;
        programs.home-manager.enable = true;
      }
    ];
  };
  source = ../.;
  python = machine.nixosConfigurations.precision.pkgs.python3.withPackages (p: [ p.pyzbar p.pillow ]);
  services = home.config.systemd.user.services;
  featureBindingsFile = home.config.xdg.configFile."niri-replacements/bindings.kdl".source;
  featureBindings = home.config.xdg.configFile."niri-replacements/bindings.kdl".text;
  liveThemeCheck = import ./theme-gtk4-check.nix {
    inherit (machine.nixosConfigurations.precision) pkgs;
  };
in
assert nixos.programs.niri.enable;
assert nixos.services.displayManager.gdm.enable && nixos.services.desktopManager.gnome.enable;
assert nixos.hardware.bluetooth.enable;
assert builtins.any (r: r.from == 1714 && r.to == 1764) nixos.networking.firewall.allowedTCPPortRanges;
assert builtins.any (r: r.from == 1714 && r.to == 1764) nixos.networking.firewall.allowedUDPPortRanges;
assert services ? niri-replacements-kdeconnect-daemon;
assert services ? niri-replacements-kdeconnect-indicator;
assert services ? niri-replacements-clipboard;
assert services ? niri-replacements-theme;
assert services ? niri-replacements-night-light;
assert services.niri-replacements-clipboard.Unit.BindsTo == [ "niri.service" ];
assert services.niri-replacements-theme.Unit.BindsTo == [ "niri.service" ];
assert builtins.match ".*Mod\\+Shift\\+B.*bluetooth.*" featureBindings != null;
assert builtins.match ".*Mod\\+Shift\\+T.*theme-toggle.*" featureBindings != null;
assert services.niri-replacements-night-light.Unit.BindsTo == [ "niri.service" ];
assert home.config.niri-replacements.nightLight.temperature == 3509;
assert home.config.niri-replacements.nightLight.from == "20:00";
assert home.config.niri-replacements.nightLight.to == "06:00";
machine.nixosConfigurations.precision.pkgs.runCommand "niri-replacements-evaluation-check" { } ''
  test -e ${liveThemeCheck}
  export PATH=${machine.nixosConfigurations.precision.pkgs.lib.makeBinPath [
    machine.nixosConfigurations.precision.pkgs.qrencode
  ]}:$PATH
  export PRECISION_REQUIRE_QR_TOOLS=1
  ${python}/bin/python3 -B -m unittest discover -s ${source}/tests -p 'test_*.py' -v
  ${machine.nixosConfigurations.precision.pkgs.niri}/bin/niri validate --config ${featureBindingsFile}
  touch "$out"
''

# Synthetic hardware is used only to evaluate the profile, never to install it.
{ configuration, pkgs, lib }:
let
  fixture = configuration.extendModules {
    modules = [ ({ lib, ... }: {
      hardware.asus-fa608up = {
        configured = lib.mkForce true;
        amdPciAddress = lib.mkForce "0000:65:00.0";
        nvidiaPciAddress = lib.mkForce "0000:01:00.0";
        irCamera = lib.mkForce null;
      };
      fileSystems = lib.mkForce {
        "/" = { device = "none"; fsType = "tmpfs"; };
        "/boot" = { device = "/dev/test-efi"; fsType = "vfat"; };
      };
      boot.initrd.luks.devices = lib.mkForce { };
      swapDevices = lib.mkForce [ ];
      boot.resumeDevice = lib.mkForce "";
    }) ];
  };
  c = fixture.config;
  h = (fixture.extendModules {
    modules = [ {
      hardware.asus-fa608up.irCamera = lib.mkOverride 40 "/dev/v4l/by-path/test-asus-ir";
    } ];
  }).config;
  source = lib.cleanSourceWith {
    src = ./.;
    filter = path: type: type == "directory"
      || builtins.elem (baseNameOf path) [ "prepare.py" "test_prepare.py" "keyboard-native.py" "test_keyboard_native.py" ];
  };
in
assert c.hardware.nvidia.open;
assert c.hardware.nvidia.prime.amdgpuBusId == "PCI:101@0:0:0";
assert c.services.xserver.xkb.layout == "it" && c.console.keyMap == "it";
assert c.services.gpu-indicator.integratedGpuName == "AMD";
assert c.services.asusd.enable && !c.services.tlp.enable && !c.services.power-profiles-daemon.enable;
assert c.desktop.niri.enable && c.programs.niri.enable;
assert c.desktop.niri.renderDevice == "/dev/dri/by-path/pci-0000:65:00.0-render";
assert c.desktop.niri.integratedGpuName == "AMD" && !c.desktop.niri.windowsGpuInclude;
assert c.home-manager.users.lexyo.niri-replacements.charging.backend == "command";
assert c.home-manager.users.lexyo.niri-replacements.charging.command == [ "rog-open" ];
assert !c.security.pam.services.swaylock.allowNullPassword && !c.security.pam.services.swaylock.howdy.enable;
assert !c.networking.nat.enable;
assert c.systemd.services.asus-keyboard-native.before == [ "asusd.service" ];
assert c.home-manager.users.lexyo.systemd.user.services.rog-control-center.Service.BusName == "xyz.ljones.rogcc";
assert c.home-manager.users.lexyo.dconf.settings."org/gnome/settings-daemon/plugins/media-keys/custom-keybindings/asus-aura".binding == "XF86Launch4";
assert c.home-manager.users.lexyo.dconf.settings."org/gnome/settings-daemon/plugins/media-keys/custom-keybindings/asus-armoury".binding == "XF86Launch3";
assert h.services.howdy.enable;
assert h.services.howdy.settings.video.device_path == "/dev/v4l/by-path/test-asus-ir";
assert !h.security.pam.howdy.enable && !h.security.pam.services.su.howdy.enable;
assert h.security.pam.services.login.howdy.control == "sufficient";
assert h.security.pam.services.sudo.howdy.control == "sufficient";
assert h.security.pam.services.login.rules.auth.howdy.order < h.security.pam.services.login.rules.auth.unix-early.order;
assert h.security.pam.services.sudo.rules.auth.howdy.order < h.security.pam.services.sudo.rules.auth.unix.order;
builtins.deepSeq c.system.build.toplevel.drvPath (pkgs.runCommand "asus-fa608up-profile-check" { } ''
  ${pkgs.python3}/bin/python3 -B -m unittest discover -s ${source} -p 'test_*.py' -v
  touch $out
'')

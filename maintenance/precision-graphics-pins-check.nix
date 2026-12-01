# Evaluate actual host package identities; no graphical session or GPU needed.
{ self, inputs, pkgs }:
let
  lib = pkgs.lib;
  precision = self.nixosConfigurations.precision;
  asus = self.nixosConfigurations.asus-fa608up;
  p = precision.pkgs;
  a = asus.pkgs;
  june = import ./precision-graphics-pkgs.nix {
    inherit inputs;
    system = p.stdenv.hostPlatform.system;
  };
  baselineRevision = "a0374025a863d007d98e3297f6aa46cc3141c2f0";
  expectedMutter = import ./mutter-lifecycle-candidate.nix { pkgs = june; };
  cleanupNiri = import ./niri-gpu-cleanup-candidate.nix { pkgs = june; };
  expectedNiri = import ./egl-worker-niri.nix { pkgs = june; base = cleanupNiri; };
  expectedSatellite = import ./xwayland-satellite-candidate.nix { pkgs = june; };
  expectedShell = june.gnome-shell.override { mutter = expectedMutter; };
  same = left: right: left.drvPath == right.drvPath;
  shellUsesMutter = packages:
    lib.any (dep: lib.isDerivation dep && same dep packages.mutter)
      packages.gnome-shell.buildInputs;
  # Inspect the Shell/Mutter edge only. The validator does not build these
  # historical system outputs or run their experiments.
  variants = {
    precision-base = self.nixosConfigurations.precision-base;
    hdmi = self.nixosConfigurations.precision-base.extendModules {
      modules = [ ./hdmi-session-test-module.nix ];
    };
    scanout = self.nixosConfigurations.precision-base.extendModules {
      modules = [ ./scanout-session-candidate-module.nix ];
    };
    scanout-cpu = self.nixosConfigurations.precision-base.extendModules {
      modules = [ ./scanout-cpu-session-candidate-module.nix ];
    };
    lifecycle = self.nixosConfigurations.precision-base.extendModules {
      modules = [ ./lifecycle-session-candidate-module.nix ];
    };
  };
  assertions = [
    {
      assertion = (inputs.nixpkgs-precision.rev or "") == baselineRevision;
      message = "The graphics-only input must retain the exact reviewed June revision.";
    }
    {
      assertion = (inputs.nixpkgs.rev or "") != baselineRevision;
      message = "The main nixpkgs input is still June. Update main nixpkgs and Home Manager, then rerun; the graphics input remains fixed.";
    }
    {
      assertion = !(inputs ? home-manager-precision);
      message = "The obsolete whole-host Home Manager pin must be removed from flake.nix and reconciled with nix flake lock.";
    }
    {
      assertion = toString p.path == toString inputs.nixpkgs.outPath
        && precision.config.system.nixos.revision == inputs.nixpkgs.rev;
      message = "Precision's NixOS modules and default packages must use the current main input.";
    }
    {
      assertion = same p.systemd pkgs.systemd && same p.glibc pkgs.glibc;
      message = "Ordinary Precision system services and libc must come from the main package set.";
    }
    {
      # NixOS may legitimately override build flags and kernel patches. Compare
      # the default kernel source/release instead of requiring an identical drv.
      assertion = precision.config.boot.kernelPackages.kernel.version == pkgs.linuxPackages.kernel.version
        && toString precision.config.boot.kernelPackages.kernel.src == toString pkgs.linuxPackages.kernel.src;
      message = "The inspected Precision configuration must use the main default kernel source/release. Review this check if deliberately selecting a different main-input kernel.";
    }
    {
      assertion = same precision.config.hardware.nvidia.package
        precision.config.boot.kernelPackages.nvidiaPackages.stable;
      message = "Precision's NVIDIA driver must remain coupled to its selected current kernel package set.";
    }
    {
      assertion = same p.niri expectedNiri && p.niri.version == "26.04"
        && (p.niri.precisionGpuCleanupCandidate or "") == "2026-11-28.3"
        && (p.niri.precisionIsolatedOutput or false);
      message = "The daily Precision Niri must be the exact June cleanup plus isolated EGL-worker derivation.";
    }
    {
      assertion = same p.xwayland-satellite expectedSatellite
        && p.xwayland-satellite.version == "0.8.1"
        && (p.xwayland-satellite.precisionGlobalRemovalFix or "")
          == "79aaba68930a674540f7deac8a5dd6106cf15dd7";
      message = "Precision's Xwayland Satellite must retain the reviewed global-removal backport.";
    }
    {
      assertion = same p.mutter expectedMutter && same p.gnome-shell expectedShell
        && shellUsesMutter p;
      message = "The matched June GNOME Shell must link the exact patched Mutter selected by the Windows controller.";
    }
    {
      assertion = same precision.config.programs.niri.package p.niri
        && precision.config.services.precision-windows.useHostCompositorBaseline
        && precision.config.services.precision-windows.niriGamingEnabled;
      message = "The desktop Niri and controller must retain their common package owner and existing guarded handoff configuration.";
    }
    {
      assertion = lib.versions.majorMinor p.glibc.version
        == lib.versions.majorMinor june.glibc.version;
      message = "The current host and June graphics closures cross a glibc release boundary. Review external graphics-driver loading before upgrading.";
    }
    {
      assertion = lib.all (name: same a.${name} pkgs.${name})
        [ "niri" "xwayland-satellite" "mutter" "gnome-shell" ];
      message = "The Precision graphics overlay must not affect the ASUS packages.";
    }
    {
      assertion = lib.all (host: shellUsesMutter host.pkgs) (lib.attrValues variants);
      message = "A retained Precision candidate's GNOME Shell does not use its own final Mutter.";
    }
  ];
  failed = builtins.filter (item: !item.assertion) assertions;
  checked = value:
    assert lib.assertMsg (failed == [])
      ("Precision package-pin validation failed:\n"
        + lib.concatMapStringsSep "\n" (item: "- " + item.message) failed);
    value;
  packageInfo = package: {
    version = package.version or "unknown";
    outPath = package.outPath;
    drvPath = package.drvPath;
  };
  hostInfo = host: {
    hostName = host.config.networking.hostName;
    nixosVersion = host.config.system.nixos.version;
    nixpkgsRevision = host.config.system.nixos.revision;
    packages = lib.genAttrs [ "niri" "xwayland-satellite" "mutter" "gnome-shell"
      "glibc" "systemd" ] (name: packageInfo host.pkgs.${name});
    kernel = packageInfo host.config.boot.kernelPackages.kernel;
    nvidia = packageInfo host.config.hardware.nvidia.package;
  };
  report = checked {
    schemaVersion = 1;
    policy = "main-system-with-four-june-graphics-packages";
    inputs = {
      nixpkgs = inputs.nixpkgs.rev;
      home-manager = inputs.home-manager.rev;
      nixpkgs-precision = inputs.nixpkgs-precision.rev;
      nixpkgs-unstable = inputs.nixpkgs-unstable.rev;
    };
    explicitPins = [ "niri" "xwayland-satellite" "mutter" "gnome-shell" ];
    precision = hostInfo precision;
    asus = hostInfo asus;
    assertionCount = builtins.length assertions;
    assertionsPassed = true;
    candidateShellMutterWiring = lib.mapAttrs (_name: host: shellUsesMutter host.pkgs) variants;
    runtimeQualification = "Required on the Precision after a fresh boot/login; this report is evaluation only.";
  };
in {
  inherit report;
  check = checked (pkgs.writeText "precision-graphics-pins-check.json"
    (builtins.unsafeDiscardStringContext (builtins.toJSON report)));
}

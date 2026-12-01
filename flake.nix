{
  description = "NixOS configuration";

  inputs = {
    nixpkgs.url = "github:nixos/nixpkgs/nixos-26.05";

    # Packages only: the four Precision graphics packages and their own
    # dependencies use June. All hosts' NixOS/Home Manager use main inputs.
    nixpkgs-precision.url = "github:nixos/nixpkgs/a0374025a863d007d98e3297f6aa46cc3141c2f0";

    nixpkgs-unstable.url = "github:nixos/nixpkgs/nixos-unstable";

    mdatp = {
      url = "github:epetousis/nix-mdatp";
      inputs.nixpkgs.follows = "nixpkgs";
    };

    home-manager = {
      url = "github:nix-community/home-manager/release-26.05";
      inputs.nixpkgs.follows = "nixpkgs";
    };

    nix-vscode-extensions = {
      url = "github:nix-community/nix-vscode-extensions";
    };

    nixos-hardware = {
      url = "github:NixOS/nixos-hardware";
      inputs.nixpkgs.follows = "nixpkgs";
    };
  };

  outputs = {
    self,
    nixpkgs,
    nixpkgs-unstable,
    home-manager,
    nix-vscode-extensions,
    ...
  }@inputs:
    let
      system = "x86_64-linux";

      pkgs = import nixpkgs {
        inherit system;
        config.allowUnfree = true;
      };

      # Only standalone historical compositor recipes use this whole set.
      precisionPkgs = import ./maintenance/precision-graphics-pkgs.nix {
        inherit inputs system;
      };
      precisionPins = import ./maintenance/precision-graphics-pins-check.nix {
        inherit self inputs pkgs;
      };

      pkgsUnstable = import nixpkgs-unstable {
        inherit system;
        config.allowUnfree = true;
      };

      # Makes inputs and unstable packages available to the modules.
      specialArgs = {
        inherit inputs pkgsUnstable;
      };
    in
    {
      precisionPackagePinsReport = precisionPins.report;
      checks.${system} = {
        precision-graphics-pins = precisionPins.check;
        niri-asus = import ./modules/desktop/niri/check.nix {
          configuration = self.nixosConfigurations.asus-fa608up;
          inherit pkgs;
          lib = nixpkgs.lib;
        };
        niri-precision = import ./modules/desktop/niri/check.nix {
          configuration = self.nixosConfigurations.precision;
          inherit pkgs;
          lib = nixpkgs.lib;
        };
        niri-msi = import ./modules/desktop/niri/check.nix {
          configuration = self.nixosConfigurations.msi-laptop;
          inherit pkgs;
          lib = nixpkgs.lib;
        };
        niri-vivobook = import ./modules/desktop/niri/check.nix {
          configuration = self.nixosConfigurations.nixos;
          inherit pkgs;
          lib = nixpkgs.lib;
        };
        asus-fa608up = import ./hosts/asus-fa608up/check.nix {
          configuration = self.nixosConfigurations.asus-fa608up;
          inherit pkgs;
          lib = nixpkgs.lib;
        };
        precision-mutter-lifecycle = self.packages.${system}.precision-mutter-lifecycle-vm-test;
        precision-gpu-indicator = pkgs.callPackage ./modules/precision-gpu-indicator/package.nix {};
        precision-windows-safety = let
          source = nixpkgs.lib.cleanSourceWith {
            src = ./modules/precision-windows;
            filter = path: type:
              nixpkgs.lib.cleanSourceFilter path type
              && baseNameOf path != "__pycache__"
              && !(nixpkgs.lib.hasSuffix ".pyc" path);
          };
        in pkgs.runCommand "precision-windows-safety-tests" {} ''
          ${pkgs.python3}/bin/python3 -B -m unittest discover -s ${source}/tests -p 'test_*.py'
          ${pkgs.gjs}/bin/gjs -m ${source}/tests/test_display_guard.js
          touch $out
        '';
      };

      packages.${system} = {
        precision-gaming-lifecycle-candidate =
          (self.nixosConfigurations.precision-base.extendModules {
            modules = [ ./maintenance/lifecycle-session-candidate-module.nix
              { services.precision-windows.gamingEnabled = true; } ];
          }).config.system.build.toplevel;
        precision-lifecycle-session-candidate =
          (self.nixosConfigurations.precision-base.extendModules {
            modules = [ ./maintenance/lifecycle-session-candidate-module.nix ];
          }).config.system.build.toplevel;
        precision-mutter-cpu-vm-test =
          import ./maintenance/mutter-lifecycle-vm-test.nix {
            inherit pkgs;
            gnomeShell = precisionPkgs.gnome-shell;
            mutter = self.packages.${system}.precision-mutter-scanout-cpu-candidate;
          };
        precision-mutter-lifecycle-vm-test =
          import ./maintenance/mutter-lifecycle-vm-test.nix {
            inherit pkgs;
            gnomeShell = precisionPkgs.gnome-shell;
            mutter = self.packages.${system}.precision-mutter-lifecycle-candidate;
          };
        precision-mutter-lifecycle-candidate =
          import ./maintenance/mutter-lifecycle-candidate.nix { pkgs = precisionPkgs; };
        precision-scanout-cpu-session-candidate =
          (self.nixosConfigurations.precision-base.extendModules {
            modules = [ ./maintenance/scanout-cpu-session-candidate-module.nix ];
          }).config.system.build.toplevel;
        precision-mutter-scanout-cpu-candidate =
          import ./maintenance/mutter-scanout-cpu-candidate.nix { pkgs = precisionPkgs; };
        precision-mutter-scanout-candidate =
          import ./maintenance/mutter-scanout-candidate.nix { pkgs = precisionPkgs; };
        precision-scanout-session-candidate =
          (self.nixosConfigurations.precision-base.extendModules {
            modules = [ ./maintenance/scanout-session-candidate-module.nix ];
          }).config.system.build.toplevel;

        # Historical native-renderer tests stay on the pre-worker baseline.
        precision-hdmi-session-test =
          (self.nixosConfigurations.precision-base.extendModules {
            modules = [ ./maintenance/hdmi-session-test-module.nix ];
          }).config.system.build.toplevel;
      };

      nixosConfigurations = {
        # Daily desktop: the tested isolated EGL worker, including its matching
        # Windows controller, is part of the default system and boot entry.
        precision = self.nixosConfigurations.precision-base.extendModules {
          modules = [ ./maintenance/egl-worker-host.nix ];
        };

        # Retain the old explicit worker target for existing commands/boot
        # workflows. Start from the base so the worker overlay is applied once.
        precision-egl-worker = self.nixosConfigurations.precision-base.extendModules {
          modules = [
            { specialisation.egl-worker.configuration = import ./maintenance/egl-worker-host.nix; }
          ];
        };
        precision-egl595 = self.nixosConfigurations.precision-base.extendModules {
          modules = [
            { specialisation.egl595.configuration = import ./maintenance/egl-driver-trial.nix "595.99.02"; }
          ];
        };
        precision-egl620 = self.nixosConfigurations.precision-base.extendModules {
          modules = [
            { specialisation.egl620.configuration = import ./maintenance/egl-driver-trial.nix "620.73.04"; }
          ];
        };
        asus-fa608up = nixpkgs.lib.nixosSystem {
          inherit specialArgs;
          modules = [
            ./hosts/asus-fa608up
            inputs.mdatp.nixosModules.mdatp
            { services.mdatp.enable = true; }
            home-manager.nixosModules.home-manager
            {
              nixpkgs.overlays = [ nix-vscode-extensions.overlays.default ];
              home-manager = {
                backupFileExtension = "hm-bak";
                extraSpecialArgs = specialArgs;
                useGlobalPkgs = true;
                useUserPackages = true;
                users.lexyo.imports = [ ./home/home.nix ];
              };
            }
          ];
        };

        nixos = nixpkgs.lib.nixosSystem {
          inherit specialArgs;

          modules = [
            ./configuration.nix
            ./hardware-vivobook.nix
            ./modules/wps-fonts.nix
            ./vivobook-battery-optimizations.nix
            ./hosts/nixos/niri.nix

            home-manager.nixosModules.home-manager
            {
              nixpkgs.overlays = [
                nix-vscode-extensions.overlays.default
              ];

              home-manager = {
                backupFileExtension = "hm-bak";
                extraSpecialArgs = specialArgs;
                useGlobalPkgs = true;
                useUserPackages = true;

                users.lexyo = {
                  imports = [ ./home/home.nix ];
                };
              };
            }
          ];
        };

        msi-laptop = nixpkgs.lib.nixosSystem {
          inherit specialArgs;

          modules = [
            ./configuration.nix
            ./hardware-msi.nix
            ./modules/wps-fonts.nix
            ./msi-specific.nix
            ./hosts/msi-laptop/niri.nix

            home-manager.nixosModules.home-manager
            {
              nixpkgs.overlays = [
                nix-vscode-extensions.overlays.default
              ];

              home-manager = {
                backupFileExtension = "hm-bak";
                extraSpecialArgs = specialArgs;
                useGlobalPkgs = true;
                useUserPackages = true;

                users.lexyo = {
                  imports = [ ./home/home.nix ];
                };
              };
            }
          ];
        };

        # Previous ordinary desktop, retained as an explicit recovery target
        # and the shared hardware/application base for all Precision variants.
        precision-base = nixpkgs.lib.nixosSystem {
          inherit specialArgs;

          modules = [
            ./configuration.nix
            ./hardware-configuration.nix
            {
              boot.initrd.luks.devices.data = {
                device = "/dev/disk/by-partuuid/e2b46e38-c51c-4e6e-82bf-554565b65bd5";
                crypttabExtraOpts = [ "tpm2-device=auto" "nofail" ];
              };
              fileSystems."/mnt/data" = {
                device = "/dev/mapper/data";
                fsType = "ext4";
                options = [ "nofail" ];
              };
            }
            ./modules/precision-graphics-pins.nix
            ./precision-nvidia.nix
            ./precision-camera.nix
            ./precision-windows.nix
            ./modules/precision-niri

            home-manager.nixosModules.home-manager
            {
              nixpkgs.overlays = [
                nix-vscode-extensions.overlays.default
              ];

              home-manager = {
                backupFileExtension = "hm-bak";
                extraSpecialArgs = specialArgs;
                useGlobalPkgs = true;
                useUserPackages = true;

                users.lexyo = {
                  imports = [ ./home/home.nix ];
                };
              };
            }
          ];
        };
      };
    };
}

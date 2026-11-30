{ repo ? "/etc/nixos" }:
let
  flake = builtins.getFlake ("path:" + repo);
  host = flake.nixosConfigurations.precision;
  homeConfig = host.config.home-manager.users.lexyo;
  pkgs = host.pkgs;
  profile = paths: pkgs.buildEnv {
    name = "vscode-vscodium-priority-check";
    inherit paths;
    # Match Home Manager's normal collision checking; do not suppress errors.
    ignoreCollisions = false;
  };
in {
  fixed = profile [
    homeConfig.programs.vscode.package
    homeConfig.programs.vscodium.package
  ];

  # Negative control: the same actual packages at their original equal priority
  # must reproduce the reported resource collision after they are available.
  unprioritised = profile [ pkgs.vscode pkgs.vscodium ];
}

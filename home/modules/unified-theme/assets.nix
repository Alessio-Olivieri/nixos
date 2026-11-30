{ pkgs }:
let
  palettes = pkgs.writeText "unified-catppuccin-palettes.json"
    (builtins.toJSON (import ./palettes.nix));
in pkgs.runCommand "unified-catppuccin-assets" { nativeBuildInputs = [ pkgs.python3 ]; } ''
  python3 ${./generate.py} --palettes ${palettes} \
    --starship ${../submodules/starship.toml} --output "$out"
''

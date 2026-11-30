{ pkgs }:
let
  palettes = pkgs.writeText "vscode-catppuccin-palettes.json"
    (builtins.toJSON (import ./palettes.nix));
in pkgs.vscode-extensions.catppuccin.catppuccin-vsc.overrideAttrs (old: {
  nativeBuildInputs = (old.nativeBuildInputs or [ ]) ++ [ pkgs.python3 ];
  postInstall = (old.postInstall or "") + ''
    # Catppuccin's extension cannot regenerate files inside the immutable store.
    # Change only its shipped UI accent at build time; token syntax colors stay.
    python3 ${./vscode-accent.py} "$out/share/vscode/extensions" ${palettes}
  '';
})

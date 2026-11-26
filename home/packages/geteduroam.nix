{ geteduroam }:

geteduroam.overrideAttrs (old: {
  # Keep the upstream CLI available as a fallback for the GUI.
  # Version 0.16 already includes the login-page logo fix from upstream PR #105.
  subPackages = (old.subPackages or []) ++ [ "cmd/geteduroam-cli" ];
})

# Compatibility import for the old optional module. The common home imports the
# same module directly; Nix deduplicates it. No geolocation or second schedule.
{ ... }: {
  imports = [ ../unified-theme.nix ];
}

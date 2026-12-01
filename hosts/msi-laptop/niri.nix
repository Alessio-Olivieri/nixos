# Desktop adapter only; msi-specific.nix retains its driver and GPU policy.
{ ... }: {
  imports = [ ../../modules/desktop/niri ];
  desktop.niri = {
    enable = true;
    customConfigDirectory = ./niri;
    integratedGpuName = "Intel";
    renderDevice = "/dev/dri/by-path/pci-0000:00:02.0-render";
  };
}

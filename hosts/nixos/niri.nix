# VivoBook desktop adapter. Let Niri discover the GPU from this host's hardware.
{ ... }: {
  imports = [ ../../modules/desktop/niri ];
  desktop.niri = {
    enable = true;
    customConfigDirectory = ./niri;
    integratedGpuName = "AMD";
  };
}

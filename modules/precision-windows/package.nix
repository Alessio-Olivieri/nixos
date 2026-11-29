{ lib, pkgs, lookingGlass ? import ./looking-glass.nix { inherit pkgs; }, gamingEnabled ? false, niriGamingEnabled ? false, requiredMutter ? null, requiredNiri ? null, requiredNiriConfig ? null }:
let
  python = pkgs.python3.withPackages (ps: [ ps.dbus-python ]);
  cudaProbe = pkgs.writeScriptBin "precision-cuda-probe" ("#!${pkgs.python3}/bin/python3 -I\n" + lib.removePrefix "#!/usr/bin/env python3\n" (builtins.readFile ./cuda_probe.py));
  isolated = pkgs.niri.precisionIsolatedOutput or false;
  isolatedController = pkgs.runCommand "precision-isolated-controller-src" { nativeBuildInputs = [ pkgs.patch ]; } ''
    mkdir -p "$out/tests"
    cd "$out"
    cp ${./controller.py} controller.py
    cp ${./qualification.py} qualification.py
    cp ${./tests/test_controller.py} tests/test_controller.py
    cp ${./tests/test_qualification.py} tests/test_qualification.py
    cp ${./looking-glass-client.ini} looking-glass-client.ini
    patch -p1 --fuzz=0 < ${../../maintenance/egl-preflight-pause.patch}
    ${pkgs.python3}/bin/python3 -B ${../../maintenance/egl-restore-tests/test_worker_pause.py} \
      --source "$out" --with-upstream
  '';
  controllerFile = if isolated then "${isolatedController}/controller.py" else ./controller.py;
  qualificationFile = if isolated then "${isolatedController}/qualification.py" else ./qualification.py;
  niriHost = if !(pkgs.niri.precisionIsolatedOutput or false) then ./niri_host.py else
    pkgs.runCommand "precision-isolated-niri-host.py" { nativeBuildInputs = [ pkgs.patch ]; } ''
      mkdir -p modules/precision-windows/tests
      cp ${./niri_host.py} modules/precision-windows/niri_host.py
      cp ${./compositor_guard.py} modules/precision-windows/compositor_guard.py
      cp ${./tests/test_niri_host.py} modules/precision-windows/tests/test_niri_host.py
      patch -d modules/precision-windows -p1 --fuzz=0 < ${../../maintenance/egl-restore-ack.patch}
      ${pkgs.python3}/bin/python3 -B ${../../maintenance/egl-restore-tests/test_restore_ack.py} \
        --helper modules/precision-windows/niri_host.py
      cp modules/precision-windows/niri_host.py "$out"
    '';
  hostDisplay = pkgs.runCommand "precision-host-display" {} ''
    mkdir -p $out/bin $out/lib/tests
    cp ${./host-display-bridge.js} $out/lib/host-display-bridge.js
    cp ${./display-guard.js} $out/lib/display-guard.js
    cp ${niriHost} $out/lib/niri_host.py
    cp ${./compositor_guard.py} $out/lib/compositor_guard.py
    cp ${./tests/test_display_guard.js} $out/lib/tests/test_display_guard.js
    ${pkgs.gjs}/bin/gjs -m $out/lib/tests/test_display_guard.js
    substituteInPlace $out/lib/niri_host.py \
      --replace-fail '@niri@' '${requiredNiri}' \
      --replace-fail '@niri_config@' '${if requiredNiriConfig == null then "" else requiredNiriConfig}' \
      --replace-fail '@systemctl@' '${pkgs.systemd}/bin/systemctl'
    ${lib.optionalString (requiredNiri != null && requiredNiriConfig != null) ''
      cp ${./tests/niri_config_check.py} $out/lib/tests/niri_config_check.py
      ${pkgs.python3}/bin/python3 -B $out/lib/tests/niri_config_check.py \
        --helper $out/lib/niri_host.py
    ''}
    cp ${./host_display.py} $out/bin/precision-host-display
    substituteInPlace $out/bin/precision-host-display \
      --replace-fail '#!/usr/bin/env python3' '#!${pkgs.python3}/bin/python3 -I' \
      --replace-fail '@gjs@' '${pkgs.gjs}/bin/gjs' \
      --replace-fail '@bridge@' "$out/lib/host-display-bridge.js" \
      --replace-fail '@niri_host@' "$out/lib/niri_host.py"
    chmod +x $out/bin/precision-host-display
  '';
  cfg = pkgs.writeText "precision-windows-config.json" (builtins.toJSON {
    # Fail closed until the compositor's complete GPU-return path is validated.
    gaming_enabled = gamingEnabled;
    niri_gaming_enabled = niriGamingEnabled;
    required_mutter = requiredMutter;
    required_niri = requiredNiri;
    required_niri_config = requiredNiriConfig;
    systemctl = "${pkgs.systemd}/bin/systemctl";
    qemu = "${pkgs.qemu}/bin/qemu-system-x86_64";
    swtpm = "${pkgs.swtpm}/bin/swtpm";
    # Same QEMU firmware package as the existing Quickemu installation.
    firmware = "${pkgs.qemu}/share/qemu/edk2-x86_64-code.fd";
    viewer = "${pkgs.virt-viewer}/bin/remote-viewer";
    chooser = "${pkgs.zenity}/bin/zenity";
    looking_glass = "${lookingGlass}/bin/looking-glass-client";
    notify = "${pkgs.libnotify}/bin/notify-send";
    modprobe = "${pkgs.kmod}/bin/modprobe";
    udevadm = "${pkgs.systemd}/bin/udevadm";
    cuda_probe = "${cudaProbe}/bin/precision-cuda-probe";
    controller = "/run/current-system/sw/bin/precision-windows";
    gpu_helper = "/run/current-system/sw/bin/precision-windows-gpu";
    host_display = "${hostDisplay}/bin/precision-host-display";
    guest_display_installer = "${./guest/install-display.ps1}";
  });
in pkgs.runCommand "precision-windows-1.0" { passthru = { inherit cudaProbe; }; } ''
  mkdir -p $out/bin $out/lib
  cp ${controllerFile} $out/bin/precision-windows
  cp ${./gpu.py} $out/bin/precision-windows-gpu
  cp ${./guest_sync.py} $out/bin/precision-windows-guest-sync
  cp ${./guest/qga-runner.py} $out/lib/qga-runner.py
  cp ${../precision-gpu-indicator/collector.py} $out/lib/collector.py
  cp ${./compositor_guard.py} $out/lib/compositor_guard.py
  cp ${./sleep_guard.py} $out/lib/sleep_guard.py
  cp ${qualificationFile} $out/lib/qualification.py
  for script in $out/bin/*; do
    substituteInPlace "$script" \
      --replace-fail '#!/usr/bin/env python3' '#!${python}/bin/python3 -I' \
      --replace-fail '@config@' '${cfg}' \
      --replace-fail '@lib@' "$out/lib"
    chmod +x "$script"
  done
  ln -s ${cudaProbe}/bin/precision-cuda-probe $out/bin/precision-cuda-probe
''

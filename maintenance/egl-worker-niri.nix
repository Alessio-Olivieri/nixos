{ pkgs, base }:
assert base.precisionGpuCleanupCandidate == "2026-11-28.3";
let
  worker = pkgs.runCommand "precision-egl-output-worker" {} ''
    mkdir -p "$out/libexec" "$out/bin"
    cp ${./egl-output-worker}/*.py "$out/libexec/"
    cd "$out/libexec"
    substituteInPlace worker.py --replace-fail '#!/usr/bin/env python3' '#!${pkgs.python3}/bin/python3'
    substituteInPlace gpu.py \
      --replace-fail '@egl@' '${pkgs.libglvnd}/lib/libEGL.so.1' \
      --replace-fail '@gbm@' '${pkgs.libgbm}/lib/libgbm.so.1'
    ${pkgs.python3}/bin/python3 -B -m unittest discover -p 'test_*.py'
    cat > "$out/bin/precision-egl-output-worker" <<EOF
    #!${pkgs.runtimeShell}
    exec ${pkgs.python3}/bin/python3 -I -B -c 'import sys; sys.path.insert(0,"$out/libexec"); import runpy; runpy.run_module("worker",run_name="__main__")' "\$@"
    EOF
    chmod +x "$out/bin/precision-egl-output-worker"
  '';
in base.overrideAttrs (old: {
  patches = old.patches ++ [ ./egl-worker-niri.patch ];
  postPatch = old.postPatch + ''
    cp ${./egl-worker-bridge.rs} src/backend/worker_bridge.rs
  '';
  env = old.env // {
    NIRI_BUILD_COMMIT = "precision-egl-worker-1";
    PRECISION_OUTPUT_WORKER = "${worker}/bin/precision-egl-output-worker";
  };
  cargoDeps = pkgs.runCommand "precision-egl-worker-vendor" {
    nativeBuildInputs = [ pkgs.patch pkgs.python3 ];
  } ''
    mkdir "$out"
    cp -rs ${old.cargoDeps}/. "$out/"
    find "$out" -type d -exec chmod u+w {} +
    cd "$out/source-git-0/smithay-0.7.0"
    # Replace only the files touched by the reviewed patch. Others remain
    # symlinks to the locked, cleanup-patched vendor derivation.
    for file in src/backend/drm/{compositor/{mod,frame_result},exporter/gbm}.rs .cargo-checksum.json; do
      cp --remove-destination "${old.cargoDeps}/source-git-0/smithay-0.7.0/$file" "$file"
      chmod u+w "$file"
    done
    patch -p1 --fuzz=0 < ${./egl-worker-smithay.patch}
    python3 - <<'PY'
    import hashlib, json, pathlib
    path = pathlib.Path(".cargo-checksum.json")
    data = json.loads(path.read_text())
    for name in data["files"]:
        data["files"][name] = hashlib.sha256(pathlib.Path(name).read_bytes()).hexdigest()
    path.write_text(json.dumps(data, sort_keys=True) + "\n")
    PY
  '';
  passthru = old.passthru // {
    precisionIsolatedOutput = true;
    precisionOutputWorker = worker;
  };
})

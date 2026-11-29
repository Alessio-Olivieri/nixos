{ lib, stdenv, pam, systemd }:
stdenv.mkDerivation {
  pname = "precision-niri-face-broker";
  version = "1";
  src = ./broker;
  buildInputs = [ pam systemd ];
  dontConfigure = true;
  hardeningEnable = [ "bindnow" ];
  doCheck = true;
  buildPhase = ''
    runHook preBuild
    cat > config.h <<'EOF'
    #define FACE_USER "lexyo"
    #define FACE_LOCK_UNIT "niri-trial-lock.service"
    #define FACE_PAM_SERVICE "precision-niri-face"
    #define FACE_DIRECTORY "/run/precision-niri-auth"
    #define FACE_SOCKET FACE_DIRECTORY "/face.sock"
    EOF
    $CC -std=c11 -O2 -fPIE -pie -Wall -Wextra -Werror -I. worker.c -lpam -lsystemd -o precision-niri-face-worker
    $CC -std=c11 -O2 -fPIE -pie -Wall -Wextra -Werror -I. client.c -o precision-niri-face-client
    $CC -std=c11 -O2 -fPIE -pie -Wall -Wextra -Werror -I. tests/test_worker.c -lpam -lsystemd -o test-worker
    $CC -std=c11 -O2 -fPIE -pie -Wall -Wextra -Werror -I. tests/test_protocol.c -o test-protocol
    $CC -std=c11 -O2 -fPIE -pie -Wall -Wextra -Werror -I. tests/test_session.c -lpam -lsystemd -o test-session
    $CC -std=c11 -O2 -fPIE -pie -Wall -Wextra -Werror -I. tests/test_identity.c -o test-identity
    runHook postBuild
  '';
  checkPhase = ''
    runHook preCheck
    ./test-worker
    ./test-protocol
    ./test-session
    ./test-identity
    # The real client cannot be used as a general command or account selector.
    if ./precision-niri-face-client --user=root; then
      echo "face client accepted an argument" >&2
      exit 1
    fi
    if env -i ./precision-niri-face-client; then
      echo "face client accepted a non-PAM invocation" >&2
      exit 1
    fi
    runHook postCheck
  '';
  installPhase = ''
    runHook preInstall
    install -Dm755 precision-niri-face-worker "$out/bin/precision-niri-face-worker"
    install -Dm755 precision-niri-face-client "$out/bin/precision-niri-face-client"
    runHook postInstall
  '';
  meta = {
    description = "Precision-only bounded Howdy authentication broker for unprivileged swaylock";
    platforms = lib.platforms.linux;
    license = lib.licenses.mit;
  };
}

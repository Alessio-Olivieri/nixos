{ config, lib, pkgs, ... }:
let
  cfg = config.services.precision-niri-auth;
  howdyPackage = config.services.howdy.package;
  facePamServices = lib.unique ([ "gdm" "login" "sudo" ] ++ cfg.additionalPamServices);
  broker = pkgs.callPackage ./broker.nix { pam = config.security.pam.package; };
  policyCheck = assert (import ./check.nix { configuration = config; inherit lib; });
    pkgs.runCommand "precision-niri-auth-check" { } ''
      test -x ${broker}/bin/precision-niri-face-worker
      test -x ${broker}/bin/precision-niri-face-client
      touch "$out"
    '';
  beforePassword = service:
    let rules = config.security.pam.services.${service}.rules.auth;
    in (if rules ? unix-early && rules.unix-early.enable
        then rules.unix-early.order
        else rules.unix.order) - 10;
  enrollHelper = pkgs.writeShellScript "precision-howdy-enroll-root" ''
    set -eu
    umask 077
    uid="''${PKEXEC_UID:-}"
    case "$uid" in
      ""|0|*[!0-9]*)
        echo "Enrollment must be started by a non-root local desktop user." >&2
        exit 1
        ;;
    esac
    account="$(${pkgs.glibc.bin}/bin/getent passwd "$uid" | ${pkgs.coreutils}/bin/cut -d: -f1)"
    if [ -z "$account" ] || [ "$account" = root ]; then
      echo "The enrollment account could not be verified." >&2
      exit 1
    fi
    exec ${howdyPackage}/bin/howdy -U "$account" -y add "Precision enrollment"
  '';
  enrollLauncher = pkgs.writeShellApplication {
    name = "precision-howdy-enroll";
    text = ''
      if [ "$#" -ne 0 ]; then
        echo "precision-howdy-enroll does not accept account or Howdy arguments" >&2
        exit 2
      fi
      exec /run/wrappers/bin/pkexec ${enrollHelper}
    '';
  };
in {
  options.services.precision-niri-auth = {
    enableFaceUnlock = lib.mkOption {
      type = lib.types.bool;
      default = config.programs.niri.enable;
      defaultText = lib.literalExpression "config.programs.niri.enable";
      description = ''
        Enable the bounded root Howdy broker for the existing unprivileged Niri
        swaylock unit. Press Enter on the lock screen to start a face attempt;
        a normal password remains available if recognition or the broker fails.
        Camera/recognition and resume behavior still require physical acceptance.
      '';
    };
    additionalPamServices = lib.mkOption {
      type = lib.types.listOf (lib.types.enum [ "polkit-1" "su" ]);
      default = [ ];
      description = ''
        Explicit optional face-before-password services. GDM, login and sudo are
        always configured. The former global Howdy default also affected other
        PAM consumers using required control; that broad policy is intentionally
        not restored. Add a listed service only when face authentication there
        is desired, then include it in the physical authentication checks.
      '';
    };
  };

  config = {
  services.howdy = {
    enable = true;
    control = "sufficient";
    settings = {
      core = {
        no_confirmation = false;
        abort_if_ssh = true;
        abort_if_lid_closed = true;
        workaround = "off";
      };
      video = {
        device_path = "/dev/video2";
        timeout = 2;
      };
      snapshots = {
        save_failed = false;
        save_successful = false;
      };
    };
  };

  # Howdy is deliberately not a global PAM policy. Only the reviewed local
  # login/elevation stacks opt in, while password authentication remains.
  security.pam.howdy.enable = lib.mkForce false;
  security.pam.services = (lib.genAttrs facePamServices (name: {
    allowNullPassword = lib.mkForce false;
    enableGnomeKeyring = lib.mkDefault (builtins.elem name [ "gdm" "login" ]);
    howdy = {
      enable = true;
      control = "sufficient";
    };
    rules.auth.howdy.order = beforePassword name;
  })) // {
    # Pinned swaylock's PAM child is unprivileged and rejects setuid execution.
    # Direct Howdy cannot access the protected models. Use the fixed broker as
    # one sufficient rule, followed by the existing Unix password/deny rules.
    swaylock = {
      allowNullPassword = lib.mkForce false;
      enableGnomeKeyring = true;
      howdy.enable = lib.mkForce false;
      rules.auth.precision-face = lib.mkIf cfg.enableFaceUnlock {
        order = beforePassword "swaylock";
        control = "sufficient";
        modulePath = "${config.security.pam.package}/lib/security/pam_exec.so";
        args = [ "quiet" "${broker}/bin/precision-niri-face-client" ];
      };
    };
  } // lib.optionalAttrs cfg.enableFaceUnlock {
    # The privileged worker can only authenticate the fixed account using face
    # recognition. It cannot prompt for or verify a password, select a service,
    # or grant success through the ordinary password stack.
    precision-niri-face = {
      useDefaultRules = false;
      howdy.enable = false;
      allowNullPassword = false;
      rules = {
        auth.face = {
          order = 10;
          control = "required";
          modulePath = "${howdyPackage}/lib/security/pam_howdy.so";
        };
        account.unix = {
          order = 10;
          control = "required";
          modulePath = "${config.security.pam.package}/lib/security/pam_unix.so";
        };
      };
    };
  };

  systemd.tmpfiles.rules = [
    "d /var/lib/howdy 0700 root root -"
    "d /var/lib/howdy/models 0700 root root -"
  ] ++ lib.optional cfg.enableFaceUnlock "d /run/precision-niri-auth 0755 root root -";

  systemd.sockets.precision-niri-face = lib.mkIf cfg.enableFaceUnlock {
    description = "Precision Niri face authentication socket";
    wantedBy = [ "sockets.target" ];
    socketConfig = {
      ListenStream = "/run/precision-niri-auth/face.sock";
      Accept = true;
      SocketUser = "root";
      SocketGroup = config.users.users.lexyo.group;
      SocketMode = "0660";
      DirectoryMode = "0755";
      RemoveOnStop = true;
      MaxConnections = 1;
      MaxConnectionsPerSource = 1;
      Backlog = 4;
      # A burst should slow attempts temporarily, not permanently fail the socket.
      TriggerLimitIntervalSec = 0;
      PollLimitIntervalSec = "2s";
      PollLimitBurst = 4;
    };
  };

  systemd.services."precision-niri-face@" = lib.mkIf cfg.enableFaceUnlock {
    description = "Bounded Precision Niri face authentication attempt";
    serviceConfig = {
      Type = "exec";
      ExecStart = "${broker}/bin/precision-niri-face-worker";
      StandardInput = "socket";
      StandardOutput = "journal";
      StandardError = "journal";
      User = "root";
      Group = "root";
      WorkingDirectory = "/";
      RuntimeMaxSec = 10;
      TimeoutStopSec = 1;
      KillMode = "control-group";
      NoNewPrivileges = true;
      PrivateTmp = true;
      PrivateNetwork = true;
      ProtectSystem = "strict";
      ProtectHome = true;
      ProtectKernelTunables = true;
      ProtectKernelModules = true;
      ProtectKernelLogs = true;
      ProtectControlGroups = true;
      ProtectClock = true;
      RestrictNamespaces = true;
      RestrictSUIDSGID = true;
      LockPersonality = true;
      CapabilityBoundingSet = [ ];
      RestrictAddressFamilies = [ "AF_UNIX" ];
      DevicePolicy = "closed";
      DeviceAllow = [ "${config.services.howdy.settings.video.device_path} rw" ];
      ReadOnlyPaths = [ "/var/lib/howdy" ];
      UMask = "0077";
      LimitCORE = 0;
      # Howdy starts Python with an empty environment; its pinned Python wrapper
      # sets OMP_NUM_THREADS, but other numeric libraries may create thread pools.
      # Bound their total without pretending service environment reaches them.
      TasksMax = 128;
      MemoryMax = "768M";
    };
  };

  system.build.precisionNiriAuthCheck = policyCheck;
  system.build.precisionNiriFaceBroker = broker;
  system.extraDependencies = [ policyCheck ];

  environment.systemPackages = with pkgs; [
    v4l-utils
    linux-enable-ir-emitter
    swaylock
    enrollLauncher
  ];

  assertions = [
    {
      assertion = config.networking.hostName == "precision7560";
      message = "modules/niri-auth is specific to the Precision 7560 camera and PAM policy.";
    }
    {
      assertion = config.services.howdy.settings.core.workaround == "off";
      message = "Howdy workaround mode is disabled because it is unreliable on NixOS.";
    }
    {
      assertion = config.users.users.lexyo.name == "lexyo"
        && config.users.users.lexyo.isNormalUser
        && config.users.users.lexyo.uid != 0;
      message = "The Precision face broker requires the existing non-root lexyo account; its UID is resolved from the installed account database.";
    }
    {
      assertion = !cfg.enableFaceUnlock || config.programs.niri.enable;
      message = "Precision Niri face unlock requires the configured Niri session and lock unit.";
    }
  ];
  };
}

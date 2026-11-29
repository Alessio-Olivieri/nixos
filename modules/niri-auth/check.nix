{ configuration, lib }:
let
  cfg = configuration.config or configuration;
  pam = cfg.security.pam.services;
  policy = cfg.services.precision-niri-auth;
  allowed = lib.sort builtins.lessThan
    (lib.unique ([ "gdm" "login" "sudo" ] ++ policy.additionalPamServices));
  passwordOrder = name:
    let rules = pam.${name}.rules.auth;
    in if rules ? unix-early && rules.unix-early.enable
       then rules.unix-early.order
       else rules.unix.order;
  enabledHowdy = builtins.filter
    (name: (pam.${name}.howdy.enable or false))
    (builtins.attrNames pam);
  authLines = name: builtins.filter
    (line: lib.hasPrefix "auth " line)
    (lib.splitString "\n" pam.${name}.text);
  authHasNullok = name: builtins.any
    (line: lib.hasInfix "nullok" line)
    (authLines name);
  hasPasswordFallback = name:
    pam.${name}.rules.auth.unix.enable
    && pam.${name}.rules.auth.unix.control == "sufficient"
    && pam.${name}.rules.auth.deny.enable
    && pam.${name}.rules.auth.deny.control == "required"
    && pam.${name}.rules.auth.deny.order > pam.${name}.rules.auth.unix.order;
  enabledAuthRules = name: builtins.filter
    (rule: pam.${name}.rules.auth.${rule}.enable)
    (builtins.attrNames pam.${name}.rules.auth);
  lockUnit = cfg.home-manager.users.lexyo.systemd.user.services.niri-trial-lock.Unit;
in
assert cfg.services.howdy.enable;
assert cfg.services.howdy.settings.video.device_path == "/dev/video2";
assert cfg.services.howdy.settings.core.abort_if_ssh;
assert cfg.services.howdy.settings.core.abort_if_lid_closed;
assert !cfg.security.pam.howdy.enable;
assert enabledHowdy == allowed;
assert lib.all (name:
  pam.${name}.howdy.enable
  && pam.${name}.howdy.control == "sufficient"
  && pam.${name}.rules.auth.howdy.order < passwordOrder name
  && hasPasswordFallback name
  && !pam.${name}.allowNullPassword
  && !(authHasNullok name)) allowed;
assert !pam.swaylock.howdy.enable;
assert !pam.swaylock.allowNullPassword;
assert pam.swaylock.enableGnomeKeyring;
assert !(authHasNullok "swaylock");
assert hasPasswordFallback "swaylock";
assert !(cfg.security.wrappers.swaylock.setuid or false);
assert !policy.enableFaceUnlock || (
  # The broker identifies this exact user unit even when logind omits Desktop.
  # Keep its existence and lifetime tied to the configured Niri compositor.
  lib.all (dependency: builtins.elem "niri.service" (lockUnit.${dependency} or [ ]))
    [ "After" "BindsTo" "Requisite" "PartOf" ]
  && pam.swaylock.rules.auth.precision-face.enable
  && pam.swaylock.rules.auth.precision-face.control == "sufficient"
  && pam.swaylock.rules.auth.precision-face.order < passwordOrder "swaylock"
  && lib.hasSuffix "/lib/security/pam_exec.so" pam.swaylock.rules.auth.precision-face.modulePath
  && !(builtins.elem "expose_authtok" pam.swaylock.rules.auth.precision-face.args)
  && enabledAuthRules "precision-niri-face" == [ "face" ]
  && !pam.precision-niri-face.useDefaultRules
  && pam.precision-niri-face.rules.auth.face.control == "required"
  && lib.hasSuffix "/lib/security/pam_howdy.so" pam.precision-niri-face.rules.auth.face.modulePath
  && pam.precision-niri-face.rules.account.unix.enable
  && pam.precision-niri-face.rules.account.unix.control == "required"
  && cfg.systemd.sockets.precision-niri-face.socketConfig.Accept
  && cfg.systemd.sockets.precision-niri-face.socketConfig.SocketUser == "root"
  && cfg.systemd.sockets.precision-niri-face.socketConfig.SocketMode == "0660"
  && cfg.systemd.sockets.precision-niri-face.socketConfig.MaxConnections == 1
  && cfg.systemd.sockets.precision-niri-face.socketConfig.TriggerLimitIntervalSec == 0
  && cfg.systemd.sockets.precision-niri-face.socketConfig.PollLimitBurst == 4
  && cfg.systemd.services."precision-niri-face@".serviceConfig.User == "root"
  && cfg.systemd.services."precision-niri-face@".serviceConfig.NoNewPrivileges
  && cfg.systemd.services."precision-niri-face@".serviceConfig.RuntimeMaxSec == 10
  && cfg.systemd.services."precision-niri-face@".serviceConfig.KillMode == "control-group"
  && cfg.systemd.services."precision-niri-face@".serviceConfig.TasksMax == 128
);
assert builtins.elem "d /var/lib/howdy 0700 root root -" cfg.systemd.tmpfiles.rules;
assert builtins.elem "d /var/lib/howdy/models 0700 root root -" cfg.systemd.tmpfiles.rules;
true

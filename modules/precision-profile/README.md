# Dell Precision profile key

The Precision configuration binds the GNOME `F9` keysym to cycle the supported
Dell firmware profiles: Quiet → Balanced → Performance → Quiet. If the firmware
is currently in Cool mode, the next press selects Quiet. The native GNOME popup
also reports profile changes made by other tools, including Cool.

Fn is handled by the keyboard firmware. Fn+F9 may produce the same F9 event as
F9 alone, depending on Fn-lock; the physical key combination needs verification.
The shortcut applies throughout the GNOME session, including external keyboards.

The helper uses only `/sys/firmware/acpi/platform_profile`; it does not manipulate
individual fans. An active local lexyo session may run this fixed helper through
Polkit. It accepts no arguments and serializes overlapping requests.

TLP, throttled, battery charge thresholds, and NVIDIA runtime power management
retain their existing policies. Performance selects the Dell firmware profile;
it does not remove battery CPU limits or override throttled power limits.
The selected profile is not persisted; reboot or another power manager may reset it.

Apply from the checkout, including newly created files:

```sh
sudo nixos-rebuild switch --flake path:/etc/nixos#precision
```

Log out and back in to load the GNOME extension, then press Fn+F9 and check:

```sh
cat /sys/firmware/acpi/platform_profile
```

`precision-profile-next` runs the same action from a terminal. The popup checks
one sysfs attribute once per second, without showing an initial popup at login.

Validation: Nix configuration evaluation and assertions, helper builds including
ShellCheck, JavaScript syntax, and helper cycling/error cases against temporary
files. Activation, physical key delivery, firmware writes, and visible popup
behavior require testing on the host.

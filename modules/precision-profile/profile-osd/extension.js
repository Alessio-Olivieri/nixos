import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import {Extension} from 'resource:///org/gnome/shell/extensions/extension.js';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';

const PROFILES = {
    quiet: ['Quiet', 'power-profile-power-saver-symbolic'],
    balanced: ['Balanced', 'power-profile-balanced-symbolic'],
    performance: ['Performance', 'power-profile-performance-symbolic'],
    cool: ['Cool', 'weather-clear-symbolic'],
};

export default class PrecisionProfileOsd extends Extension {
    enable() {
        this._file = Gio.File.new_for_path('/sys/firmware/acpi/platform_profile');
        this._lastProfile = this._readProfile();
        // sysfs attributes do not reliably emit ordinary file-change events.
        // Read only this tiny attribute; no GPU queries or firmware probes.
        this._timer = GLib.timeout_add_seconds(GLib.PRIORITY_DEFAULT, 1, () => {
            const profile = this._readProfile();
            if (profile && profile !== this._lastProfile) {
                this._lastProfile = profile;
                const [label, icon] = PROFILES[profile];
                Main.osdWindowManager.showAll(
                    new Gio.ThemedIcon({name: icon}),
                    `Fan / power: ${label}`, null, -1);
            }
            return GLib.SOURCE_CONTINUE;
        });
    }

    _readProfile() {
        try {
            const [ok, contents] = this._file.load_contents(null);
            const profile = ok ? new TextDecoder().decode(contents).trim() : null;
            return Object.hasOwn(PROFILES, profile) ? profile : null;
        } catch {
            return null;
        }
    }

    disable() {
        if (this._timer)
            GLib.source_remove(this._timer);
        this._timer = 0;
        this._file = null;
        this._lastProfile = null;
    }
}

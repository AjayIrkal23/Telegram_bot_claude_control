// Docketrun Assist: lists, shows and closes windows and holds the clipboard for the agent of this PC, because Mutter lets
// nobody else do that on Wayland. GNOME 46 to 51 (ES modules); gnome-42/ is the same for GNOME 42.
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import Meta from 'gi://Meta';
import Shell from 'gi://Shell';
import St from 'gi://St';
import {Extension} from 'resource:///org/gnome/shell/extensions/extension.js';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';

const NAME = 'in.docketrun.Pc1';
const PATH = '/in/docketrun/Pc1';
const IFACE = `<node><interface name="${NAME}">
  <method name="Windows"><arg type="s" direction="out"/></method>
  <method name="Activate"><arg type="t" direction="in"/></method>
  <method name="Minimize"><arg type="t" direction="in"/></method>
  <method name="Close"><arg type="t" direction="in"/></method>
  <method name="GetClipboard"><arg type="s" direction="out"/></method>
  <method name="SetClipboard"><arg type="s" direction="in"/></method>
  <signal name="AppsChanged"/>
</interface></node>`;

class Pc1 {
    _windows() {
        return global.display.get_tab_list(Meta.TabList.NORMAL_ALL, null);
    }

    _window(id) {
        const found = this._windows().find(window => window.get_id() === id);
        if (!found)
            throw new Error('no such window');
        return found;
    }

    Windows() {
        const tracker = Shell.WindowTracker.get_default();
        return JSON.stringify(this._windows().map(window => ({
            id: window.get_id(), title: window.get_title() ?? '', app: tracker.get_window_app(window)?.get_id() ?? '',
            pid: window.get_pid(), monitor: window.get_monitor(), focused: window.has_focus(), minimized: window.minimized,
        })));
    }

    Activate(id) {
        Main.activateWindow(this._window(id));
    }

    Minimize(id) {
        this._window(id).minimize();
    }

    Close(id) {
        this._window(id).delete(global.get_current_time());
    }

    GetClipboardAsync(_params, invocation) {
        St.Clipboard.get_default().get_text(St.ClipboardType.CLIPBOARD,
            (_board, text) => invocation.return_value(new GLib.Variant('(s)', [text ?? ''])));
    }

    SetClipboard(text) {
        St.Clipboard.get_default().set_text(St.ClipboardType.CLIPBOARD, text);
    }
}

export default class DocketrunAssist extends Extension {
    enable() {
        this._dbus = Gio.DBusExportedObject.wrapJSObject(IFACE, new Pc1());
        this._dbus.export(Gio.DBus.session, PATH);
        this._name = Gio.DBus.session.own_name(NAME, Gio.BusNameOwnerFlags.NONE, null, null);
        // an app started or ended: the agent's open list of apps reads its running marks again
        this._apps = Shell.AppSystem.get_default().connect('app-state-changed',
            () => this._dbus.emit_signal('AppsChanged', null));
    }

    disable() {
        Shell.AppSystem.get_default().disconnect(this._apps);
        this._dbus.unexport();
        Gio.DBus.session.unown_name(this._name);
        this._dbus = null;
    }
}

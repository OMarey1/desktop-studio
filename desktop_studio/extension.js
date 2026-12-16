import St from 'gi://St';
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import {Extension} from 'resource:///org/gnome/shell/extensions/extension.js';

import {StudioDock} from './dock.js';

export default class Bay extends Extension {
    enable() {
        this._file = Gio.File.new_for_path(GLib.build_filenamev([GLib.get_user_config_dir(), 'desktop-studio', 'widgets.json']));
        this._monitor = this._file.monitor_file(Gio.FileMonitorFlags.NONE, null);
        this._monitor.connect('changed', () => {
            if (this._reload) return;
            this._reload = GLib.timeout_add(GLib.PRIORITY_DEFAULT,65,()=>{
                this._reload=0;
                this._load();
                return GLib.SOURCE_REMOVE;
            });
        });
        this._load();
    }

    _load() {
        // A slow read must never resurrect an old dock after a later reload
        // or extension disable. Keep the current actors until the read ends.
        this._read?.cancel();
        const read = new Gio.Cancellable();
        this._read = read;
        this._file.load_contents_async(read, (file, result) => {
            if (read !== this._read) return;
            this._read = null;
            try {
                const [, bytes] = file.load_contents_finish(result);
                const options = JSON.parse(new TextDecoder().decode(bytes));
                this._clear();
                this._apply(options);
            } catch (error) {
                this._clear();
                if (!error.matches?.(Gio.IOErrorEnum, Gio.IOErrorEnum.NOT_FOUND))
                    console.warn('Studio settings unavailable. Restored native controls.');
            }
        });
    }

    _apply(options) {
        if (options.studio_dock) {
            this._dock = new StudioDock(options);
            try { this._dock.start(); }
            catch (error) {
                this._dock.destroy();
                this._dock = null;
                throw error;
            }
        }
        if (options.panel_style)
            Main.panel.add_style_class_name('studio-bay');
        for (const key of ['glass_quick','glass_notifications','glass_menus']) {
            if (options[key])
                Main.layoutManager.uiGroup.add_style_class_name('bay-' + key);
        }
        if (!(options.clock || options.calendar || options.weather))
            return;
        const monitor = Main.layoutManager.primaryMonitor;
        if (!monitor)
            return;
        const box = new St.BoxLayout({vertical: true, style: 'spacing: 12px;'});
        this._box = box;
        Main.layoutManager._backgroundGroup.add_child(box);
        box.set_position(monitor.x + 36, monitor.y + 74);
        function card(style) {
            const label = new St.Label({style: 'color: white; background-color: rgba(18,22,45,0.75); padding: 16px; border-radius: 20px;' + style});
            box.add_child(label);
            return label;
        }
        const clock = options.clock && card('font-size: 40px; font-weight: bold;');
        const month = options.calendar && card('font-family: monospace; font-size: 14px;');
        const weather = options.weather && options.city && card('font-size: 15px;');
        let refresh = 0;
        const tick = () => {
            const date = new Date();
            if (clock)
                clock.text = GLib.DateTime.new_now_local().format('%H:%M');
            if (month) {
                const y = date.getFullYear(), m = date.getMonth();
                let grid = GLib.DateTime.new_now_local().format('%B %Y') + '\n\nMo Tu We Th Fr Sa Su\n';
                let pos = (new Date(y,m,1).getDay()+6)%7;
                grid += '   '.repeat(pos);
                for (let i=1; i<=new Date(y,m+1,0).getDate(); i++) {
                    grid += String(i).padStart(2,' ') + (++pos%7 ? ' ' : '\n');
                }
                month.text = grid.trimEnd();
            }
            if (weather && Date.now() >= refresh) {
                refresh = Date.now() + 1800000;
                weather.text = options.city;
                const url = 'https://wttr.in/' + encodeURIComponent(options.city) + '?format=%c+%t';
                try {
                    const request = Gio.Subprocess.new(['/usr/bin/curl','-q','-fsS','--max-time','8','--max-filesize','256',url], Gio.SubprocessFlags.STDOUT_PIPE);
                    this._weather = request;
                    request.communicate_utf8_async(null,null,(proc,res) => {
                        if (this._weather !== request) return;
                        this._weather = null;
                        let value = '';
                        try {
                            const [, output] = proc.communicate_utf8_finish(res);
                            if (proc.get_successful()) value = output.trim();
                        } catch { /* Keep the offline state. */ }
                        weather.text = options.city + '  ' + (value || 'Offline');
                    });
                } catch {
                    weather.text = options.city + '  Offline';
                }
            }
            return GLib.SOURCE_CONTINUE;
        };
        tick();
        this._timer = GLib.timeout_add_seconds(GLib.PRIORITY_DEFAULT, 60, tick);
    }

    _clear() {
        this._weather?.force_exit();
        this._weather = null;
        this._dock?.destroy();
        this._dock = null;
        Main.panel.remove_style_class_name('studio-bay');
        if (this._timer)
            GLib.Source.remove(this._timer);
        this._timer = 0;
        for (const key of ['glass_quick','glass_notifications','glass_menus'])
            Main.layoutManager.uiGroup.remove_style_class_name('bay-' + key);
        this._box?.destroy();
        this._box = null;
    }

    disable() {
        this._read?.cancel();
        this._read = null;
        if (this._reload) GLib.Source.remove(this._reload);
        this._reload=0;
        this._monitor?.cancel();
        this._monitor = null;
        this._clear();
    }
}

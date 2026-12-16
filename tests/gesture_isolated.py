"""Exercise GNOME 50's zero-progress gesture path without Desktop Studio."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time


def run():
    with tempfile.TemporaryDirectory() as home:
        env = dict(os.environ, HOME=home, XDG_CONFIG_HOME=home+"/config",
                   XDG_DATA_HOME=home+"/data", XDG_STATE_HOME=home+"/state",
                   XDG_RUNTIME_DIR=home, XDG_CACHE_HOME=home+"/cache",
                   LIBGL_ALWAYS_SOFTWARE="1", XDG_SESSION_TYPE="wayland",
                   XDG_CURRENT_DESKTOP="GNOME")
        for key in ("DISPLAY", "WAYLAND_DISPLAY", "DBUS_SESSION_BUS_ADDRESS",
                    "SESSION_MANAGER", "XAUTHORITY"):
            env.pop(key, None)
        # This observer exists only in the disposable session. Never patch GNOME.
        uuid = "gesture-probe@studio.test"
        folder = Path(home)/"data/gnome-shell/extensions"/uuid
        folder.mkdir(parents=True)
        (folder/"metadata.json").write_text(json.dumps(dict(
            uuid=uuid, name="Gesture test", description="Test only",
            **{"shell-version":["50"]})))
        (folder/"extension.js").write_text("""
import GLib from 'gi://GLib';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';
export default class Probe {
    enable() {
        GLib.timeout_add(GLib.PRIORITY_DEFAULT,1800,()=>{
            Main.overview.hide();
            GLib.timeout_add(GLib.PRIORITY_DEFAULT,900,()=>{
                let outcome='completed';
                if (Main.overview.visible) outcome='not hidden';
                else {
                    try {
                        Main.overview._gestureUpdate(null,0);
                        Main.overview._gestureEnd(null,0,0);
                    } catch (error) {
                        outcome=error.message;
                    }
                }
                GLib.file_set_contents(GLib.get_home_dir()+'/outcome',outcome);
                return false;
            });
            return false;
        });
    }
    disable() {}
}
""")
        subprocess.run(["dbus-run-session","--","bash","-ec",
            f"""gsettings set org.gnome.shell enabled-extensions "['{uuid}']"
exec gnome-shell --headless --no-x11 --virtual-monitor 1440x900 --wayland-display probe &
pid=$!
trap 'kill "$pid" 2>/dev/null || true; wait "$pid" || true' EXIT
for i in {{1..120}}; do
    test -s "$HOME/outcome" && exit 0
    sleep .1
done
exit 1"""],env=env,check=True,timeout=25)
        result=(Path(home)/"outcome").read_text()
        print("GNOME zero-progress handler:",result)
        assert result in ("completed","Invalid overview shown transition from HIDDEN to HIDING")


if __name__=="__main__":
    run()

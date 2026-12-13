"""Run an isolated GNOME Shell on a private bus and headless display."""
import os, tempfile, subprocess, sys, time
from pathlib import Path

if __name__=="__main__" and "--inside" not in sys.argv:
    with tempfile.TemporaryDirectory() as home:
        env = dict(os.environ, HOME=home, XDG_CONFIG_HOME=home+"/.config", XDG_DATA_HOME=home+"/.local/share",
            XDG_STATE_HOME=home+"/state", XDG_RUNTIME_DIR=home, XDG_CACHE_HOME=home+"/.cache",
            LIBGL_ALWAYS_SOFTWARE="1", XDG_SESSION_TYPE="wayland", XDG_CURRENT_DESKTOP="GNOME")
        for key in ("DISPLAY","WAYLAND_DISPLAY","DBUS_SESSION_BUS_ADDRESS","SESSION_MANAGER","XAUTHORITY"):
            env.pop(key,None)
        sys.exit(subprocess.call(["dbus-run-session","--",sys.executable,"-m","tests.shell_isolated","--inside",str(Path.home()/".cache/desktop-studio")],env=env))

if __name__=="__main__":
    from desktop_studio.__main__ import create_engine,preset
    from desktop_studio.resources import WIDGET
    from desktop_studio.catalog import EXTENSIONS
    assert str(Path.home()).startswith("/tmp/")
    e=create_engine()
    e.assets.cache=Path(sys.argv[-1])
    value=preset()
    value["features"].update(terminal=False,clock=True,calendar=True)
    e.apply(value)
    shell=subprocess.Popen(["gnome-shell","--headless","--no-x11","--virtual-monitor","1440x900","--wayland-display","test-bay"])
    try:
        for _ in range(30):
            time.sleep(.5)
            if shell.poll() is not None:
                raise RuntimeError("No isolated shell")
            e.platform._proxy = None
            if WIDGET in e.platform.extension_info():
                break
        print(e.apply(value),flush=True)
        time.sleep(3)
        info=e.platform.extension_info()
        for u in [*EXTENSIONS,WIDGET]:
            print(u,info.get(u,{}).get('state'),info.get(u,{}).get('error'),flush=True)
        assert all(info.get(u,{}).get('state')==1 for u in [*EXTENSIONS,WIDGET])
        e.restore_original()
        print("PASS nested Shell",flush=True)
    finally:
        shell.terminate()
        shell.wait(timeout=10)

"""Capture local test windows only, using an empty HOME and a private X server."""
import os,sys,tempfile,subprocess,time
from pathlib import Path

out=Path(".test-artifacts")
out.mkdir(exist_ok=True)
if len(sys.argv)==1:
    with tempfile.TemporaryDirectory() as tmp:
        home=Path(tmp)
        data=Path.home()/".local/share"
        env=dict(os.environ,HOME=tmp,XDG_CONFIG_HOME=tmp+"/.config",XDG_STATE_HOME=tmp+"/state",XDG_RUNTIME_DIR=tmp,
                 XDG_DATA_HOME=tmp+"/.local/share",XDG_CACHE_HOME=tmp+"/.cache",XDG_DATA_DIRS=str(data)+":/usr/local/share:/usr/share",
                 XDG_CURRENT_DESKTOP="GNOME",GDK_BACKEND="x11",GSK_RENDERER="cairo",XDG_SESSION_TYPE="x11",MOZ_ENABLE_WAYLAND="0")
        for k in ("WAYLAND_DISPLAY","DBUS_SESSION_BUS_ADDRESS","SESSION_MANAGER","GTK_THEME"):
            env.pop(k,None)
        (home/"zen").mkdir()
        (home/"zen/user.js").write_text('user_pref("browser.startup.homepage_override.mstone","ignore");')
        (home/".config/gtk-4.0").mkdir(parents=True)
        (home/".config/gtk-4.0/gtk.css").write_bytes((Path.home()/".config/gtk-4.0/gtk.css").read_bytes())
        sys.exit(subprocess.call(["xvfb-run","-a","dbus-run-session","--",sys.executable,"-m","tests.apps_isolated",str(Path.home()/".local/bin/zen")],env=env))
assert str(Path.home()).startswith("/tmp/")
for key,v in [("gtk-theme","StudioBay"),("font-name","Inter Variable 11"),("color-scheme","prefer-dark"),("icon-theme","DesktopStudio-WhiteSur-purple-dark")]:
    subprocess.run(["gsettings","set","org.gnome.desktop.interface",key,v],check=True)
for name,args in (("files",["nautilus",str(Path.home())]),("settings",["gnome-control-center","appearance"]),
                  ("terminal",["ptyxis","-s","--","/bin/bash","--norc"]),("search",[sys.executable,"-m","desktop_studio","--search"]),
                  ("preview",[sys.executable,"-m","desktop_studio","--preview","README.md"]),
                  ("browser",[sys.argv[-1],"-no-remote","-profile",str(Path.home()/"zen"),"about:blank"])):
    proc=subprocess.Popen(args)
    time.sleep(5 if name=="browser" else 2)
    print(name,proc.poll(),flush=True)
    subprocess.run(["import","-window","root","-resize","610x480",str(out/(name+".png"))],timeout=6)
    if proc.poll()==None:
        proc.terminate()
        try:
            proc.wait(4)
        except subprocess.TimeoutExpired:
            proc.kill()

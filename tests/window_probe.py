"""Optional five-window workload for tests.shell_isolated --windows [--stock]."""
import os
from pathlib import Path
import subprocess
import sys
import time


def instrument(entry, code, mode):
    if mode in ("dual","launch"):
        script=Path(__file__).with_name("dual.js" if mode=="dual" else "launch_probe.js").read_text()
        entry.write_text(code.replace('this._dock.start();','this._dock.start();\n'+script))
        return
    if mode=="stock":
        code="""import GLib from 'gi://GLib';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';
export default class Observer {enable() {} disable() {}}"""
    entry.write_text(code.replace('enable() {','''enable() {
        let turns=0;
        GLib.timeout_add(GLib.PRIORITY_DEFAULT,550,()=>{
            const count=global.get_window_actors().filter(a=>a.meta_window?.get_title()?.startsWith('Probe ')).length;
            if (count!==5) return true;
            if (turns>1 && this._dock) {
                const root=this._dock.root;
                if (turns%2===0 && (!root.mapped || root.translation_y>0))
                    throw new Error('Dock missing in Overview');
                if (turns%2===1 && Main.layoutManager.primaryMonitor.inFullscreen && root.visible)
                    throw new Error('Dock leaked into fullscreen');
            }
            if (turns===0) Main.overview.hide();
            else if (turns%2) Main.overview.show();
            else Main.overview.hide();
            if (++turns===13) {
                GLib.file_set_contents(GLib.get_home_dir()+'/cycled',
                    Main.layoutManager.primaryMonitor.inFullscreen ? 'fullscreen' : 'maximized');
                return false;
            }
            return true;
        });
    '''))


def exercise(mode, shell_pid):
    assert os.environ["XDG_RUNTIME_DIR"]==str(Path.home()) and str(Path.home()).startswith('/tmp/')
    if mode == "launch":
        import json
        def wait_for(name):
            path = Path.home()/name
            for _ in range(150):
                if path.exists():
                    return path.read_text()
                time.sleep(.1)
            raise RuntimeError("Studio launch probe timed out at "+name)
        wait_for("launch-ready")
        proc = subprocess.Popen([Path.home()/".local/bin/desktop-studio"],
            env=dict(os.environ, GDK_BACKEND="wayland", WAYLAND_DISPLAY="test-bay"))
        try:
            (Path.home()/"studio-pid").write_text(str(proc.pid))
            result = json.loads(wait_for("launch-result"))
            print("Studio launch", result, flush=True)
            assert result["frames"] and result["ready"] and result["apps"] == 1
            assert result["overlaps"] == 0, "Duplicate dock during Studio launch"
        finally:
            proc.terminate()
            proc.wait(timeout=5)
        return
    proc=subprocess.Popen([sys.executable,'-c',"""
import gi
gi.require_version('Gtk','4.0')
from gi.repository import Gtk,GLib
windows=[Gtk.Window(title=f'Probe {i}',default_width=500,default_height=350) for i in range(5)]
for w in windows: w.present()
windows[-1].maximize()
def fullscreen():
    windows[-1].fullscreen()
    return False
import os
if os.getenv("STUDIO_WINDOW_TEST")!="dual": GLib.timeout_add(3000,fullscreen)
GLib.MainLoop().run()
"""],env=dict(os.environ,GDK_BACKEND="wayland",WAYLAND_DISPLAY="test-bay"))
    try:
        for _ in range(240):
            request=Path.home()/'display-request'
            if mode=="dual" and request.exists():
                dual=request.read_text()=="two"
                request.unlink()
                reconfigure(shell_pid,dual)
            if (Path.home()/'cycled').exists():
                time.sleep(.7)
                assert (Path.home()/"cycled").read_text()==("dual" if mode=="dual" else "fullscreen")
                print("PASS five-window Overview cycles",mode,flush=True)
                return
            if proc.poll() is not None:
                break
            time.sleep(.1)
        raise RuntimeError("Five-window workload did not finish")
    finally:
        proc.terminate()
        proc.wait(timeout=5)


def reconfigure(shell_pid, dual):
    """Use temporary layouts on the private compositor only."""
    from gi.repository import Gio, GLib
    bus=Gio.bus_get_sync(Gio.BusType.SESSION)
    service="org.gnome.Mutter.DisplayConfig"
    owner,=bus.call_sync("org.freedesktop.DBus","/org/freedesktop/DBus",
        "org.freedesktop.DBus","GetConnectionUnixProcessID",
        GLib.Variant("(s)",(service,)),None,Gio.DBusCallFlags.NONE,2000,None).unpack()
    if owner!=shell_pid:
        raise RuntimeError("Display service is not the disposable test shell")
    def call(method, args=None):
        return bus.call_sync(service,"/org/gnome/Mutter/DisplayConfig",service,method,
                             args,None,Gio.DBusCallFlags.NONE,3000,None).unpack()
    serial, displays, _, _=call("GetCurrentState")
    assert len(displays)==2
    layout=[]
    x=0
    for spec,modes,_ in sorted(displays,key=lambda d:-d[1][0][1]):
        name,width=modes[0][:2]
        layout.append((x,0,1.0,0,x==0,[(spec[0],name,{})]))
        x+=width
        if not dual:
            break
    call("ApplyMonitorsConfig",GLib.Variant("(uua(iiduba(ssa{sv}))a{sv})",(serial,1,layout,{})))

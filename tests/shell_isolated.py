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
        if "--windows" in sys.argv:
            env["STUDIO_WINDOW_TEST"]="stock" if "--stock" in sys.argv else "studio"
        if "--launch-studio" in sys.argv:
            env["STUDIO_WINDOW_TEST"]="launch"
        if "--dual" in sys.argv:
            env["STUDIO_WINDOW_TEST"]="dual"
            if "--lamp" in sys.argv:
                env["STUDIO_TEST_LAMP"]="1"
        if "--gpu" in sys.argv:
            env.pop("LIBGL_ALWAYS_SOFTWARE",None)
            env["STUDIO_TEST_GPU"]="1"
        if "--shutdown" in sys.argv:
            env["STUDIO_TEST_SHUTDOWN"]="1"
        if "--idle" in sys.argv:
            env["STUDIO_TEST_IDLE"]="1"
        sys.exit(subprocess.call(["dbus-run-session","--",sys.executable,"-m","tests.shell_isolated","--inside",str(Path.home()/".cache/desktop-studio")],env=env))

if __name__=="__main__":
    from desktop_studio.__main__ import create_engine,preset
    from desktop_studio.resources import WIDGET
    from desktop_studio.catalog import required_extensions, UBUNTU_DOCK, ENABLED_KEY, DISABLED_KEY
    assert str(Path.home()).startswith("/tmp/")
    e=create_engine()

    # Match the bottom, floating Ubuntu dock from the overlap report.
    for key,setting in {"dock-position":"'BOTTOM'","dock-fixed":"false",
                        "extend-height":"false","dash-max-icon-size":"36"}.items():
        subprocess.run(["gsettings","set","org.gnome.shell.extensions.dash-to-dock",key,setting],check=True)
    if os.getenv("STUDIO_WINDOW_TEST") == "launch":
        subprocess.run([sys.executable, "install.py"], check=True)
        if not os.getenv("STUDIO_TEST_AUTOHIDE"):
            subprocess.run(["gsettings","set","org.gnome.shell.extensions.dash-to-dock","dock-fixed","true"],check=True)
    e.platform.set_extension(UBUNTU_DOCK,True)
    keys=[ENABLED_KEY,DISABLED_KEY,"/org/gnome/shell/favorite-apps"]
    baseline=[e.platform.read(k) for k in keys]
    value=preset()
    value["features"].update(terminal=False,clock=True,calendar=True,dock_dodge=True,dock_previews=True,dock_reorder=True,dock_show_apps=True,dock_all_monitors=True,studio_dock=True,glass_dock=True,bounce=True)
    if os.getenv("STUDIO_TEST_LAMP"):
        import shutil
        from desktop_studio.catalog import LAMP, EXTENSIONS
        archive=f"{LAMP}-{EXTENSIONS[LAMP][0]}.zip"
        for filename in (archive,archive+".json"):
            shutil.copy2(Path(sys.argv[-1])/filename,e.assets.cache/filename)
        value["features"]["magic_lamp"]=True
    e.apply(value)
    # Instrument only the temporary copy. Require actual paint and frame-clock activity.
    entry=e.extra.dirs[WIDGET]/"extension.js"
    code=entry.read_text()
    entry.write_text("import Shell from 'gi://Shell';\nimport Clutter from 'gi://Clutter';\n"+code.replace("this._dock.start();", """this._dock.start();
            const dock = this._dock;
            if (!options.dock_show_apps) {
                GLib.timeout_add(GLib.PRIORITY_DEFAULT,500,()=>{
                    const ok=!dock.showApps && dock.root.mapped && dock.hidden.size>0 && dock.binIcon!==null;
                    GLib.file_set_contents(GLib.get_home_dir()+"/no-grid.json",JSON.stringify(ok));
                    return false;
                });
                return;
            }
            GLib.timeout_add(GLib.PRIORITY_DEFAULT,1400,()=>{
                if (this._dock!==dock) return false;
                Main.overview.hide();
                const backdrop=new St.Widget({width:1440,height:170,x:0,y:730,
                    style:"background-gradient-direction: horizontal; background-gradient-start: #2260a5; background-gradient-end: #b54f69;"});
                for (let i=0; i<48; i++) backdrop.add_child(new St.Widget({x:30*i,y:-30,width:4,height:260,rotation_angle_z:31,
                    style:"background-color: rgba(255,255,255,0.46);"}));
                Main.uiGroup.insert_child_below(backdrop,dock.root);
                dock.aim(0);
                GLib.timeout_add(GLib.PRIORITY_DEFAULT,450,()=>{
                    if (this._dock!==dock) return false;
                    const result={native:dock.hidden.size,hidden:[...dock.hidden.keys()].every(a=>!a.visible),paint:dock.lens?.frames,ready:dock.ready,
                        icons:dock.items.length, peak:Math.max(...dock.items.map(i=>i.button.scale_x))};
                    // Simulate the native container being shown again after handoff.
                    for (const native of dock.hidden.keys()) native.show();
                    result.suppressed=[...dock.hidden.keys()].every(a=>!a.visible);
                    console.log("Aurora probe "+JSON.stringify(result));
                    function capture(name,done) {
                        const output=Gio.File.new_for_path(GLib.get_home_dir()+"/"+name).replace(null,false,0,null);
                        new Shell.Screenshot().screenshot_area(360,740,720,160,output,(o,r)=>{
                            o.screenshot_area_finish(r);
                            output.close(null);
                            done();
                        });
                    }
                    const frames=[];
                    const start=GLib.get_monotonic_time();
                    let previous=start;
                    const signal=global.stage.connect('after-paint',()=>{
                        const now=GLib.get_monotonic_time();
                        frames.push((now-previous)/1000);
                        previous=now;
                    });
                    const motion=GLib.timeout_add(GLib.PRIORITY_DEFAULT,16,()=>{
                        const elapsed=(GLib.get_monotonic_time()-start)/1e6;
                        dock.aim(Math.sin(elapsed*4)*dock.pitch*2.5);
                        if (elapsed < 3) return true;
                        global.stage.disconnect(signal);
                        dock.aim(0);
                        const item=dock.items[Math.floor(dock.items.length/2)];
                        dock.requestLabel(item.button,item.button.accessible_name);
                        result.intervals=frames.slice(3);
                        GLib.timeout_add(GLib.PRIORITY_DEFAULT,600,()=>{ compare();return false; });
                        return false;
                    });
                    function menuCheck(done) {
                        const app={get_windows:()=>[],can_open_new_window:()=>true,
                            open_new_window:()=>{result.clicked=true;},is_window_backed:()=>true};
                        dock.contextMenu(app,dock.items[2].button);
                        const item=dock.menu.firstMenuItem;
                        let destroyed=false;
                        item.connect('destroy',()=>{destroyed=true;});
                        GLib.timeout_add(GLib.PRIORITY_DEFAULT,350,()=>{
                            item.activate(null);
                            result.menuSafe=!destroyed;
                            GLib.timeout_add(GLib.PRIORITY_DEFAULT,450,()=>{
                                result.menuClosed=!dock.menu.isOpen;
                                done();
                                return false;
                            });
                            return false;
                        });
                    }
                    function hiddenSwipe(done) {
                        const tracker={confirmSwipe() {}};
                        Main.overview._gestureBegin(tracker);
                        Main.overview._gestureUpdate(tracker,0.2);
                        const frames=dock.lens.frames;
                        dock.plate.queue_redraw();
                        GLib.timeout_add(GLib.PRIORITY_DEFAULT,250,()=>{
                            result.partialGlass=dock.lens.frames>frames;
                            Main.overview._gestureUpdate(tracker,0.61);
                            GLib.timeout_add(GLib.PRIORITY_DEFAULT,200,()=>{
                                const [,y]=dock.root.get_transformed_position();
                                const [,height]=dock.root.get_transformed_size();
                                result.inside=y+height<=900;
                                capture('swipe.png',()=>{
                                    Main.overview._gestureUpdate(tracker,0.12);
                                    Main.overview._gestureEnd(tracker,180,0);
                                    GLib.timeout_add(GLib.PRIORITY_DEFAULT,500,()=>{
                                        result.returnedHidden=dock.retracted &&
                                            dock.root.translation_y>=dock.root.height;
                                        done();
                                        return false;
                                    });
                                });
                                return false;
                            });
                            return false;
                        });
                    }
                    function cycle(round=0) {
                        const native=[...dock.hidden.keys()];
                        const original=dock.root;
                        if (round===0) {
                            const tracker={confirmSwipe() {}};
                            Main.overview._gestureBegin(tracker);
                            result.gesture=[];
                            for (const progress of [0.2,0.7,0.3,0.9]) {
                                Main.overview._gestureUpdate(tracker,progress);
                                result.gesture.push(Math.abs(dock.root.scale_x-(1-progress/6))<0.001);
                            }
                            Main.overview._gestureEnd(tracker,180,1);
                        } else if (round===1) dock.showApps.emit('clicked',1);
                        else Main.overview.show();
                        GLib.timeout_add(GLib.PRIORITY_DEFAULT,750,()=>{
                            // GNOME recalculates visibility when chrome changes
                            // during Overview, including the screenshot UI.
                            Main.layoutManager._updateVisibility();
                            const unified=Main.overview.visible && dock.root.mapped && original===dock.root &&
                                dock.hidden.size>0 && native.length>0 && native.every(a=>!a.visible);
                            const compact=Math.abs(dock.root.scale_x-5/6)<0.001 && !dock.lens.failed;
                            const [x,y]=dock.showApps.get_transformed_position();
                            const [w,h]=dock.showApps.get_transformed_size();
                            const target=global.stage.get_actor_at_pos(Clutter.PickMode.REACTIVE,x+w/2,y+h/2);
                            const clickable=target===dock.showApps || dock.showApps.contains(target);
                            if (round===1) capture('grid.png',()=>dock.showApps.emit('clicked',1));
                            const page=dock.adjustment.value===(round===1 ? 2 : 1);
                            if (round===2) {
                                dock.showApps.emit('clicked',1);
                                GLib.timeout_add(GLib.PRIORITY_DEFAULT,480,()=>{
                                    result.grid=dock.adjustment.value===2;
                                    Main.overview.hide();
                                    return false;
                                });
                            }
                            const edgeHidden=!dock.edge?.visible;
                            if (round===0) Main.overview.hide();
                            GLib.timeout_add(GLib.PRIORITY_DEFAULT,1350,()=>{
                                const returned=!Main.overview.visible && dock.root.mapped &&
                                    dock.hidden.size>0 && [...dock.hidden.keys()].every(a=>!a.visible);
                                result.cycles.push({unified,clickable,compact,page,returned,edgeHidden,edgeBack:dock.edge.visible,expanded:dock.root.scale_x===1});
                                if (round<2) cycle(round+1);
                                else {
                                    const tracker={confirmSwipe() {}};
                                    Main.overview._gestureBegin(tracker);
                                    Main.overview._gestureUpdate(tracker,0.52);
                                    Main.overview._gestureUpdate(tracker,0.1);
                                    Main.overview._gestureEnd(tracker,180,0);
                                    GLib.timeout_add(GLib.PRIORITY_DEFAULT,650,()=>{
                                        result.cancelled=!Main.overview.visible && original===dock.root &&
                                            dock.root.mapped && dock.root.scale_x===1 && dock.root.translation_y===0;
                                        GLib.file_set_contents(GLib.get_home_dir()+"/probe.json",JSON.stringify(result));
                                        return false;
                                    });
                                }
                                return false;
                            });
                            return false;
                        });
                    }
                    function compare() {
                    result.caption=dock.label.visible && dock.label.width>0;
                    capture('dock.png',()=>{
                        const bend=dock.lens.options.refraction;
                        dock.lens.options.refraction=0;
                        dock.lens.tile=null;
                        capture('flat.png',()=>{
                            dock.hideLabel();
                            dock.lens.options.refraction=bend;
                            dock.lens.tile=null;
                            dock.aim(null);
                            GLib.timeout_add(GLib.PRIORITY_DEFAULT,800,()=>{
                                result.settled = !dock.timeline && dock.items.every(i=>i.button.scale_x===1);
                                const saved=dock.focus;
                                dock.focus={get_frame_rect:()=>({x:0,y:0,width:1440,height:900})};
                                dock.visibility();
                                GLib.timeout_add(GLib.PRIORITY_DEFAULT,750,()=>{
                                    result.hiddenOnOverlap=dock.retracted && dock.root.translation_y>0;
                                    hiddenSwipe(()=>{
                                        dock.focus=saved;
                                        dock.visibility();
                                        GLib.timeout_add(GLib.PRIORITY_DEFAULT,450,()=>{
                                            result.revealed=!dock.retracted && dock.root.translation_y===0;
                                            result.cycles=[];
                                            backdrop.destroy();
                                            menuCheck(()=>cycle());
                                            return false;
                                        });
                                    });
                                    return false;
                                });
                                return false;
                            });
                        });
                    });
                    }
                    return false;
                });
                return false;
            });"""))
    entry.write_text(entry.read_text().replace("this._dock?.destroy();", """if (this._dock?.ready) {
            const originals = [...this._dock.hidden.entries()];
            this._dock.destroy();
            GLib.file_set_contents(GLib.get_home_dir()+"/restored.json",
                JSON.stringify(originals.every(([actor,s])=>actor.visible===s.visible)));
            this._dock=null;
        }
        this._dock?.destroy();"""))
    window_test=os.getenv("STUDIO_WINDOW_TEST")
    if window_test:
        from tests.window_probe import instrument
        instrument(entry,code,window_test)
    extra=["--virtual-monitor","1152x768"] if window_test=="dual" else []
    shell=subprocess.Popen(["gnome-shell","--headless","--no-x11","--virtual-monitor","1440x900",*extra,"--wayland-display","test-bay"])
    try:
        for _ in range(30):
            time.sleep(.5)
            if shell.poll() is not None:
                raise RuntimeError("No isolated shell")
            e.platform._proxy = None
            if WIDGET in e.platform.extension_info():
                break

        import json
        if window_test:
            from tests.window_probe import exercise
            exercise(window_test,shell.pid)
            e.restore_original()
            assert [e.platform.read(k) for k in keys]==baseline
            assert not entry.exists() and not e.extra.paths["widgets"].exists()
            assert e.platform.extension_info()[UBUNTU_DOCK]["state"]==1
            sys.exit(0)
        probe = Path.home()/"probe.json"
        if os.getenv("STUDIO_TEST_GPU"):
            def render_time():
                total=0
                for fd in Path(f"/proc/{shell.pid}/fdinfo").glob("*"):
                    try:
                        lines=fd.read_text().splitlines()
                    except FileNotFoundError:
                        continue  # Shell closed this descriptor since enumeration
                    total+=sum(int(line.split()[1]) for line in lines if line.startswith("drm-engine-render:"))
                return total
            initial=render_time()
        for _ in range(310):
            if probe.exists(): break
            time.sleep(.1)
        result=json.loads(probe.read_text())
        intervals=sorted(result.pop("intervals"))
        assert len(intervals)>30
        print("Frame intervals (ms)",len(intervals),intervals[len(intervals)//2],intervals[int(.95*len(intervals))],flush=True)
        if os.getenv("STUDIO_TEST_GPU"):
            rendering=render_time()-initial
            print("Shell render engine delta (ns)",rendering,flush=True)
            assert rendering>0, "No DRM render activity measured"
        from shutil import copy2
        Path(".test-artifacts").mkdir(exist_ok=True)
        copy2(Path.home()/"dock.png",".test-artifacts/aurora.png")
        copy2(Path.home()/"swipe.png",".test-artifacts/swipe.png")
        copy2(Path.home()/"grid.png",".test-artifacts/grid.png")
        import gi
        gi.require_version("GdkPixbuf","2.0")
        from gi.repository import GdkPixbuf
        def pixels(name):
            pix=GdkPixbuf.Pixbuf.new_from_file(str(Path.home()/name))
            return pix.get_pixels(),pix.get_rowstride()
        a,stride=pixels("dock.png")
        b,_=pixels("flat.png")
        def differences(y1,y2):
            return sum(abs(x-y)>12 for x,y in zip(a[y1*stride:y2*stride],b[y1*stride:y2*stride]))
        print("Changed edge samples", differences(83,93), "outside",differences(0,45),flush=True)
        assert differences(83,93)>100 and differences(0,45)==0
        assert result.get("paint",0)>0 and result["ready"] and result["peak"]>1.1 and result["settled"], result
        info=e.platform.extension_info()
        for u in [*required_extensions(value),WIDGET]:
            print(u,info.get(u,{}).get('state'),info.get(u,{}).get('error'),flush=True)
        assert all(info.get(u,{}).get('state')==1 for u in [*required_extensions(value),WIDGET])
        def idle(label):
            if not os.getenv("STUDIO_TEST_IDLE"):
                return
            def reading():
                fields=Path(f"/proc/{shell.pid}/stat").read_text().split()
                return sum(map(int,fields[13:15])), int(fields[23])*os.sysconf("SC_PAGE_SIZE")/2**20
            time.sleep(2)
            start=time.monotonic()
            before,_=reading()
            time.sleep(12)
            after,rss=reading()
            cpu=100*(after-before)/os.sysconf("SC_CLK_TCK")/(time.monotonic()-start)
            print(f"{label}: {cpu:.2f}% of one core, {rss:.1f} MiB RSS",flush=True)
        if os.getenv("STUDIO_TEST_SHUTDOWN"):
            assert result["suppressed"]
            print("Stopping Shell with Studio still active",flush=True)
            sys.exit(0)
        idle("Aurora")
        # Change only the disposable instance, as a live settings update would.
        cfg=e.extra.paths["widgets"]
        options=json.loads(cfg.read_text())
        options["dock_show_apps"]=False
        from desktop_studio.recovery import replace
        replace(cfg,json.dumps(options).encode())
        no_grid=Path.home()/"no-grid.json"
        for _ in range(50):
            if no_grid.exists(): break
            time.sleep(.1)
        assert json.loads(no_grid.read_text()), "Grid toggle did not preserve dock and Trash"
        e.restore_original()
        print("Overview handoffs",result["cycles"],flush=True)
        checks=["caption","partialGlass","inside","returnedHidden","clicked","menuSafe","menuClosed"]
        print("Hidden swipe and menu", {k:result.get(k) for k in checks},flush=True)
        assert all(result.get(k) for k in checks),result
        assert all(result["gesture"]) and result["grid"] and result["cancelled"],result
        assert len(result["cycles"])==3 and all(all(c.values()) for c in result["cycles"]),result
        assert result["hiddenOnOverlap"] and result["revealed"], result
        assert result["native"] and result["hidden"] and result["suppressed"], result
        assert json.loads((Path.home()/"restored.json").read_text())
        assert [e.platform.read(k) for k in keys]==baseline
        assert not entry.exists() and not e.extra.paths["widgets"].exists()
        assert e.platform.extension_info()[UBUNTU_DOCK]["state"]==1
        idle("After restore")
        print("PASS nested Shell",flush=True)
    finally:
        shell.terminate()
        shell.wait(timeout=10)

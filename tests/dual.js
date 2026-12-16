// Injected only into a disposable GNOME Shell with two virtual outputs.
const primary=this._dock;
let windows, second, turn=0, settle=0;
const check=(ok,message)=>{ if (!ok) {GLib.file_set_contents(GLib.get_home_dir()+"/cycled",message);throw new Error(message);} };
const verifyIcons=(grid,both)=>{
    for (const win of windows) {
        const dock=both && win.get_monitor()===second.index ? second : primary;
        const item=dock.items.find(i=>i.app?.get_windows().includes(win));
        check(item && Boolean(dock.showApps)===grid,'Missing application or wrong grid state');
        const icon=item.button.get_child();
        const [x]=icon.get_transformed_position();
        const [width]=icon.get_transformed_size();
        const [ok,rect]=win.get_icon_geometry();
        const error=ok ? Math.abs(rect.x+rect.width/2-x-width/2) : Infinity;
        check(error<=1,'Wrong icon target '+error+' on '+dock.monitor.index+' with grid '+grid);
    }
    console.log('PASS minimize alignment',grid,both);
};
const minimize=()=>{
    const win=windows[0];
    const actor=win.get_compositor_private();
    const [,rect]=win.get_icon_geometry();
    win.minimize();
    if (!GLib.getenv('STUDIO_TEST_LAMP')) return;
    GLib.timeout_add(GLib.PRIORITY_DEFAULT,65,()=>{
        const effect=actor.get_effect('minimize-magic-lamp-effect');
        check(effect?.icon,'Missing Magic Lamp effect');
        const center=effect.icon.x+effect.icon.width/2+second.monitor.x;
        check(Math.abs(center-rect.x-rect.width/2)<=1,'Magic Lamp missed the dock icon');
        console.log('PASS Magic Lamp destination',center);
        return false;
    });
};
GLib.timeout_add(GLib.PRIORITY_DEFAULT,750,()=>{
    if (!windows) {
        const found=global.get_window_actors().map(a=>a.meta_window)
            .filter(w=>w?.get_title()?.startsWith('Probe '));
        if (found.length!==5 || ++settle<4) return true;
        windows=found.sort((a,b)=>a.get_title().localeCompare(b.get_title()));
        Main.overview.hide();
        check(primary.secondary.length===1,'Expected two displays, got '+Main.layoutManager.monitors.length);
        [second]=primary.secondary;
        console.log("Displays",JSON.stringify(Main.layoutManager.monitors.map(m=>[m.index,m.x,m.y,m.width,m.height])));
        GLib.timeout_add(GLib.PRIORITY_DEFAULT,350,()=>{
            for (const [i,w] of windows.entries()) {
                const m=i<2 ? second.monitor : primary.monitor;
                w.move_to_monitor(m.index);
                if (!w.maximized_horizontally) w.move_frame(true,m.x+30+i*16,m.y+40+i*16);
            }
            return false;
        });
        return true;
    }
    switch (turn++) {
    case 0:
        check(windows[0].get_monitor()===second.index,'Monitor move failed');
        check(primary.lens.frames && second.lens.frames,'Glass did not paint on both monitors');
        verifyIcons(true,true);
        minimize();
        break;
    case 1:
        check(windows[0].minimized,'Failed to minimize');
        verifyIcons(true,true);
        windows[0].unminimize();
        windows[1].move_to_monitor(primary.monitor.index);
        break;
    case 2:
        verifyIcons(true,true);
        primary.options.dock_show_apps=false;
        primary.refresh();
        second.refresh();
        break;
    case 3:
        verifyIcons(false,true);
        minimize();
        break;
    case 4:
        windows[0].unminimize();
        primary.options.dock_all_monitors=false;
        primary.reconfigure();
        break;
    case 5:
        check(!primary.secondary.length && second.destroyed && !second.root,'Secondary dock survived removal');
        verifyIcons(false,false);
        primary.options.dock_all_monitors=true;
        primary.reconfigure();
        [second]=primary.secondary;
        break;
    case 6:
        verifyIcons(false,true);
        GLib.file_set_contents(GLib.get_home_dir()+'/display-request','one');
        break;
    case 7:
        if (primary.secondary.length || !primary.ready) { turn--; break; }
        check(second.destroyed && !second.root,'Display removal leaked a dock');
        verifyIcons(false,false);
        GLib.file_set_contents(GLib.get_home_dir()+'/display-request','two');
        break;
    case 8: {
        [second]=primary.secondary;
        if (!primary.ready || !second?.ready) { turn--; break; }
        verifyIcons(false,true);
        console.log('PASS live display removal and return');
        const originals=[...primary.targetsByWindow].map(([win,record])=>[win,record.previous]);
        check(originals.length>=5,'Window targets missing');
        primary.destroy();
        for (const [win,old] of originals) {
            const [ok,rect]=win.get_icon_geometry();
            check(ok===Boolean(old) && (!ok || ['x','y','width','height'].every(k=>old[k]===rect[k])),
                'Window geometry was not restored');
        }
        GLib.file_set_contents(GLib.get_home_dir()+'/cycled','dual');
        return false;
    }
    }
    return true;
});

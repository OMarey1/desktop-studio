// App list changes rebuild the dock. Sample every painted frame, including
// the one between allocation and the next idle callback.
const dock = this._dock;
const home = GLib.get_home_dir();
let overlaps = 0, frames = 0, started = false;
let pid = 0;
const isStudio = w => pid > 0 && w?.get_pid() === pid;
const paint = global.stage.connect('after-paint', () => {
    if (dock.destroyed || !started) return;
    const actors = Main.uiGroup.get_children().filter(a => a.mapped && a.visible && a.opacity > 0);
    const studio = actors.filter(a => a.name === 'studio-dock');
    const native = actors.filter(a => a.name === 'dashtodockContainer');
    if (studio.length > 1 || (studio.length && native.length)) overlaps++;
    frames++;
});
GLib.timeout_add(GLib.PRIORITY_DEFAULT, 1500, () => {
    Main.overview.hide();
    GLib.timeout_add(GLib.PRIORITY_DEFAULT, 100, () => {
        if (dock.destroyed) return false;
        if (!started) {
            if (!dock.ready || !dock.hidden.size || Main.overview.visible) return true;
            started = true;
            GLib.file_set_contents(home + '/launch-ready', 'ready');
        }
        if (!pid && GLib.file_test(home + '/studio-pid', GLib.FileTest.EXISTS))
            pid = Number(new TextDecoder().decode(GLib.file_get_contents(home + '/studio-pid')[1]));
        if (!global.get_window_actors().some(a => isStudio(a.meta_window))) return true;
        GLib.timeout_add(GLib.PRIORITY_DEFAULT, 1800, () => {
            global.stage.disconnect(paint);
            GLib.file_set_contents(home + '/launch-result', JSON.stringify({
                overlaps, frames, ready: dock.ready && dock.root.mapped && dock.root.opacity === 255 && dock.hidden.size > 0,
                apps: dock.items.filter(i => i.app?.get_windows().some(isStudio)).length,
            }));
            return false;
        });
        return false;
    });
    return false;
});

// SPDX-License-Identifier: GPL-3.0-or-later
import Clutter from 'gi://Clutter';
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import Shell from 'gi://Shell';
import Mtk from 'gi://Mtk';
import St from 'gi://St';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import * as AppFavorites from 'resource:///org/gnome/shell/ui/appFavorites.js';
import * as PopupMenu from 'resource:///org/gnome/shell/ui/popupMenu.js';
import {Lens} from './lens.js';
import * as DND from 'resource:///org/gnome/shell/ui/dnd.js';
import {layout,step,overlaps,favoriteIndex,dockSize} from './motion.js';

export class StudioDock {
    constructor(options, owner=null, monitorIndex=null) {
        this.owner=owner ?? this;
        this.index=monitorIndex;
        this.secondary=[];
        this.targetsByWindow=new Map();
        this.appSignals=[];
        this.options = options;
        this.signals = [];
        this.hidden = new Map();
        this.items = [];
        this.apps = Shell.AppSystem.get_default();
        this.favorites = AppFavorites.getAppFavorites();
        this.settings = new Gio.Settings({schema_id:'org.gnome.desktop.interface'});
        this.trash = Gio.File.new_for_uri('trash:///');
    }

    watch(obj, signal, callback) {
        this.signals.push([obj, obj.connect(signal,callback)]);
    }

    start() {
        if (this.options.dock_dodge)
            this.watch(global.display,'notify::focus-window',()=>this.trackFocus());
        this.watch(this.apps,'app-state-changed',()=>this.refresh());
        this.watch(this.favorites,'changed',()=>this.refresh());
        if (this.owner===this) {
            this.watch(Main.layoutManager,'monitors-changed',()=>this.reconfigure());
            this.watch(global.display,'window-entered-monitor',()=>this.queueTargets());
        }
        // GNOME 50 exposes the same adjustment to the window picker,
        // app grid and swipe tracker. Observe it without changing its value.
        this.adjustment=Main.overview._overview?.controls?._stateAdjustment;
        if (this.adjustment)
            this.watch(this.adjustment,'notify::value',()=>this.overviewFrame());
        this.watch(Main.overview,'showing',()=>this.syncChrome(true));
        this.watch(Main.overview,'hidden',()=>this.syncChrome(false));
        this.watch(global.display,'in-fullscreen-changed',()=>this.syncChrome());
        for (const key of ['color-scheme','enable-animations'])
            this.watch(this.settings,'changed::'+key,()=>this.refresh());
        this.watch(St.Settings.get(),'notify::high-contrast',()=>this.refresh());
        this.watch(global.stage,'before-paint',(_,view)=>{ if (this.lens) this.lens.view=view; });
        this.watch(global.stage,'after-paint',()=>{ if (this.lens) this.lens.view=null; });
        // Shell can tear down chrome before extension.disable(), then run
        // queued idle handlers while it finishes saving session history.
        this.watch(Main.layoutManager.uiGroup,'destroy',()=>this.destroy());
        this.watch(Main.layoutManager.uiGroup,'child-added',()=>this.nativeDock());
        try {
            this.trashMonitor = this.trash.monitor_directory(Gio.FileMonitorFlags.NONE,null);
            this.watch(this.trashMonitor,'changed',()=>this.updateTrash());
        } catch { /* GVfs may be unavailable */ }
        this.build();
        if (this.owner===this) this.addDisplays();
    }

    get monitor() {
        return this.index===null ? Main.layoutManager.primaryMonitor :
            Main.layoutManager.monitors[this.index];
    }

    addDisplays() {
        if (this.options.dock_all_monitors===false) return;
        for (const monitor of Main.layoutManager.monitors) {
            if (monitor.index===Main.layoutManager.primaryIndex) continue;
            const dock=new StudioDock(this.options,this,monitor.index);
            try {
                dock.start();
                this.secondary.push(dock);
            } catch (error) {
                dock.destroy();
                console.warn('Studio Dock left native display unchanged',error);
            }
        }
    }

    reconfigure() {
        for (const dock of this.secondary) dock.destroy();
        this.secondary=[];
        this.releaseNative();
        this.refresh();
        this.addDisplays();
        this.queueTargets();
    }

    // Meta.Window geometry is shared with GNOME and Magic Lamp. Each
    // window gets exactly one writer even when both docks show its app.
    queueTargets() {
        const owner=this.owner;
        if (owner.targetIdle || owner.destroyed) return;
        owner.targetIdle=GLib.idle_add(GLib.PRIORITY_DEFAULT_IDLE,()=>{
            owner.targetIdle=0;
            owner.syncTargets();
            return GLib.SOURCE_REMOVE;
        });
    }

    syncTargets() {
        const active=new Set();
        const docks=[this,...this.secondary].filter(d=>d.ready && d.root);
        for (const dock of docks) {
            dock.windowItems=[];
            for (const item of dock.items) {
                if (!item.app) continue;
                const wins=item.app.get_windows().filter(win=>!win.skip_taskbar &&
                    (docks.find(d=>d.monitor?.index===win.get_monitor()) ?? docks[0])===dock);
                if (!wins.length) continue;
                dock.windowItems.push({item,wins});
                for (const win of wins) {
                    active.add(win);
                    if (!this.targetsByWindow.has(win)) {
                        const [valid,previous]=win.get_icon_geometry();
                        const id=win.connect('unmanaged',()=>this.targetsByWindow.delete(win));
                        this.targetsByWindow.set(win,{previous:valid ? previous : null,id});
                    }
                }
            }
            dock.publishTargets(true);
        }
        for (const win of this.targetsByWindow.keys())
            if (!active.has(win)) this.releaseTarget(win);
    }

    publishTargets(force=false) {
        if (!this.root || !this.windowItems || this.inOverview) return;
        for (const {item,wins} of this.windowItems) {
            // Root and button positions already include Files, Downloads,
            // Trash and the optional grid. Use stage units, never GPU pixels.
            const width=Math.round(this.iconSize*item.scale.value);
            const x=Math.round(this.root.x+item.button.x+this.pitch/2+item.dx.value-width/2);
            const y=Math.round(this.root.y+this.root.height-(this.root.height+this.iconSize)*item.scale.value/2);
            if (!force && item.lastX===x && item.lastY===y && item.lastWidth===width) continue;
            item.lastX=x;
            item.lastY=y;
            item.lastWidth=width;
            const rect=new Mtk.Rectangle({x,y,width,height:width});
            for (const win of wins) {
                const saved=this.owner.targetsByWindow.get(win);
                if (!saved) continue;
                win.set_icon_geometry(rect);
                saved.last=rect;
            }
        }
    }

    releaseTarget(win) {
        const saved=this.targetsByWindow.get(win);
        this.targetsByWindow.delete(win);
        win.disconnect(saved.id);
        const [valid,current]=win.get_icon_geometry();
        if (valid && saved.last && ['x','y','width','height'].every(k=>current[k]===saved.last[k]))
            win.set_icon_geometry(saved.previous);
    }

    overviewFrame() {
        if (!this.root || !this.adjustment || !this.inOverview) return;
        const progress=Math.min(1,Math.max(0,this.adjustment.value));
        const scale=1-progress/6;
        this.root.set_scale(scale,scale);
        // A hidden dock should clear the bezel early, then follow the
        // workspace scale. The same curve runs backwards on cancellation.
        const reveal=Math.min(1,progress/0.45);
        const remaining=(1-reveal)**2;
        this.root.translation_y=this.restOffset*remaining-this.gap*0.45*progress;
        if (this.showApps) {
            if (this.adjustment.value>1.5) this.showApps.add_style_pseudo_class('checked');
            else this.showApps.remove_style_pseudo_class('checked');
        }
    }

    syncChrome(overview=Main.overview.visible) {
        if (!this.root) return;
        const monitor=this.monitor;
        const entering=overview && !this.inOverview;
        this.inOverview=overview;
        // Keep the stock fallback if the Shell adapter is unavailable.
        const fallback=overview && !this.adjustment;
        const wasVisible=this.root.visible;
        this.root.visible=Boolean(monitor && !fallback && (overview || !monitor.inFullscreen));
        if (this.edge) this.edge.visible=this.root.visible && !overview;
        if (!this.root.visible || entering) this.hideLabel();
        if (entering) {
            this.menu?.close();
            if (this.hideTimer) GLib.Source.remove(this.hideTimer);
            this.hideTimer=0;
            this.root.remove_transition('translation-y');
            this.restOffset=wasVisible ? this.root.translation_y : this.root.height+this.gap;
            this.aim(null);
        }
        if (overview) this.overviewFrame();
        else {
            this.gridFromDesktop=false;
            this.queueTargets();
            this.root.set_scale(1,1);
            if (this.restOffset!==undefined) {
                this.root.translation_y=this.options.dock_dodge ? this.restOffset : 0;
                this.restOffset=undefined;
                // A gesture can interrupt intelligent hiding midway. Always
                // finish that travel rather than treating any offset as hidden.
                this.retracted=this.root.translation_y>=this.root.height+this.gap;
            }
            this.visibility();
        }
        if (fallback) this.releaseNative();
        else this.nativeDock();
    }

    toggleApps() {
        if (!Main.overview.visible) {
            this.gridFromDesktop=true;
            Main.overview.showApps();
        } else if (this.gridFromDesktop && this.adjustment?.value>1.5) {
            Main.overview.hide();
        } else {
            const toggle=Main.overview.dash.showAppsButton;
            toggle.checked=!toggle.checked;
        }
    }

    nativeDock() {
        if (!this.ready || (this.inOverview && !this.adjustment)) return;
        this.nativeMonitor=this.monitor?.index;
        for (const actor of Main.layoutManager.uiGroup.get_children()) {
            if (actor.name !== 'dashtodockContainer' || this.hidden.has(actor)) continue;
            if ((actor.monitorIndex ?? Main.layoutManager.primaryIndex)!==this.monitor?.index) continue;
            const visible = actor.visible;
            const id = actor.connect('destroy',()=>this.hidden.delete(actor));
            // Ubuntu Dock can be shown again after initial allocation. Keep
            // only the corresponding actor hidden while we own the desktop.
            const guard = actor.connect('notify::visible',()=>{
                if (actor.visible && this.hidden.has(actor))
                    actor.hide();
            });
            this.hidden.set(actor,{id,guard,visible});
            actor.hide();
        }
    }

    refresh() {
        if (this.destroyed) return;
        if (this.dragging) {
            this.deferredRefresh=true;
            return;
        }
        if (this.pending) return;
        this.pending = GLib.idle_add(GLib.PRIORITY_DEFAULT_IDLE,()=>{
            this.pending = 0;
            try { this.build(); } catch (error) {
                this.clear();
                console.error('Studio Dock reverted to native dock',error);
            }
            return GLib.SOURCE_REMOVE;
        });
    }

    releaseFocus() {
        if (this.focusSignals)
            for (const id of this.focusSignals) this.focus.disconnect(id);
        this.focusSignals=null;
        this.focus=null;
    }

    trackFocus() {
        this.releaseFocus();
        this.focus=global.display.focus_window;
        if (this.focus && this.options.dock_dodge) {
            this.focusSignals=['position-changed','size-changed','notify::minimized'].map(
                event=>this.focus.connect(event,()=>this.visibility()));
        }
        this.visibility();
    }

    visibility() {
        if (!this.root || this.inOverview || !this.options.dock_dodge) return;
        const frame=this.focus && !this.focus.minimized && !this.focus.skip_taskbar ?
            this.focus.get_frame_rect() : null;
        const occupied=overlaps(this.root,frame);
        const hide=occupied && !this.root.hover && !this.edge.hover && !this.dragging &&
            !this.menu?.isOpen && !this.root.contains(global.stage.key_focus ?? global.stage);
        if (this.hideTimer) GLib.Source.remove(this.hideTimer);
        this.hideTimer=0;
        const move=()=>{
            this.hideTimer=0;
            const target=hide ? this.root.height+this.gap : 0;
            if (hide===this.retracted && (this.root.translation_y===target ||
                this.root.get_transition('translation-y'))) return GLib.SOURCE_REMOVE;
            this.retracted=hide;
            this.root.ease({translation_y:target,
                duration:this.settings.get_boolean('enable-animations') ? (hide?220:145)*this.options.duration : 0,
                mode:Clutter.AnimationMode.EASE_OUT_CUBIC});
            return GLib.SOURCE_REMOVE;
        };
        if (hide) this.hideTimer=GLib.timeout_add(GLib.PRIORITY_DEFAULT,280,move);
        else move();
    }

    reorder(button,app,size) {
        const id=app.get_id();
        const order=()=>this.favorites.getFavorites().map(a=>a.get_id());
        const owner=this;
        button._delegate={
            owner, id,
            getDragActor:()=>app.create_icon_texture(size),
            getDragActorSource:()=>button.get_child(),
            handleDragOver(source) {
                return source.owner===owner ? DND.DragMotionResult.MOVE_DROP : DND.DragMotionResult.CONTINUE;
            },
            acceptDrop(source,_actor,x) {
                if (source.owner!==owner) return false;
                const ids=order();
                if (!ids.includes(source.id)) return false;
                const next=favoriteIndex(ids,source.id,id,x>button.width/2);
                if (next<0) return false;
                if (next!==ids.indexOf(source.id))
                    owner.favorites.moveFavoriteToPos(source.id,next);
                return true;
            },
        };
        const drag=DND.makeDraggable(button);
        drag.connect('drag-begin',()=>{
            this.hideLabel();
            this.dragging=true;
            this.aim(null);
            this.visibility();
        });
        drag.connect('drag-end',()=>{
            this.dragging=false;
            this.visibility();
            if (this.deferredRefresh) {
                this.deferredRefresh=false;
                this.refresh();
            }
        });
    }

    addWindow(menu,win,app,preview) {
        const title=win.get_title() || app.get_name();
        const actor=preview && !win.minimized && win.get_compositor_private();
        if (!actor || actor.width<=0 || actor.height<=0) {
            menu.addAction(title,()=>Main.activateWindow(win));
            return;
        }
        const row=new PopupMenu.PopupBaseMenuItem();
        const ratio=Math.min(160/actor.width,88/actor.height,1);
        const clone=new Clutter.Clone({source:actor,width:Math.round(actor.width*ratio),
            height:Math.round(actor.height*ratio),reactive:false});
        row.add_child(clone);
        row.add_child(new St.Label({text:title, y_align:Clutter.ActorAlign.CENTER,
            style:'max-width: 230px;'}));
        row.connect('activate',()=>Main.activateWindow(win));
        const unmanaged=win.connect('unmanaged',()=>row.destroy());
        row.connect('destroy',()=>win.disconnect(unmanaged));
        menu.addMenuItem(row);
    }

    updateTrash() {
        const icon = this.binIcon;
        if (!icon) return;
        this.trash.query_info_async('trash::item-count',Gio.FileQueryInfoFlags.NONE,0,null,(file,res)=>{
            try {
                const info = file.query_info_finish(res);
                if (icon===this.binIcon)
                    icon.icon_name = info.get_attribute_uint32('trash::item-count') ? 'user-trash-full' : 'user-trash';
            } catch { /* empty icon is a safe default */ }
        });
    }

    build() {
        const m = this.monitor;
        // A same-monitor replacement retains the existing native visibility
        // guard until its successor takes over. Fallbacks release it below.
        this.clear(Boolean(m && this.nativeMonitor===m.index));
        if (!m) {
            this.releaseNative();
            return;
        }
        const opts = this.options;
        const light = this.settings.get_string('color-scheme') === 'prefer-light';
        const pinned = this.favorites.getFavorites();
        const running = this.apps.get_running();
        const apps = [...new Set([...pinned,...running])];
        const files = this.apps.lookup_app('org.gnome.Nautilus.desktop');
        if (files && !apps.includes(files)) apps.unshift(files);
        const rows = apps.map(app=>({app, label:app.get_name()}));
        const downloads = GLib.get_user_special_dir(GLib.UserDirectory.DIRECTORY_DOWNLOAD)
            ?? GLib.build_filenamev([GLib.get_home_dir(),'Downloads']);
        if (downloads) rows.push({icon:'folder-download',label:'Downloads',uri:Gio.File.new_for_path(downloads).get_uri()});
        rows.push({icon:'user-trash',label:'Trash',uri:'trash:///'});
        if (opts.dock_show_apps!==false)
            rows.push({grid:true,icon:'view-app-grid-symbolic',label:'Show Apps'});
        // Observe apps even when this monitor falls back to its native dock:
        // the owner still publishes geometry for every ready secondary dock.
        if (this.owner===this)
            for (const app of apps)
                this.appSignals.push([app,app.connect('windows-changed',()=>this.queueTargets())]);
        const unit = St.ThemeContext.get_for_stage(global.stage).scale_factor;
        const sizing = dockSize(m.width,rows.length,opts.icon_size,unit);
        if (!sizing) {
            this.releaseNative();
            return; // Keep the native dock when scaled items cannot fit.
        }
        const {pitch,size,width,height,room} = sizing;
        this.iconSize=size;
        this.pitch=pitch;
        this.room=room;
        this.center = m.x+m.width/2;
        const root = new St.Widget({name:'studio-dock',reactive:true,track_hover:true,opacity:0,
            layout_manager:new Clutter.FixedLayout(),width,height});
        root.set_pivot_point(0.5,1);
        this.root = root;
        this.gap=9*unit;
        this.retracted=false;
        root.set_position(Math.round(this.center-width/2),m.y+m.height-height-9*unit);
        this.margin = Math.max(0, Math.floor(Math.min(this.room/2,pitch*1.3*(opts.magnification-1))));
        this.baseWidth=width;
        const plate = new St.Widget({width,height,reactive:false,
            style:'border-radius: 22px; background-color: '+(light?'#e3e6ef;':'#292b38;')});
        root.add_child(plate);
        this.plate=plate;
        if (opts.glass_dock && !St.Settings.get().high_contrast) {
            this.lens = new Lens(opts,light);
            this.lens.inset=this.margin;
            plate.set_position(-this.margin,0);
            plate.set_width(width+2*this.margin);
            plate.add_effect(this.lens);
        }
        this.menuManager = new PopupMenu.PopupMenuManager(root);
        for (const [i,row] of rows.entries()) {
            const button = new St.Button({reactive:true,can_focus:true,track_hover:true,
                accessible_name:row.label, width:pitch,height, button_mask:St.ButtonMask.ONE});
            const icon = row.app ? row.app.create_icon_texture(size) :
                new St.Icon({icon_name:row.icon,icon_size:size});
            if (row.uri==='trash:///') this.binIcon=icon;
            if (row.grid) {
                this.showApps=button;
                icon.icon_size=Math.round(size*0.76);
                button.add_style_class_name('studio-grid');
                if (light) button.add_style_class_name('light');
            }
            button.set_child(icon);
            button.set_position(8*unit+i*pitch,0);
            button.set_pivot_point(0.5,1);
            root.add_child(button);
            const item = {button,app:row.app,scale:{value:1,velocity:0},dx:{value:0,velocity:0}};
            this.items.push(item);
            button.connect('notify::hover',()=>{
                if (button.hover) this.requestLabel(button,row.label);
                else if (this.labelButton===button) this.hideLabel();
            });
            if (row.app && running.includes(row.app)) {
                item.dot = new St.Widget({width:4*unit,height:4*unit,
                    style:'border-radius: 2px; background-color: '+(light?'#21212c;':'white;')});
                item.dot.set_position(button.x+(pitch-4*unit)/2,height-7*unit);
                root.add_child(item.dot);
            }
            if (i===apps.length) {
                const line = new St.Widget({width:unit,height:size*0.72,style:'background-color: rgba(150,150,150,0.65);'});
                line.set_position(button.x,(height-line.height)/2);
                root.add_child(line);
                item.line=line;
            }
            button.connect('clicked',()=>{
                this.hideLabel();
                if (opts.bounce && this.settings.get_boolean('enable-animations')) {
                    icon.ease({translation_y:-10*unit,duration:110,mode:Clutter.AnimationMode.EASE_OUT_QUAD,
                        onComplete:()=>icon.ease({translation_y:0,duration:230,mode:Clutter.AnimationMode.EASE_OUT_BOUNCE})});
                }
                if (row.grid) {
                    this.toggleApps();
                    return;
                }
                if (this.inOverview) Main.overview.hide();
                if (row.app) row.app.activate();
                else Gio.AppInfo.launch_default_for_uri_async(row.uri,global.create_app_launch_context(0,-1),null,(_,res)=>{
                    try { Gio.AppInfo.launch_default_for_uri_finish(res); }
                    catch { Main.notify('Studio Dock','Could not open '+row.label); }
                });
            });
            if (row.app) button.connect('button-press-event',(_,event)=>{
                if (event.get_button()!==3) return Clutter.EVENT_PROPAGATE;
                this.contextMenu(row.app,button);
                return Clutter.EVENT_STOP;
            });
            if (row.app) button.connect('key-press-event',(_,event)=>{
                const key=event.get_key_symbol();
                if (key!==Clutter.KEY_Menu && !(key===Clutter.KEY_F10 &&
                    (event.get_state() & Clutter.ModifierType.SHIFT_MASK)))
                    return Clutter.EVENT_PROPAGATE;
                this.contextMenu(row.app,button);
                return Clutter.EVENT_STOP;
            });
            if (opts.dock_reorder && pinned.includes(row.app))
                this.reorder(button,row.app,size);
            button.connect('key-focus-in',()=>{
                this.visibility();
                this.aim((i-(rows.length-1)/2)*pitch);
                this.requestLabel(button,row.label,true);
            });
            button.connect('key-focus-out',()=>{
                if (this.labelButton===button) this.hideLabel();
                this.aim(null);
                this.visibility();
            });
        }
        this.label=new St.Label({visible:false,reactive:false,style_class:'studio-caption'});
        root.add_child(this.label);
        this.updateTrash();
        root.connect('motion-event',(_,event)=>{
            if (!this.dragging) this.aim((event.get_coords()[0]-this.center)/root.scale_x);
            return Clutter.EVENT_PROPAGATE;
        });
        root.connect('notify::hover',()=>{ if (!root.hover) this.aim(null); this.visibility(); });
        // Consume mapping/allocation synchronously: a later relayout may
        // invalidate has_allocation() before an idle callback sees it. A mapped
        // root with nonzero geometry is enough to hand off; opacity keeps the
        // first frame hidden until the native dock's guard is installed.
        const handoff=()=>{
            if (this.root!==root || this.ready || !root.mapped ||
                root.width<=0 || root.height<=0 || !this.items.length) return;
            this.ready=true;
            this.nativeDock();
            root.opacity=255;
            this.queueTargets();
        };
        root.connect('notify::mapped',handoff);
        root.connect('notify::allocation',handoff);

        if (opts.dock_dodge) {
            this.edge=new St.Widget({reactive:true,track_hover:true,x:root.x,
                y:m.y+m.height-2*unit,width,height:2*unit});
            this.edge.connect('notify::hover',()=>this.visibility());

            this.trackFocus();
        }
        this.syncChrome();
        if (this.edge) Main.layoutManager.addChrome(this.edge,{trackFullscreen:false});
        Main.layoutManager.addChrome(root,{affectsStruts:!opts.dock_dodge,trackFullscreen:false});
        Main.ctrlAltTabManager.addGroup(root,'Studio Dock','view-grid-symbolic',{
            focusCallback:()=>this.items[0]?.button.grab_key_focus(),
        });
        handoff();
    }

    hideLabel() {
        if (this.labelTimer) GLib.Source.remove(this.labelTimer);
        this.labelTimer=0;
        this.labelButton=null;
        this.label?.hide();
    }

    requestLabel(button,text,keyboard=false) {
        this.hideLabel();
        if (!this.root || this.dragging || this.menu?.isOpen) return;
        this.labelButton=button;
        this.labelTimer=GLib.timeout_add(GLib.PRIORITY_DEFAULT,keyboard ? 1 : 260,()=>{
            this.labelTimer=0;
            if (!this.root?.mapped || !this.label || this.labelButton!==button)
                return GLib.SOURCE_REMOVE;
            this.label.text=text;
            this.label.show();
            this.positionLabel();
            return GLib.SOURCE_REMOVE;
        });
    }

    positionLabel() {
        if (!this.label?.visible || !this.labelButton) return;
        const button=this.labelButton;
        const [,width]=this.label.get_preferred_width(-1);
        const [,height]=this.label.get_preferred_height(width);
        const limit=(this.monitor.width-this.baseWidth)/2-this.gap;
        const x=button.x+button.translation_x+(this.pitch-width)/2;
        const lift=Math.max(0,(button.scale_x-1)*this.root.height-this.gap);
        this.label.set_position(Math.round(Math.max(-limit,Math.min(x,this.baseWidth+limit-width))),
            -Math.round(height+lift+this.gap));
    }

    contextMenu(app,button) {
        this.hideLabel();
        this.menu?.destroy();
        const menu = new PopupMenu.PopupMenu(button,0.5,St.Side.BOTTOM);
        this.menu=menu;
        Main.uiGroup.add_child(menu.actor);
        menu.actor.hide();
        this.menuManager.addMenu(menu);
        menu.connect('open-state-changed',()=>this.visibility());
        // GNOME clears the pressed state after activate() returns. Keep
        // rows alive through that callback and the box pointer animation.
        let cleanup=0;
        menu.connect('menu-closed',()=>{
            if (cleanup) return;
            cleanup=GLib.idle_add(GLib.PRIORITY_DEFAULT_IDLE,()=>{
                cleanup=0;
                if (!menu.isOpen) menu.removeAll();
                return GLib.SOURCE_REMOVE;
            });
        });
        menu.connect('destroy',()=>{
            if (cleanup) GLib.Source.remove(cleanup);
            cleanup=0;
        });
        const windows=app.get_windows();
        for (const [index,win] of windows.entries())
            this.addWindow(menu,win,app,this.options.dock_previews && index<3);
        if (app.can_open_new_window())
            menu.addAction('New Window',()=>app.open_new_window(-1));
        if (app.get_windows().length)
            menu.addAction('Quit',()=>app.request_quit());
        if (!app.is_window_backed()) {
            const id=app.get_id();
            const pinned=this.favorites.isFavorite(id);
            menu.addAction(pinned?'Unpin':'Pin to Dock',()=>pinned ?
                this.favorites.removeFavorite(id) : this.favorites.addFavorite(id));
        }
        menu.open();
    }

    aim(x) {
        if (!this.root?.get_stage()) return;
        if (!this.settings.get_boolean('enable-animations')) x=null;
        if (this.lastAim===x) return;
        this.lastAim=x;
        this.targets=layout(this.items.length,this.pitch,x,this.options.magnification,this.room);
        if (this.timeline) return;
        if (x===null && this.items.every(i=>i.scale.value===1 && i.dx.value===0)) return;
        const timeline = new Clutter.Timeline({actor:this.root,duration:1000,repeat_count:-1});
        this.timeline=timeline;
        let last=GLib.get_monotonic_time();
        timeline.connect('new-frame',()=>{
            const now=GLib.get_monotonic_time();
            const dt=Math.min(0.05,(now-last)/1e6);
            last=now;
            let moving=false, spread=0;
            let weight=0, center=0;
            for (const [i,item] of this.items.entries()) {
                moving=step(item.scale,this.targets[i].scale,dt,this.options.duration)||moving;
                moving=step(item.dx,this.targets[i].dx,dt,this.options.duration)||moving;
                const growth=Math.max(0,item.scale.value-1);
                spread=Math.max(spread,Math.abs(item.dx.value)+growth*this.pitch/2);
                weight+=growth;
                center+=growth*(item.button.x+this.pitch/2+item.dx.value-this.baseWidth/2);
                item.button.set_scale(item.scale.value,item.scale.value);
                item.button.translation_x=item.dx.value;
                if (item.dot) item.dot.translation_x=item.dx.value;
                if (item.line) item.line.translation_x=item.dx.value-(item.scale.value-1)*this.pitch/2;
            }
            this.positionLabel();
            this.publishTargets();
            const extra=Math.min(this.margin,spread);
            if (this.lens && !this.lens.failed) {
                this.lens.inset=this.margin-extra;
                this.lens.focusX=weight ? center/weight : 0;
                this.lens.intensity=Math.min(1,weight*1.5);
                this.plate.queue_redraw();
            } else {
                this.plate.set_position(-extra,0);
                this.plate.set_width(this.baseWidth+2*extra);
            }
            if (!moving) {
                timeline.stop();
                this.timeline=null;
            }
        });
        timeline.start();
    }

    releaseNative() {
        for (const [actor,{id,guard,visible}] of this.hidden) {
            actor.disconnect(guard);
            actor.disconnect(id);
            actor.visible=visible;
        }
        this.hidden.clear();
        this.nativeMonitor=null;
    }

    clear(keepNative=false) {
        for (const [app,id] of this.appSignals) app.disconnect(id);
        this.appSignals=[];
        this.windowItems=null;
        this.lastAim=undefined;
        this.queueTargets();
        this.hideLabel();
        this.label=null;
        this.ready=false;
        this.inOverview=false;
        this.restOffset=undefined;
        this.showApps=null;
        if (!keepNative) this.releaseNative();
        const oldRoot=this.root;
        this.root=null;
        if (this.hideTimer) GLib.Source.remove(this.hideTimer);
        this.hideTimer=0;
        this.releaseFocus();
        this.edge?.destroy();
        this.edge=null;
        this.menu?.destroy();
        this.menu=null;
        this.timeline?.stop();
        this.timeline=null;
        this.binIcon=null;
        this.lens=null;
        this.items=[];
        oldRoot?.destroy();
        this.menuManager=null;
    }

    destroy() {
        if (this.destroyed) return;
        this.destroyed=true;
        for (const dock of this.secondary) dock.destroy();
        this.secondary=[];
        if (this.targetIdle) GLib.Source.remove(this.targetIdle);
        for (const win of this.targetsByWindow.keys()) this.releaseTarget(win);
        if (this.pending) GLib.Source.remove(this.pending);
        this.pending=0;
        for (const [obj,id] of this.signals) obj.disconnect(id);
        this.signals=[];
        this.trashMonitor?.cancel();
        this.clear();
    }
}

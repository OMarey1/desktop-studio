"""A native interface. Desktop writes happen only behind explicit action buttons."""
from copy import deepcopy
import json
import threading

import gi
gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gdk, Gio, GLib, Gtk, Pango

from .catalog import APP_ID, FEATURES, SLIDERS, profile
from .catalog import preset, aurora
from . import __version__
from .recovery import trial, export_backup, replace
from .landscape import landscape
from gi.repository import GdkPixbuf
import time

CSS = """
.studio-title { font-size: 30px; font-weight: 750; letter-spacing: -0.7px; }
.studio-kicker { color: @accent_color; font-size: 11px; font-weight: 800; letter-spacing: 1.8px; }
.studio-summary { font-size: 14px; }
.studio-bottom { padding: 14px 22px; border-top: 1px solid alpha(@window_fg_color, 0.09); }
.studio-backup { padding: 14px 18px; border-radius: 14px; background: alpha(@accent_bg_color, 0.10); }
.studio-preview { border-radius: 16px; padding: 20px; background: linear-gradient(135deg, #252037, #40314e); color: #f2ebff; }
.studio-preview label { color: #f2ebff; }
.studio-preview .dim-label { color: #cbbde0; }
.studio-caption { padding: 12px 22px; border-radius: 18px; background: rgba(18,20,39,.85); color: white; }
.studio-dot { color: #b797ed; }
.studio-feature-status { font-size: 11px; }
"""


def label(text, css=None, wrap=False):
    widget = Gtk.Label(label=text, xalign=0, wrap=wrap)
    if css:
        widget.add_css_class(css)
    return widget


class StudioApp(Adw.Application):
    def __init__(self, engine):
        super().__init__(application_id=APP_ID)
        self.engine = engine
        self.window = None

    def do_activate(self):
        if self.window is None:
            self.window = StudioWindow(self, self.engine)
        self.window.present()


class StudioWindow(Adw.ApplicationWindow):
    def __init__(self, app, engine):
        super().__init__(application=app,title="Desktop Studio",default_width=1020,default_height=790)
        self.engine = engine
        self.busy = self.suppress_changes = False
        self.staged = engine.read_state()["applied"]
        self.switches,self.scales,self.states,self.slider_labels = {},{},{},{}
        provider = Gtk.CssProvider()
        provider.load_from_string(CSS+"""
        .studio-nav {background: alpha(@window_fg_color,.035);padding:12px;}
        .studio-nav row {padding:13px 12px;border-radius:10px;}
        .studio-nav row:selected {background:alpha(@accent_bg_color,.17);color:@accent_color;}
        .studio-photo {border-radius:18px;}
        .studio-island {background:rgba(255,255,255,.35);padding:7px 12px;border-radius:15px;border:1px solid rgba(255,255,255,.45);}
        """)
        Gtk.StyleContext.add_provider_for_display(self.get_display(),provider,600)
        root = Gtk.Box(orientation=1)
        self.set_content(root)
        header = Adw.HeaderBar()
        header.set_title_widget(Adw.WindowTitle(title="Desktop Studio",subtitle=f"Ubuntu GNOME  •  {__version__}"))
        lookup = Gtk.SearchEntry(placeholder_text="Find a setting",width_request=190)
        header.pack_start(lookup)
        root.append(header)
        self.body = Gtk.Box(vexpand=True)
        root.append(self.body)
        nav = Gtk.ListBox(css_classes=["studio-nav"],width_request=196)
        self.nav = nav
        self.body.append(nav)
        self.body.append(Gtk.Separator(orientation=1))
        self.stack = Gtk.Stack(hexpand=True,transition_type=Gtk.StackTransitionType.CROSSFADE)
        self.body.append(self.stack)
        self.pages = {}
        self.feature_rows = {}
        for key,name,icon in (("overview","Overview","view-grid"),("appearance","Appearance","applications-graphics"),
                              ("dock","Studio Dock","view-app-grid"),("glass","Liquid Glass","weather-clear"),("motion","Motion","media-playback-start"),
                              ("productivity","Productivity","system-search"),("recovery","Recovery","document-revert")):
            line = Gtk.Box(spacing=12)
            line.append(Gtk.Image.new_from_icon_name(icon+"-symbolic"))
            line.append(label(name))
            nav.append(line)
            scroll = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER)
            page = Gtk.Box(orientation=1,spacing=16,margin_top=22,margin_bottom=24,margin_start=28,margin_end=28)
            scroll.set_child(page)
            self.pages[key] = page
            self.stack.add_named(scroll,key)
            page.append(label(name,"studio-title"))
        nav.connect("row-selected",lambda _,r:self.stack.set_visible_child_name(list(self.pages)[r.get_index()]))
        nav.select_row(nav.get_row_at_index(0))
        overview = self.pages["overview"]
        self.current = label("","dim-label",True)
        overview.append(self.current)
        self.photo = Gtk.Picture(css_classes=["studio-preview"],content_fit=Gtk.ContentFit.COVER,can_shrink=True,height_request=235)
        frame = Gtk.Overlay(child=self.photo,overflow=Gtk.Overflow.HIDDEN,css_classes=["studio-photo"])
        self.island = Gtk.Box(spacing=10,halign=Gtk.Align.CENTER,valign=Gtk.Align.END,margin_bottom=12,css_classes=["studio-island"])
        for name in ("org.gnome.Nautilus","org.gnome.Calendar","org.gnome.TextEditor","org.gnome.Calculator","org.gnome.Settings"):
            self.island.append(Gtk.Image(icon_name=name,pixel_size=32))
        self.caption = label("", "title-2")
        self.caption.set_halign(Gtk.Align.CENTER)
        self.caption.set_valign(Gtk.Align.CENTER)
        self.caption.add_css_class("studio-caption")
        frame.add_overlay(self.caption)
        frame.add_overlay(self.island)
        overview.append(frame)
        self.selector = Adw.ComboRow(title="Profile",model=Gtk.StringList.new(["Original Ubuntu","Golden Gate","Golden Gate Lite","Custom","Aurora"]))
        group = Adw.PreferencesGroup()
        group.add(self.selector)
        overview.append(group)
        self.selector.connect("notify::selected",self.choose)
        self.selection_label = label("","dim-label")
        overview.append(self.selection_label)
        self.health = label("","studio-backup",True)
        overview.append(self.health)
        self.pages["appearance"].append(label("Reopen apps after changing styles. Menu bar styling may require a new login.","dim-label",True))
        self.pages["motion"].append(label("Legacy motion extensions may cause Shell errors. Keep Ubuntu Dock for stability. Native three-finger overview and workspace gestures stay enabled on supported touchpads.","dim-label",True))
        self.pages["glass"].append(label("Studio Dock uses its own lens. Other surfaces use experimental Blur my Shell.","dim-label",True))
        self.pages["productivity"].append(label("Search uses a free shortcut, preferring Super + /. Desktop widgets may require a new login.","dim-label",True))
        self.pages["dock"].append(label("All displays shares favorites across screens. Turn it off for a primary-only dock. Ubuntu Dock stays installed for recovery.","dim-label",True))
        dock_keys = ("studio_dock","glass_dock","bounce","dock_dodge","dock_previews","dock_reorder","dock_show_apps","dock_all_monitors")
        for section in ("dock","appearance","glass","motion","productivity"):
            group = Adw.PreferencesGroup()
            self.pages[section].append(group)
            rows = dock_keys if section=="dock" else FEATURES
            for key in rows:
                name,description,category = FEATURES[key]
                if ("dock" if key in dock_keys else category) != section:
                    continue
                row = Adw.ActionRow(title=name,subtitle=description)
                self.feature_rows[key] = row
                self.states[key] = label("","caption")
                row.add_suffix(self.states[key])
                toggle = Gtk.Switch(valign=Gtk.Align.CENTER)
                row.add_suffix(toggle)
                row.set_activatable_widget(toggle)
                group.add(row)
                self.switches[key] = toggle
                toggle.connect("notify::active",self.edit,key)
            for key,(name,low,high,step,dependency) in SLIDERS.items():
                if ("glass" if dependency=="glass" else "dock") != section:
                    continue
                row = Adw.ActionRow(title=name)
                scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL,low,high,step)
                scale.set_size_request(210,-1)
                row.add_suffix(scale)
                self.slider_labels[key] = label("")
                self.slider_labels[key].set_width_chars(7)
                row.add_suffix(self.slider_labels[key])
                group.add(row)
                self.scales[key] = scale
                scale.connect("value-changed",self.edit,None,key)
        def find_setting(entry):
            q = entry.get_text().strip().casefold()
            first = None
            for key,(name,description,category) in FEATURES.items():
                if q and q in (name+" "+description).casefold():
                    self.feature_rows[key].add_css_class("studio-backup")
                    first = first or ("dock" if key in dock_keys else category)
                else:
                    self.feature_rows[key].remove_css_class("studio-backup")
            if first:
                nav.select_row(nav.get_row_at_index(list(self.pages).index(first)))
        lookup.connect("search-changed", find_setting)
        lookup.connect("stop-search",lambda entry:entry.set_text(""))
        self.city = Adw.EntryRow(title="Weather city")
        group.add(self.city)
        if engine.extra and engine.extra.city.exists():
            self.city.set_text(engine.extra.city.read_text())
        recovery = self.pages["recovery"]
        from .diagnostics import doctor
        info = doctor(engine)
        recovery.append(label("GNOME "+info["shell"]+"   •   "+("Wayland" if info["wayland"] else "Check session type")+"   •   Backup "+info["backup"],"heading",True))
        missing = [k for k,v in info["tools"].items() if not v]
        if missing:
            recovery.append(label("Missing tools   "+" · ".join(missing),"dim-label",True))
        self.history = label("","studio-backup",True)
        recovery.append(self.history)
        recovery.append(label("Emergency restore from a terminal or text console","heading"))
        cmd = label("~/.local/bin/restore-desktop","monospace")
        cmd.set_selectable(True)
        recovery.append(cmd)
        recovery.append(label(str(engine.original),"dim-label",True))
        recovery.append(label("Undo uses the latest restore point. Backups and conflict copies stay in the Desktop Studio state folder.","dim-label",True))
        self.buttons = {}
        def button(box,key,title,style=None):
            b = Gtk.Button(label=title)
            if style:
                b.add_css_class(style)
            b.connect("clicked",lambda _:self.perform(key))
            self.buttons[key] = b
            box.append(b)
        button(recovery,"export","Export recovery archive")
        button(recovery,"recover","Recover interrupted operation")
        footer = Gtk.Box(orientation=1,spacing=10,css_classes=["studio-bottom"])
        root.append(footer)
        self.message = label("Timed previews skip Studio Dock, shortcuts and changes that require a login.","dim-label",True)
        footer.append(self.message)
        bar = Gtk.Box(spacing=8)
        footer.append(bar)
        for key,title in (("restore","Restore original"),("undo","Undo last change"),("try","Try for 60 seconds"),("cancel","Revert"),("keep","Keep changes")):
            button(bar,key,title)
        bar.append(Gtk.Box(hexpand=True))
        button(bar,"all","Apply all")
        button(bar,"apply","Apply selected","suggested-action")
        self.connect("close-request",lambda *_:self.busy)
        self.sync_widgets()
        self.refresh()
        self.timer = GLib.timeout_add_seconds(1,self.tick)
        self.connect("destroy",lambda *_:GLib.source_remove(self.timer))

    def choose(self,row,_):
        if self.suppress_changes:
            return
        state = self.engine.read_state()
        self.staged = [profile(),preset(),preset(True),state.get("custom",state["preferences"]),aurora()][row.get_selected()]
        self.sync_widgets()

    def edit(self,widget,_,key):
        if self.suppress_changes:
            return
        if key in FEATURES:
            self.staged["features"][key] = widget.get_active()
            if key=="studio_dock" and not widget.get_active() and not self.switches["animated_dock"].get_active():
                # A dock-only switch-off must not activate Blur my Shell instead.
                self.switches["glass_dock"].set_active(False)
                self.switches["bounce"].set_active(False)
            if key=="studio_dock" and not widget.get_active():
                for option in ("dock_dodge","dock_previews","dock_reorder","dock_show_apps","dock_all_monitors"):
                    self.switches[option].set_active(False)
            if key in ("studio_dock","animated_dock") and widget.get_active():
                other = "studio_dock" if key=="animated_dock" else "animated_dock"
                self.switches[other].set_active(False)
        else:
            self.staged["sliders"][key] = round(widget.get_value(),3)
        self.update_controls()

    def sync_widgets(self):
        self.suppress_changes = True
        for key,w in self.switches.items():
            w.set_active(self.staged["features"][key])
        for key,w in self.scales.items():
            w.set_value(self.staged["sliders"][key])
        self.update_controls()

    def update_controls(self):
        f = self.staged["features"]
        self.suppress_changes = True
        self.selector.set_selected(0 if not any(f.values()) else 1 if self.staged==preset() else 2 if self.staged==preset(True) else 4 if self.staged==aurora() else 3)
        self.suppress_changes = False
        self.selection_label.set_label(f"{sum(f.values())} of {len(f)} features selected   •   Apply all loads Golden Gate with optional overrides off")
        for key,(_,_,_,_,dep) in SLIDERS.items():
            self.scales[key].set_sensitive(any(f[k] for k in f if k.startswith("glass_")) if dep=="glass" else f[dep] or f["studio_dock"])
            v = self.staged["sliders"][key]
            self.slider_labels[key].set_text(f"{int(v)} px" if key=="icon_size" else f"{v:g}×" if key=="magnification" else f"{v:.0%}")
        self.island.set_visible(f["animated_dock"] or f["studio_dock"])
        self.caption.set_label("Studio Dock" if f["studio_dock"] else "Studio Search" if f["search"] else
                               "Animated dock" if f["animated_dock"] else
                               "Original Ubuntu" if not any(f.values()) else "Custom desktop")
        self.caption.set_visible(not f["wallpaper"])
        self.feature_rows["glass_dock"].set_subtitle("First-party GPU lens with opaque fallback" if f["studio_dock"]
            else "Legacy mode uses Blur my Shell. Select Studio Dock for the first-party lens.")
        for key in ("dock_dodge","dock_previews","dock_reorder","dock_show_apps","dock_all_monitors"):
            self.feature_rows[key].set_sensitive(f["studio_dock"])
        self.city.set_sensitive(f["weather"])
        self.update_labels()

        if getattr(self,"last_photo",None)!=f["wallpaper"]:
            self.last_photo = f["wallpaper"]
            if not f["wallpaper"]:
                self.photo.set_paintable(None)
                if self.engine.extra:
                    bg = Gio.Settings.new("org.gnome.desktop.background")
                    key = "picture-uri-dark" if Adw.StyleManager.get_default().get_dark() else "picture-uri"
                    uri = bg.get_string(key)
                    if uri.startswith("file:"):
                        self.photo.set_file(Gio.File.new_for_uri(uri))
                return
            loader = GdkPixbuf.PixbufLoader.new_with_type("svg")
            loader.set_size(1200,675)
            loader.write(landscape(Adw.StyleManager.get_default().get_dark()).encode())
            loader.close()
            self.photo.set_paintable(Gdk.Texture.new_for_pixbuf(loader.get_pixbuf()))

    def update_labels(self):
        if not hasattr(self,"last_status"):
            return
        for key,status in self.last_status["features"].items():
            enabled=self.staged["features"][key]
            if enabled!=self.last_status["applied"]["features"][key]:
                status="Will enable" if enabled else "Will disable"
            self.states[key].set_text(status)

    def tick(self):
        if self.busy:
            return True
        path = self.engine.directory/"trial.json"
        if path.exists():
            try:
                seconds = int(json.loads(path.read_text())["until"]-time.time()+1)
                self.buttons["keep"].set_label(f"Keep changes ({max(0,seconds)}s)")
                if seconds < -2:
                    self.perform("cancel")
            except FileNotFoundError:
                pass
        elif self.buttons["keep"].get_visible():
            self.message.set_text("Preview ended.")
            self.refresh()
        return True

    def refresh(self):
        status = self.engine.status()
        state = self.engine.read_state()
        active = state["applied"]
        name = "Original Ubuntu" if not any(active["features"].values()) else "Golden Gate" if active==preset() else "Golden Gate Lite" if active==preset(True) else "Aurora" if active==aurora() else "Custom"
        shortcut = state["expected"].get("/org/gnome/settings-daemon/plugins/media-keys/custom-keybindings/desktop-studio/binding","")
        shortcut = shortcut.strip("'").replace("<Super>","Super + ").replace("<Shift>","Shift + ").replace("slash","/")
        self.current.set_text("Applied profile  ·  "+name+("    •    Search   "+shortcut if shortcut else "")+("    •    Login required" if status["pending"] else ""))
        self.last_status=status
        self.update_labels()
        backup = status["backup"]
        health = "Backup integrity error" if backup=="integrity-error" else "Original backup verified   •   "+backup[:10] if backup else "Your original desktop will be saved before the first change."
        self.health.set_text(health)
        history = []
        for p in sorted((self.engine.directory/"operations").glob("*/history.json"),key=lambda p:p.stat().st_mtime,reverse=True):
            h = json.loads(p.read_text())
            history.append(h["created"][:16].replace("T","  ")+" UTC     "+h["operation"].capitalize())
        self.history.set_text("\n".join([health,"",*history]))
        preview = (self.engine.directory/"trial.json").exists()
        for k,b in self.buttons.items():
            b.set_sensitive(not preview or k in ("keep","cancel","restore"))
            b.set_visible(preview if k in ("keep","cancel") else not preview if k=="try" else True)
        self.buttons["undo"].set_sensitive(not preview and bool(state.get("undo")))
        self.buttons["recover"].set_sensitive(status["recovery_required"])
        self.buttons["export"].set_sensitive(bool(backup) and not preview)
        if status["pending"]:
            self.message.set_text("Log out and back in, then click Apply selected to finish activating extensions.")

    def perform(self,action):
        if self.busy:
            return
        if action in ("all","apply") and self.engine.extra:
            from .diagnostics import plan
            try:
                changes = plan(self.engine, preset() if action=="all" else self.staged)
            except Exception as exc:
                self.message.set_text(str(exc))
                return
            if changes["blocked"]:
                self.message.set_text("Finish the preview or recover the interrupted operation first.")
                return
            lines = []
            for name, values in changes.items():
                if not values:
                    continue
                if name in ("enable","disable"):
                    values = [FEATURES[key][0] for key in values]
                if isinstance(values, list):
                    values = "\n".join("  • "+v for v in values)
                lines.append(name.replace("_"," ").title()+"\n"+str(values))
            dialog = Adw.AlertDialog(heading="Review desktop changes")
            details = label("\n\n".join(lines) or "No profile differences.",None,True)
            details.set_selectable(True)
            dialog.set_extra_child(Gtk.ScrolledWindow(child=details, min_content_height=240,
                                                       hscrollbar_policy=Gtk.PolicyType.NEVER))
            dialog.add_response("cancel","Cancel")
            dialog.add_response("confirm","Apply")
            dialog.set_close_response("cancel")
            dialog.connect("response",lambda _,r: self.run_action(action) if r=="confirm" else None)
            dialog.present(self)
            return
        self.run_action(action)

    def run_action(self, action):
        self.busy = True
        self.get_content().set_sensitive(False)
        self.message.set_text("Working…")
        value = preset() if action=="all" else deepcopy(self.staged)
        city = self.city.get_text().strip()
        e = self.engine
        def worker():
            try:
                if action in ("apply","all"):
                    if e.extra and value["features"]["weather"]:
                        if not city:
                            raise ValueError("Enter a weather city first.")
                        replace(e.extra.city,city.encode())
                    result = e.apply(value) if any(value["features"].values()) else e.restore_original()
                elif action=="export":
                    result = {"message":export_backup(e)}
                elif action in ("keep","cancel","try"):
                    result = trial(e,value,"start" if action=="try" else action)
                else:
                    result = {"restore":e.restore_original,"recover":e.recover,"undo":e.undo}[action]()
                GLib.idle_add(self.complete,action,result["message"],False)
            except Exception as exc:
                GLib.idle_add(self.complete,action,str(exc),True)
        threading.Thread(target=worker,daemon=True).start()

    def complete(self,action,text,error):
        self.busy = False
        self.get_content().set_sensitive(True)
        if not error and action in ("restore","undo","apply","all","recover"):
            self.staged = self.engine.read_state()["applied"]
            self.sync_widgets()
        self.refresh()
        self.message.set_text(text)
        return False

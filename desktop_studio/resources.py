"""Additional resources introduced by the Golden Gate profiles."""
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tarfile
import tempfile
import time

from gi.repository import Gio, GLib
from .assets import atomic_json
from .platform import variant
from .recovery import checksum, file_state, restore_files, replace, seal, verify

WIDGET = "bay-desktop@desktop-studio.local"
PACKAGES = {
    "theme": ("tahoe.xz", "https://raw.githubusercontent.com/vinceliuice/MacTahoe-gtk-theme/1e45e19f510edb8cde18fa84d6cd5319f60b086b/release/MacTahoe-Dark-solid.tar.xz","b9d5f08b576bfaddac99b6cc80421e93f67ab75c6eddf258587483c110a088be"),
    "cursor": ("cursor.xz","https://github.com/ful1e5/apple_cursor/releases/download/v2.0.1/macOS.tar.xz","9c6e5e13b068ce51a9e90a9abd6ce232ec7d25d4ceb05aa8ac76efbb99c76762"),
    "font": ("Inter.ttf","https://raw.githubusercontent.com/rsms/inter/353b61b9f4430d5f420d56605a6e7993e0941470/docs/font-files/InterVariable.ttf","4989b125924991b90d05b2d16e0e388c48f7d5bb8b30539bbf9c755278d0ccaf")
}
I = "/org/gnome/desktop/interface/"
BG = "/org/gnome/desktop/background/"
MEDIA = "/org/gnome/settings-daemon/plugins/media-keys/custom-keybindings"
BIND = MEDIA + "/desktop-studio/"
THEME = "StudioBay"
HERE = Path(__file__).parent
WIDGETS = ("clock","calendar","weather","panel_style","studio_dock")
SHELL_METADATA = {"name":"Desktop Studio • Bay","description":"Panel and desktop widgets",
                  "uuid":WIDGET,"shell-version":["50"],"version":2}
MODULES = ("extension.js","stylesheet.css","dock.js","motion.js","lens.js")


class Resources:
    def __init__(self, engine):
        self.engine = engine
        self.platform = engine.platform
        self.assets = engine.assets
        self.original = engine.directory/"golden-original"
        self.data = self.assets.data
        config = Path(os.environ.get("XDG_CONFIG_HOME", Path.home()/".config"))
        self.paths = {"gtk3":config/"gtk-3.0/gtk.css","gtk3settings":config/"gtk-3.0/settings.ini",
                      "gtk4settings":config/"gtk-4.0/settings.ini","css":config/"gtk-4.0/gtk.css",
                      "preview":self.data/"nautilus/scripts/Quick Look",
                      "widgets":config/"desktop-studio/widgets.json"}
        self.program = Path.home()/".local/bin/desktop-studio"
        self.city = engine.directory/"city"
        self.dirs = {"theme":self.data/"themes"/THEME,"cursor":self.data/"icons/StudioPointer",
                     "font":self.data/"fonts/StudioInter","wallpaper":self.data/"backgrounds/StudioBay",
                     WIDGET:self.assets.extension_root/WIDGET}
        self.assets.extra_targets = self.dirs
        self.platform.register_source(Gio.SettingsSchemaSource.get_default(),
            ["org.gnome.desktop.background","org.gnome.nautilus.preferences","org.gnome.Ptyxis",
             "org.gnome.settings-daemon.plugins.media-keys"])
        self.bind_schema("org.gnome.settings-daemon.plugins.media-keys.custom-keybinding", BIND)
        self.terminal = self.platform.effective("/org/gnome/Ptyxis/default-profile-uuid")
        if self.original.exists():
            self.terminal = self.get()["terminal"]
        self.palette = "/org/gnome/Ptyxis/Profiles/"+str(self.terminal)+"/palette"
        if self.terminal:
            self.bind_schema("org.gnome.Ptyxis.Profile",self.palette[:-7])

    def bind_schema(self,name,path):
        schema = Gio.SettingsSchemaSource.get_default().lookup(name,True)
        if schema:
            obj = Gio.Settings.new_full(schema,None,path)
            for k in schema.list_keys():
                self.platform.registry[path+k] = (obj,schema.get_key(k),k)

    def shortcut(self):
        used = subprocess.check_output(["gsettings","list-recursively"],text=True).lower()
        for path in self.platform.effective(MEDIA) or []:
            if path != BIND:
                used += (self.platform.read(path+"binding") or "").lower()
        for key in ("<Super>slash","<Super>k","<Super><Shift>slash"):
            if key.lower() not in used:
                return key
        raise RuntimeError("No available launcher shortcut. Deselect Quick search.")

    def settings(self, features, shortcut):
        result = {}
        def add(f, values):
            if features.get(f):
                result[f] = {p:variant(v) for p,v in values.items()}
        add("theme",{I+"gtk-theme":THEME})
        add("cursor",{I+"cursor-theme":"StudioPointer", I+"cursor-size":24})
        add("font",{I+"font-name":"Inter Variable 11"})
        add("finder",{"/org/gnome/nautilus/preferences/default-folder-viewer":"list-view"})
        if self.terminal:
            add("terminal",{"/org/gnome/Ptyxis/interface-style":"dark",self.palette:"Aura"})
        add("wallpaper",{BG+"picture-uri":(self.dirs["wallpaper"]/"day.svg").as_uri(),
                         BG+"picture-uri-dark":(self.dirs["wallpaper"]/"night.svg").as_uri()})
        add("search",{BIND+"binding":shortcut,BIND+"name":"Desktop Studio Search",
                      BIND+"command":str(self.program)+" --search"})
        return result

    def snapshot(self,folder):
        return {"files":{k:file_state(p,folder/"files",k) for k,p in self.paths.items()},
                "widget":self.platform.extension_states([WIDGET]),"media":self.platform.read(MEDIA)}

    def get(self):
        verify(self.original)
        return json.loads((self.original/"manifest.json").read_text())

    def ensure(self):
        if not self.original.exists():
            folder = Path(tempfile.mkdtemp(dir=self.engine.directory))
            data = self.snapshot(folder)
            data["protected"] = {p:self.platform.dump(p) for p in (
                "/org/gnome/desktop/input-sources/","/org/gnome/desktop/wm/keybindings/",
                "/org/gnome/desktop/wm/preferences/","/org/gnome/shell/keybindings/")}
            data["previous"] = self.engine.read_state()
            keys = self.settings(dict.fromkeys(["theme","cursor","font","finder","terminal","wallpaper","search"],True),"")
            data.update({"terminal":self.terminal,"created":time.time(),
                         "settings":{p:self.platform.read(p) for vals in keys.values() for p in vals},
                         "assets":{k:{"exists":p.exists() or p.is_symlink(),"owned":False}
                                   for k,p in self.dirs.items()}})
            atomic_json(folder/"manifest.json",data)
            seal(folder)
            verify(folder)
            os.rename(folder,self.original)
        return self.get()

    def prepare(self,f,report):
        wanted = {k for k in self.dirs if f.get(k)}
        if f["gtk4"]:
            wanted.add("theme")
        if f["studio_dock"] and f["animated_dock"]:
            raise ValueError("Choose Studio Dock or Dhruva, not both.")
        if any(f[k] for k in WIDGETS):
            if self.platform.shell_version()!="50":
                raise RuntimeError("Menu bar and widgets require GNOME Shell 50.")
            wanted.add(WIDGET)
        if f["weather"] and (not self.city.exists() or not self.city.read_text().strip()):
            raise ValueError("Enter a city before enabling weather.")
        if f["terminal"] and not self.terminal:
            raise RuntimeError("No default Ptyxis profile. Deselect Terminal.")
        sources = {}
        for key in wanted:
            dest = self.dirs[key]
            if dest.is_symlink() or (dest.exists() and not self.assets.owned(dest)):
                raise RuntimeError(f"Existing asset left intact at {dest}")
            stamp = "".join(checksum(HERE/name)[:12] for name in MODULES) if key==WIDGET else ""
            prepared = self.assets.cache/"prepared"/("bay2-"+key+stamp)
            if not prepared.exists():
                prepared.parent.mkdir(parents=True,exist_ok=True)
                with tempfile.TemporaryDirectory(dir=prepared.parent) as tmp:
                    src = Path(tmp)/"content"
                    src.mkdir()
                    if key in PACKAGES:
                        filename,url,sha = PACKAGES[key]
                        archive = self.assets.download(url,filename,report)
                        if checksum(archive)!=sha:
                            raise RuntimeError("Package integrity check failed for "+filename)
                        if key=="font":
                            shutil.copy2(archive,src/"Inter.ttf")
                        else:
                            with tarfile.open(archive) as pack:
                                pack.extractall(tmp,filter="data")
                            src = Path(tmp)/("macOS" if key=="cursor" else "MacTahoe-Dark-solid")
                            if key=="theme":
                                for css in (src/"gtk-3.0").glob("gtk*.css"):
                                    with css.open("a") as stream:
                                        stream.write("\nheaderbar {border-radius: 13px 13px 0 0;} decoration {box-shadow: 0 8px 28px rgba(0,0,0,.30);}")
                    elif key=="wallpaper":
                        from .landscape import landscape
                        for mode in ("day","night"):
                            (src/(mode+".svg")).write_text(landscape(mode=="night"))
                    else:
                        for name in MODULES:
                            shutil.copy2(HERE/name,src)
                        atomic_json(src/"metadata.json", SHELL_METADATA)
                    os.rename(src,prepared)
            if key == WIDGET:
                files = {*MODULES, "metadata.json"}
                if (prepared.is_symlink() or not prepared.is_dir()
                        or {p.name for p in prepared.iterdir()} != files
                        or any((prepared/n).is_symlink() or not (prepared/n).is_file() for n in files)
                        or any(checksum(prepared/n) != checksum(HERE/n) for n in MODULES)
                        or (prepared/"metadata.json").read_bytes() != json.dumps(SHELL_METADATA, indent=2, sort_keys=True).encode()):
                    raise RuntimeError("Studio extension cache verification failed")
            sources[key] = prepared
        return sources

    def media(self, raw):
        keys = self.platform.effective(MEDIA) or []
        old = GLib.Variant.parse(None,raw,None,None).unpack() if raw else []
        keep = [k for k in keys if k!=BIND]
        if BIND in old:
            keep.insert(old.index(BIND),BIND)
        self.platform.write(MEDIA,raw if keep==old else variant(keep,"as"),restoring=True)

    def apply(self,f,sources,base,previous,pending,sliders):
        upgrade = False
        for key,src in sources.items():
            if key==WIDGET and self.dirs[key].exists() and any(
                    not (self.dirs[key]/n).is_file() or checksum(self.dirs[key]/n)!=checksum(src/n)
                    for n in MODULES):
                self.assets._replace_owned(self.dirs[key],src)
                upgrade = True
            else:
                self.assets.install(key,src)
        files = {}
        if f["gtk4"] or f["finder"]:
            css = ""
            if f["gtk4"]:
                css = '@import url("'+(self.dirs["theme"]/"gtk-4.0/gtk.css").as_uri()+'");\n'
                css += "window.background {border-radius: 14px;} headerbar {min-height: 40px;}\n"
            if f["finder"]:
                css += """
window.nautilus-window .navigation-sidebar row {
  border-radius: 9px; margin: 1px 6px; padding: 5px;
}
window.nautilus-window .floating-bar {
  border-radius: 8px; margin: 4px; padding: 2px 8px;
  min-height: 20px; background-image: none;
  background-color: @window_bg_color; color: @window_fg_color;
  box-shadow: 0 1px 4px alpha(black, 0.16);
}
window.nautilus-window #NautilusPathBar,
window.nautilus-window headerbar .linked {
  border-radius: 12px; padding: 3px; background-image: none;
  background-color: alpha(@window_fg_color, 0.06); box-shadow: none;
}
window.nautilus-window #NautilusPathBar button,
window.nautilus-window headerbar .linked button {
  border-radius: 9px; margin: 0; background-image: none;
  background-color: transparent; box-shadow: none;
}
window.nautilus-window #NautilusPathBar button:hover,
window.nautilus-window headerbar .linked button:hover,
window.nautilus-window headerbar .linked button:checked {
  background-color: alpha(@window_fg_color, 0.12);
}
"""
            original = base["files"]["css"]
            initial = b""
            if original and "link" in original:
                target = self.paths["css"].parent/original["link"]
                if target.is_file():
                    initial = target.read_bytes()
            elif original:
                initial = (self.original/"files/css").read_bytes()
            files["css"] = css.encode() + b"\n" + initial
        if f["preview"]:
            files["preview"] = ('#!/bin/sh\nexec "' + str(self.program) + '" --preview "$1"\n').encode()
        if WIDGET in sources:
            cfg = {k:f[k] for k in (*WIDGETS,"glass_quick","glass_notifications","glass_menus")}
            if f["studio_dock"]:
                cfg.update({k:f[k] for k in ("dock_dodge","dock_previews","dock_reorder","dock_show_apps","dock_all_monitors")})
                cfg.update(sliders,glass_dock=f["glass_dock"],bounce=f["bounce"])
            cfg["city"] = self.city.read_text().strip() if f["weather"] else ""
            files["widgets"] = json.dumps(cfg).encode()
        for key,content in files.items():
            replace(self.paths[key],content,0o755 if key=="preview" else 0o600)
        if WIDGET in sources:
            if self.platform.set_extension(WIDGET,True)=="login-required" or upgrade:
                pending.append(WIDGET)
        elif "widgets" in previous:
            self.platform.restore_extensions(base["widget"])
        restore_files(self.paths,base,self.original,(set(previous)&self.paths.keys())-files.keys())
        if f["search"]:
            keys = self.platform.effective(MEDIA) or []
            if BIND not in keys:
                self.platform.write(MEDIA,variant(keys+[BIND],"as"))
        elif "binding" in previous:
            self.media(base["media"])
        for key,dest in self.dirs.items():
            if key not in sources and self.assets.owned(dest):
                self.assets._replace_owned(dest)
        return list(files) + (["binding"] if f["search"] else [])

    def restore(self,snap,folder,keys):
        if "widgets" in keys:
            self.platform.restore_extensions(snap["widget"])
        if "binding" in keys:
            self.media(snap["media"])
        restore_files(self.paths,snap,folder,set(keys)&self.paths.keys())

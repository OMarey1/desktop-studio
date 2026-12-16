"""Shared GUI/CLI controller with an immutable baseline and recoverable operations."""
from contextlib import contextmanager
from copy import deepcopy
from datetime import datetime, timezone
import fcntl
import hashlib
import json
import os
from pathlib import Path
import shutil
import uuid as uuid_module

from gi.repository import GLib

from .assets import atomic_json
from .catalog import (BMS, DOCK, LAMP, TIMING, UBUNTU_DOCK, EXTENSIONS, ROOTS,
                      ICON_KEY, ICON_PREFIX, ICON_NAMES, FEATURES, ENABLED_KEY, DISABLED_KEY, profile,
                      required_extensions)
from .platform import variant, GnomePlatform
from .resources import Resources, WIDGET, WIDGETS, BIND, MEDIA
from .recovery import seal, verify, trial
from .catalog import preset, aurora


def now():
    return datetime.now(timezone.utc).isoformat()


def feature_settings(value):
    """Convert UI values to the extensions' real, typed settings."""
    f, s = value["features"], value["sliders"]
    b = ROOTS[BMS]
    d = ROOTS[DOCK]
    maps = {key: {} for key in FEATURES}

    def put(feature, prefix, values):
        if f[feature]:
            maps[feature].update({prefix + k: variant(v) for k, v in values.items()})

    common = {}
    if BMS in required_extensions(value):
        # Own a dedicated pipeline: never overwrite a user's other pipelines.
        params = {k: GLib.Variant("d", float(v)) for k, v in {
            "strength": s["refraction"], "tint": s["tint"], "rgb_fringing": 0.0,
            "blur_radius": 3.0, "edge_size": 24.0, "specular_strength": s["highlights"],
        }.items()}
        effect = {"type": GLib.Variant("s", "refraction"),
                  "id": GLib.Variant("s", "desktop_studio_refraction"),
                  "params": GLib.Variant("a{sv}", params)}
        pipeline = {"name": GLib.Variant("s", "Desktop Studio Liquid Glass"),
                    "effects": GLib.Variant("av", [GLib.Variant("a{sv}", effect)])}
        common["pipeline"] = pipeline
        # Keep all other surfaces and application content out of this preset.
        for suffix in ("applications/", "overview/", "appfolder/", "screenshot/",
                       "lockscreen/", "window-list/", "coverflow-alt-tab/"):
            common[b + suffix + "blur"] = variant(False)
        common[b + "popup/blur"] = variant(any(f[k] for k in (
            "glass_menus", "glass_quick", "glass_notifications")))
        for suffix in ("panel/", "dash-to-dock/", "popup/"):
            common[b + suffix + "pipeline"] = variant("pipeline_desktop_studio")
            common[b + suffix + "pipeline-auto-mode"] = variant(False)
            common[b + suffix + "static-blur"] = variant(False)
            common[b + suffix + "override-background"] = variant(True)
        for suffix, key in (("panel/", "style-panel"), ("dash-to-dock/", "style-dash-to-dock"),
                            ("popup/", "style-popup")):
            common[b + suffix + key] = variant(0)
        # An explicit allowlist avoids extending glass to app menus or other dialogs.
        for key in ("blur-candidates", "blur-screenshot", "blur-switchers", "blur-osds",
                    "blur-resize-popups", "blur-dialogs", "blur-keyboard", "blur-behind-dialogs"):
            common[b + "popup/" + key] = variant(False)
    # Explicit false values matter when a surface is unchecked while others stay on.
    if BMS in required_extensions(value):
        common[b + "panel/blur"] = variant(f["glass_panel"])
        common[b + "dash-to-dock/blur"] = variant(f["glass_dock"] and not f["studio_dock"])
        for key, feature in (("blur-menus", "glass_menus"), ("blur-submenus", "glass_menus"),
                             ("blur-calendar", "glass_menus"), ("blur-quick-settings", "glass_quick"),
                             ("blur-notifications", "glass_notifications")):
            common[b + "popup/" + key] = variant(f[feature])
            maps[feature][b + "popup/" + key] = variant(f[feature])
        maps["glass_panel"][b + "panel/blur"] = variant(f["glass_panel"])
        maps["glass_dock"][b + "dash-to-dock/blur"] = variant(f["glass_dock"] and not f["studio_dock"])

    put("animated_dock", d, {
        "dock-position": "BOTTOM", "icon-alignment": "CENTER", "full-width": False,
        "icon-size": int(s["icon_size"]), "hover-zoom": True,
        "hover-zoom-factor": float(s["magnification"]), "hover-zoom-style": "fluid",
        "hide-mode": "intelligent", "unhide-delay": 100, "hide-delay": 200,
        "autohide-animation-speed": 200, "blur-enabled": False,
        "minimize-effect": "none", "show-clock": False, "show-music-pill": False,
        "show-home": False, "show-downloads": True, "show-documents": False,
        "show-pictures": False, "show-videos": False, "show-music": False,
        "show-mounts": True, "show-trash": True, "show-desktop-button": False,
        "show-grid-button": False, "hybrid-panel-mode": False,
        "independent-dock": False, "dynamic-panel": False,
        "border-radius": 22, "dock-margin": 8, "dock-padding": 8,
        "background-opacity": 0 if f["glass_dock"] else 78,
    })
    if f["overview"]:
        common[b+"overview/blur"] = variant(True)
        maps["overview"][b+"overview/workspace-corner-radius"] = variant(22)
    if f["animated_dock"]:
        maps["animated_dock"][d+"show-running-indicators"] = variant(True)
        maps["animated_dock"][d+"music-pill-lyrics"] = variant(False)
        maps["animated_dock"][d+"click-effect"] = variant("bounce" if f["bounce"] else "none")
    put("magic_lamp", ROOTS[LAMP], {"duration": 350.0})
    put("animation_timing", ROOTS[TIMING], {"speed-factor": float(s["duration"])})
    if f["icons"]:
        maps["icons"][ICON_KEY] = variant(ICON_PREFIX + "-dark")
    return maps, common


class Engine:
    def __init__(self, platform, assets, state, *, inspect_only=False):
        self.platform, self.assets, self.directory = platform, assets, Path(state)
        if not inspect_only:
            self.directory.mkdir(parents=True, exist_ok=True, mode=0o700)
            os.chmod(self.directory, 0o700)
        self.extra = Resources(self) if isinstance(platform,GnomePlatform) else None
        self.original = self.directory / "original"
        self.state_file = self.directory / "state.json"
        self.journal = self.directory / "operation.json"

    def read_state(self):
        if not self.state_file.exists():
            return {"preferences": profile(), "applied": profile(), "touched": [],
                    "expected": {}, "feature_keys": {}, "pending": [], "updated": None}
        state = json.loads(self.state_file.read_text())
        for key in ("preferences","applied","custom"):
            if key=="custom" and key not in state:
                continue
            state[key] = profile(state[key])
        return state

    @contextmanager
    def locked(self):
        with (self.directory / "lock").open("a") as lock:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                raise RuntimeError("Another Desktop Studio operation is running") from None
            try:
                yield
            finally:
                fcntl.flock(lock, fcntl.LOCK_UN)

    def snapshot(self, directory):
        directory.mkdir(parents=True, exist_ok=True, mode=0o700)
        result = {"created": now(), "roots": {u: self.platform.dump(r) for u, r in ROOTS.items()},
                  "singles": {ICON_KEY: self.platform.read(ICON_KEY)},
                  "extension_lists": {p: self.platform.read(p) for p in (ENABLED_KEY, DISABLED_KEY)},
                  "extensions": self.platform.extension_states([*EXTENSIONS, UBUNTU_DOCK]),
                  "assets": self.assets.snapshot(directory / "assets")}
        if self.extra:
            result["extra"] = self.extra.snapshot(directory)
            result["singles"].update({k:self.platform.read(k) for k in self.extra.ensure()["settings"]})
        atomic_json(directory / "manifest.json", result)
        return result

    def check_baselines(self, state):
        if (self.journal.exists() or state.get("undo") or "managed" in state
                or state["touched"] or any(state["applied"]["features"].values())):
            if not (self.original/"manifest.json").is_file():
                raise RuntimeError("Missing original backup. Recover a trusted export first.")
            if self.extra and ("managed" in state or self.journal.exists()) and not self.extra.original.is_dir():
                raise RuntimeError("Missing supplemental backup. Recover a trusted export first.")
        if self.original.exists():
            self.baseline()

    def ensure_original(self):
        manifest = self.original / "manifest.json"
        if manifest.exists():
            return self.baseline()
        temporary = self.directory / ("baseline-" + uuid_module.uuid4().hex)
        result = self.snapshot(temporary)
        digest = hashlib.sha256((temporary / "manifest.json").read_bytes()).hexdigest()
        (temporary / "sha256").write_text(digest)
        os.rename(temporary, self.original)
        return result

    def baseline(self):
        content = (self.original / "manifest.json").read_bytes()
        digest = (self.original / "sha256").read_text().strip()
        if hashlib.sha256(content).hexdigest() != digest:
            raise RuntimeError("The original backup failed its integrity check; no changes were made")
        baseline = json.loads(content)
        if self.extra and ("extra" in baseline or "managed" in self.read_state()):
            if not self.extra.original.is_dir():
                raise RuntimeError("Missing supplemental backup. Recover a trusted export first.")
        if self.extra and self.extra.original.exists():
            extra = self.extra.get()
            baseline["singles"].update(extra["settings"])
            baseline["assets"].update(extra["assets"])
            baseline["extra"] = extra
        return baseline

    def original_value(self, path, baseline):
        for values in baseline["roots"].values():
            if path in values:
                return values[path]
        return baseline["singles"].get(path)

    def begin(self, operation, touched, before):
        self.check_baselines(before)
        directory = self.directory / "operations" / uuid_module.uuid4().hex
        snapshot = self.snapshot(directory)
        journal = {"operation": operation, "directory": str(directory), "touched": touched,
                   "before_state": before, "created": now()}
        if self.journal.exists():
            journal["previous_journal"] = json.loads(self.journal.read_text())
        atomic_json(directory/"history.json",journal)
        seal(directory)
        atomic_json(self.journal, journal)
        if self.extra:
            checksums = json.loads((directory/"checksums.json").read_text())
            for name, hashes in before.get("asset_versions",{}).items():
                item = snapshot["assets"][name]
                prefix = "assets/"+item["copy"]+"/"
                if item["owned"]:
                    diff = {k[len(prefix):]:v for k,v in checksums.items() if k.startswith(prefix) and hashes.get(k[len(prefix):])!=v}
                    for k in diff:
                        conflict = self.directory/"conflicts"/directory.name/name/k
                        conflict.parent.mkdir(parents=True,exist_ok=True)
                        shutil.copy2(directory/prefix/k,conflict,follow_symlinks=False)
            for key, item in snapshot["extra"]["files"].items():
                old = before.get("file_versions",{}).get(key)
                initial = self.extra.get()["files"].get(key)
                if "file:"+key in touched and item != (old if old is not None else initial):
                    conflict = self.directory/"conflicts"/directory.name
                    conflict.mkdir(parents=True,exist_ok=True)
                    if item and "hash" in item:
                        shutil.copy2(directory/"files"/key,conflict/key)
                    atomic_json(conflict/(key+".json"),item)
        return directory, snapshot

    def restore_snapshot(self, snapshot, directory, touched):
        directory = Path(directory)
        if directory != self.original:
            verify(directory)
        if self.extra and BMS in touched and DOCK in touched:
            # Disconnect the refraction actor before GNOME reorders dock extensions.
            self.platform.write(ROOTS[BMS]+"dash-to-dock/blur","false",restoring=True)
        if self.extra and "extra" in snapshot:
            folder = self.extra.original if directory == self.original else directory
            self.extra.restore(snapshot["extra"],folder,[k[5:] for k in touched if k.startswith("file:")])
            for k in touched:
                if k.startswith("key:"):
                    self.platform.write(k[4:],snapshot["singles"].get(k[4:]),restoring=True)
        states = {u: snapshot["extensions"][u] for u in touched if u in snapshot["extensions"]}
        if DOCK in touched:
            states[UBUNTU_DOCK] = snapshot["extensions"][UBUNTU_DOCK]
        # Stop writers before restoring dconf. A text console can still restore raw lists.
        for uuid in touched:
            if uuid not in ROOTS:
                continue
            try:
                self.platform.set_extension(uuid, False)
            except Exception:
                pass
        self.assets.restore(snapshot["assets"], Path(directory) / "assets")
        for uuid in touched:
            if uuid not in ROOTS:
                continue
            current = self.platform.dump(ROOTS[uuid])
            target = snapshot["roots"][uuid]
            for path in sorted(current.keys() | target.keys()):
                self.platform.write(path, target.get(path), restoring=True)
        if "icons" in touched:
            self.platform.write(ICON_KEY, snapshot["singles"][ICON_KEY], restoring=True)
        self.platform.restore_extensions(states)
        for path, raw in snapshot.get("extension_lists", {}).items():
            original = GLib.Variant.parse(None, raw, None, None).unpack() if raw else []
            if (self.platform.effective(path) or []) == original:
                self.platform.write(path, raw, restoring=True)

    def recover(self):
        with self.locked():
            if not self.journal.exists():
                return {"message": "There is no interrupted operation to recover."}
            journal = json.loads(self.journal.read_text())
            directory = Path(journal["directory"])
            snapshot = json.loads((directory / "manifest.json").read_text())
            self.restore_snapshot(snapshot, directory, journal["touched"])
            atomic_json(self.state_file, journal["before_state"])
            if journal.get("previous_journal"):
                atomic_json(self.journal, journal["previous_journal"])
            else:
                self.journal.unlink()
            return {"message": "Recovered the desktop from before the interrupted operation."}

    def _failed(self, directory, snapshot, touched, before):
        try:
            previous = json.loads(self.journal.read_text()).get("previous_journal") if self.journal.exists() else None
            self.restore_snapshot(snapshot, directory, touched)
            atomic_json(self.state_file, before)
            if previous:
                atomic_json(self.journal, previous)
            else:
                self.journal.unlink(missing_ok=True)
        except Exception as recovery_error:
            raise RuntimeError("The operation failed and needs recovery. Use Restore original or "
                               f"desktop-studio --recover. Details: {recovery_error}") from recovery_error

    def prepare(self, value, report):
        shell = self.platform.shell_version()
        sources = {}
        for uuid in required_extensions(value):
            sources[uuid] = self.assets.prepare_extension(uuid, shell, report)
            self.platform.register_schemas(sources[uuid] / "schemas")
        icons = self.assets.prepare_icons(report) if value["features"]["icons"] else None
        return sources, icons

    def apply(self, value, report=lambda text: None):
        value = profile(value)
        with self.locked():
            if self.journal.exists():
                raise RuntimeError("Recover the interrupted operation before applying more changes")
            if self.extra and value["features"]["studio_dock"] and value["features"]["animated_dock"]:
                raise ValueError("Choose one dock before applying.")
            before = self.read_state()
            self.check_baselines(before)
            report("Checking dependencies and preparing cached packages…")
            sources, icons = self.prepare(value, report)
            if (self.directory/"trial.json").exists():
                raise RuntimeError("End the live preview first.")
            f = value["features"]
            extra_sources = self.extra.prepare(f,report) if self.extra else {}
            if self.extra:
                self.extra.ensure()
            self.ensure_original()
            baseline = self.baseline()
            needed = required_extensions(value)
            touched = sorted(set(before["touched"]) | set(needed) |
                             ({"icons"} if value["features"]["icons"] else set()))
            maps, common = feature_settings(value)
            if self.extra:
                shortcut = self.extra.shortcut() if f["search"] else ""
                extra_maps = self.extra.settings(f,shortcut)
                maps.update(extra_maps)
                new_keys = ["key:"+k for values in extra_maps.values() for k in values]
                files = [k for k,on in (("css",f["gtk4"] or f["finder"]),("preview",f["preview"]),
                        ("widgets",WIDGET in extra_sources),("binding",f["search"])) if on]
                touched = sorted(set(touched+new_keys+["file:"+k for k in files]))
            pipeline = common.pop("pipeline", None)
            if pipeline:
                path = ROOTS[BMS] + "pipelines"
                common[path] = self.pipeline_value(path,pipeline)
            desired = dict(common)
            for values in maps.values():
                desired.update(values)
            # Restore exactly those previous keys no longer controlled by the selection.
            previous_keys = set(before["expected"])
            writes = {path: self.original_value(path, baseline) for path in previous_keys - desired.keys()}
            writes.update(desired)
            # Validate every write before any active files or settings are changed.
            for path, raw in desired.items():
                if path not in self.platform.registry:
                    raise RuntimeError(f"The installed extension is missing a required setting: {path}")
                _, schema_key, _ = self.platform.registry[path]
                if not schema_key.range_check(GLib.Variant.parse(schema_key.get_value_type(), raw, None, None)):
                    raise ValueError(f"Unsupported setting value: {path}")
            directory, snapshot = self.begin("apply", touched, before)
            try:
                report("Saving changes with recovery protection…")
                for uuid, source in sources.items():
                    self.assets.install(uuid, source)
                if icons:
                    for name in ICON_NAMES:
                        self.assets.install(name, icons / name)
                for path, raw in writes.items():
                    self.platform.write(path, raw, restoring=path not in desired)
                pending = []
                managed = self.extra.apply(f,extra_sources,baseline["extra"],before.get("managed",[]),pending,value["sliders"]) if self.extra else []
                for uuid in touched:
                    if uuid in EXTENSIONS and uuid not in needed:
                        self.platform.restore_extensions({uuid: baseline["extensions"][uuid]})
                # The replacement must actually start before Ubuntu Dock is disabled.
                for uuid in needed:
                    if uuid == DOCK and uuid not in self.platform.extension_info():
                        pending.append(uuid)
                        continue
                    if self.platform.set_extension(uuid, True) == "login-required":
                        pending.append(uuid)
                if DOCK in touched:
                    if DOCK in needed and DOCK not in pending:
                        self.platform.set_extension(UBUNTU_DOCK, False)
                    else:
                        self.platform.restore_extensions({UBUNTU_DOCK: baseline["extensions"][UBUNTU_DOCK]})
                # Read canonical values back, instead of assuming a write succeeded.
                expected = {path: self.platform.read(path) for path in desired}
                state = {"managed":managed,"undo":str(directory),"preferences": value, "applied": value, "touched": touched,
                         "expected": expected, "feature_keys": {k: list(v) for k, v in maps.items()},
                         "pending": pending, "updated": now()}
                if self.extra:
                    from .recovery import checksum
                    state["file_versions"] = {k:{"hash":checksum(path),"mode":path.stat().st_mode & 0o777}
                        for k,path in self.extra.paths.items() if k in managed}
                if self.extra:
                    from .recovery import tree_hashes
                    # Shell upgrades replace a previously owned tree. Its old hashes
                    # would misclassify the new modules as external edits on restore.
                    prior = before.get("asset_versions", {})
                    state["asset_versions"] = {
                        name: tree_hashes(dest) if name == WIDGET and WIDGET in extra_sources
                        else prior.get(name) or tree_hashes(dest)
                        for name, dest in self.assets.targets().items() if self.assets.owned(dest)
                    }
                if before.get("custom"):
                    state["custom"] = before["custom"]
                else:
                    state["custom"] = before["preferences"]
                if value not in (preset(),preset(True),aurora()) and any(f.values()):
                    state["custom"] = value
                if self.extra:
                    state["touched"] = [t for t in touched if (t in needed or t=="icons" and f["icons"]
                                        or t in new_keys+["file:"+k for k in files])]
                    # Disabled extensions may still own generated settings until full restore.
                    state["touched"].extend(t for t in touched if t in ROOTS and t not in needed)
                atomic_json(self.state_file, state)
                self.journal.unlink()
                self.prune_operations()
                if WIDGET in pending and f["studio_dock"]:
                    return {"pending":pending, "message":"Studio Dock is staged. Save your work and sign in again to load the Shell extension."}
                return {"pending": pending, "message": (
                    "Extensions installed. Log out and back in, then click Apply selected to finish. "
                    "Ubuntu Dock remains available until its replacement starts."
                    if DOCK in pending else "Log out and back in to activate the new Shell extension. Other changes are active."
                    if pending else "Your selected desktop changes are active.")}
            except Exception:
                self._failed(directory, snapshot, touched, before)
                raise

    def restore_original(self, report=lambda text: None):
        if (self.directory/"trial.json").exists():
            trial(self,action="cancel")
        with self.locked():
            self.check_baselines(self.read_state())
            if not (self.original / "manifest.json").exists():
                return {"message": "Your desktop has not been changed by Desktop Studio."}
            baseline = self.baseline()
            before = self.read_state()
            touched = set(before["touched"])
            if not touched and not self.journal.exists():
                return {"message":"Original desktop is already restored."}
            if self.journal.exists():
                touched.update(json.loads(self.journal.read_text())["touched"])
                # Preserve the interrupted journal until a new restore is durable.
            touched = sorted(touched)
            directory, snapshot = self.begin("restore", touched, before)
            try:
                report("Restoring your original desktop…")
                self.restore_snapshot(baseline, self.original, touched)
                after = deepcopy(before)
                after.update({"asset_versions":{},"file_versions":{},"managed":[],"undo":str(directory),"touched":[], "applied": profile(), "expected": {}, "feature_keys": {},
                              "pending": [], "updated": now()})
                # preferences are retained so Apply all can use the same slider values.
                atomic_json(self.state_file, after)
                self.journal.unlink()
                self.prune_operations()
                return {"message": "Original desktop restored. If an effect remains visible, log out and back in."}
            except Exception:
                self._failed(directory, snapshot, touched, before)
                raise

    def prune_operations(self):
        parent = self.directory / "operations"
        if parent.exists():
            directories = sorted(parent.iterdir(), key=lambda p: p.stat().st_mtime, reverse=True)
            for directory in directories[3:]:
                shutil.rmtree(directory)

    def status(self):
        state = self.read_state()
        info = self.platform.extension_info()
        result = {}
        expected = state["expected"]
        common_paths = set(expected) - {p for paths in state["feature_keys"].values() for p in paths}
        for key in FEATURES:
            required = WIDGET if key in WIDGETS else BMS if key.startswith("glass_") or key=="overview" else {
                "bounce":DOCK,
                "animated_dock": DOCK, "magic_lamp": LAMP, "animation_timing": TIMING,
            }.get(key)
            if key in ("dock_dodge","dock_previews","dock_reorder","dock_show_apps","dock_all_monitors"):
                required=WIDGET
            if key in ("glass_dock","bounce") and state["applied"]["features"]["studio_dock"]:
                required = WIDGET
            selected = state["applied"]["features"][key]
            if selected:
                paths = state["feature_keys"].get(key, [])
                if key.startswith("glass_"):
                    paths = list(set(paths) | common_paths)
                same = all(self.platform.read(p) == expected.get(p) for p in paths)
                ext = info.get(required, {}) if required else None
                if required and ext.get("state") in (3, 4):
                    label = "Failed"
                elif required and ext.get("state") != 1:
                    label = "Login required" if required in state["pending"] else "Inactive"
                else:
                    label = "Active" if same else "Changed externally"
            else:
                label = "Original"
                if required and required != WIDGET and key not in ("bounce","overview") and info.get(required, {}).get("state") == 1:
                    surface = {
                        "glass_dock": "dash-to-dock/blur", "glass_panel": "panel/blur",
                        "glass_menus": "popup/blur-menus", "glass_quick": "popup/blur-quick-settings",
                        "glass_notifications": "popup/blur-notifications",
                    }.get(key)
                    if not surface or self.platform.effective(ROOTS[BMS] + surface):
                        label = "Enabled externally"
            if key=="bounce" and selected and not any(state["applied"]["features"][k] for k in ("animated_dock","studio_dock")):
                label="Needs dock"
            result[key] = label
        baseline = None
        if (self.original / "manifest.json").exists():
            try:
                baseline = self.baseline()["created"]
            except (RuntimeError, OSError):
                baseline = "integrity-error"
        return {"features": result, "applied": state["applied"],
                "preferences": state["preferences"], "backup": baseline,
                "backup_path": str(self.original), "recovery_required": self.journal.exists(),
                "pending": [key for key, value in result.items() if value == "Login required"],
                "shell_version": self.platform.shell_version()}

    def undo(self):
        with self.locked():
            if self.journal.exists() or (self.directory/"trial.json").exists():
                raise RuntimeError("Finish the preview or recover first.")
            before = self.read_state()
            if not before.get("undo"):
                raise RuntimeError("There is no previous change to undo.")
            self.check_baselines(before)
            target = Path(before["undo"])
            verify(target)
            history = json.loads((target/"history.json").read_text())
            snap = json.loads((target/"manifest.json").read_text())
            touched = history["touched"]
            directory, current = self.begin("undo",touched,before)
            try:
                self.restore_snapshot(snap,target,touched)
                previous = history["before_state"]
                previous.pop("undo",None)
                atomic_json(self.state_file,previous)
                self.journal.unlink()
            except Exception:
                self._failed(directory,current,touched,before)
                raise
            return {"message":"Last change undone. Reopen themed apps to refresh them."}

    def commit_preview(self,saved):
        before = self.read_state()
        after = deepcopy(before)
        selection = saved["profile"]
        updated = after["applied"]
        desired = saved["settings"]
        maps = self.extra.settings(selection["features"],"")
        maps.update({"icons":feature_settings(selection)[0]["icons"]})
        touched = set(before["touched"])
        removed = set()
        for name in ("theme","font","cursor","wallpaper","terminal","icons"):
            paths = list(maps.get(name,{})) or before["feature_keys"].get(name,[])
            if not set(paths).intersection(desired):
                continue
            enabled = selection["features"][name]
            updated["features"][name] = enabled
            after["feature_keys"][name] = paths if enabled else []
            if not enabled:
                removed.update(paths)
            if name=="icons":
                touched.add("icons")
            else:
                touched.update("key:"+p for p in paths)
        for name,keys in ((BMS,("tint","refraction","highlights")),(DOCK,("icon_size","magnification")),(TIMING,("duration",))):
            if any(p.startswith(ROOTS[name]) for p in desired):
                for k in keys:
                    updated["sliders"][k] = selection["sliders"][k]
        after.update(touched=sorted(touched),custom=updated,preferences=updated,updated=now())
        folder,snap = self.begin("preview",after["touched"],before)
        try:
            for path,value in desired.items():
                self.platform.write(path,value,restoring=True)
                if path in removed:
                    after["expected"].pop(path,None)
                else:
                    after["expected"][path] = self.platform.read(path)
            after["undo"] = str(folder)
            atomic_json(self.state_file,after)
            self.journal.unlink()
            self.prune_operations()
        except Exception:
            self._failed(folder,snap,after["touched"],before)
            raise

    def live_settings(self, value):
        self.check_baselines(self.read_state())
        self.extra.ensure()
        self.ensure_original()
        before = self.read_state()
        data = self.baseline()
        f = value["features"]
        options = self.extra.settings(f,"")
        for uuid in required_extensions(value):
            path = self.assets.targets()[uuid]/"schemas"
            if path.exists():
                self.platform.register_schemas(path)
        value = deepcopy(value)
        for name in ("bounce","glass_dock"):
            value["features"][name] = before["applied"]["features"][name]
        maps, common = feature_settings(value)
        options.update({k:maps[k] for k in ("icons","animated_dock","animation_timing","magic_lamp")})
        output = {}
        for k in ("theme","font","cursor","wallpaper","terminal","icons","animated_dock","animation_timing","magic_lamp"):
            if k in self.extra.dirs and not self.extra.dirs[k].exists() and f[k]:
                continue
            if k=="icons" and not self.assets.targets()[ICON_NAMES[-1]].exists() and f[k]:
                continue
            if k in ("animated_dock","animation_timing","magic_lamp") and not (f[k] and before["applied"]["features"][k]):
                continue
            for path in before["feature_keys"].get(k,[]):
                output[path] = self.original_value(path,data)
            output.update(options.get(k,{}))
        if "pipeline" in common and ROOTS[BMS]+"pipelines" in before["expected"]:
            path = ROOTS[BMS]+"pipelines"
            output[path] = self.pipeline_value(path,common["pipeline"])

        return {k:v for k,v in output.items() if self.platform.read(k)!=v}

    def pipeline_value(self,path,pipeline):
        # unpack() recursively removes nested variants; preserve them by indexing.
        schema_settings, _, key = self.platform.registry[path]
        typed = schema_settings.get_value(key)
        pipelines = {}
        for i in range(typed.n_children()):
            item = typed.get_child_value(i)
            name = item.get_child_value(0).get_string()
            definition = item.get_child_value(1)
            pipelines[name] = {definition.get_child_value(j).get_child_value(0).get_string():
                               definition.get_child_value(j).get_child_value(1).get_variant()
                               for j in range(definition.n_children())}
        pipelines["pipeline_desktop_studio"] = pipeline
        return GLib.Variant("a{sa{sv}}", pipelines).print_(True)

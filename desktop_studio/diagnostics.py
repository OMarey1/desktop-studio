"""Read-only checks. Never include application lists, raw errors or file names in doctor."""
import os
import shutil
from . import __version__
from .catalog import required_extensions, profile, BMS, ROOTS
from .engine import feature_settings
from .resources import WIDGET, WIDGETS


def doctor(engine):
    try:
        engine.check_baselines(engine.read_state())
        backup = "verified" if engine.original.exists() else "not-created"
    except Exception:
        backup = "invalid"
    try:
        shell = engine.platform.shell_version()
    except Exception:
        shell = "unknown"
    return dict(version=__version__, shell=shell if shell.isdecimal() else "unknown",
                wayland=os.getenv("XDG_SESSION_TYPE") == "wayland",
                backup=backup, recovery_required=engine.journal.exists(),
                trial=(engine.directory/"trial.json").exists(),
                tools={name:bool(shutil.which(name)) for name in
                       ("dconf","gsettings","systemd-run","localsearch","pdftoppm")})


def plan(engine, value):
    value = profile(value)
    state = engine.read_state()
    engine.check_baselines(state)
    f = value["features"]
    old = state["applied"]
    maps, common = feature_settings(value)
    shortcut = engine.extra.shortcut() if f["search"] else None
    maps.update(engine.extra.settings(f, shortcut))
    if "pipeline" in common:
        common[ROOTS[BMS]+"pipelines"] = common.pop("pipeline")
    keys = {k for mapping in maps.values() for k in mapping} | set(common)
    files = []
    if f["finder"] or f["gtk4"]:
        files.append("css")
    if f["preview"]:
        files.append("preview")
    extensions=required_extensions(value)
    if any(f[k] for k in WIDGETS):
        extensions.append(WIDGET)
        files.append("widgets")
    if f["search"]:
        files.append("binding")
    return dict(enable=[k for k in f if f[k] and not old["features"][k]],
                disable=[k for k in f if not f[k] and old["features"][k]],
                sliders={k:v for k,v in value["sliders"].items() if v!=old["sliders"][k]},
                shortcut=shortcut, extensions=extensions,
                manage=files, restore_files=sorted(set(state.get("managed",[]))-set(files)),
                settings=sorted(keys), restore_keys=sorted(set(state["expected"])-keys),
                blocked=engine.journal.exists() or (engine.directory/"trial.json").exists())

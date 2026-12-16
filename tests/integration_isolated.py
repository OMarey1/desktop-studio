"""Run inside dbus-run-session with a temporary XDG_CONFIG_HOME. Never on the main bus."""
import os
from pathlib import Path
import tempfile

from desktop_studio.assets import Assets
from desktop_studio.catalog import FEATURES, ROOTS, ICON_KEY, ENABLED_KEY, DISABLED_KEY, profile
from desktop_studio.engine import Engine
from desktop_studio.platform import GnomePlatform, variant

assert os.environ.get("DESKTOP_STUDIO_ISOLATED") == "1", "Use the documented isolated test command"
assert os.environ.get("XDG_CONFIG_HOME", "").startswith("/tmp/"), "A temporary dconf home is required"

with tempfile.TemporaryDirectory(prefix="desktop-studio-integration-") as directory:
    root = Path(directory)
    platform = GnomePlatform()
    assets = Assets(root / "data", Path.home() / ".cache/desktop-studio")
    engine = Engine(platform, assets, root / "state")
    platform.write(ICON_KEY, "'OriginalIntegrationIcons'")
    platform.write(ENABLED_KEY, variant(["existing@test"], "as"))
    before = {r: platform.dump(r) for r in ROOTS.values()}
    css = engine.extra.paths["css"]
    css.parent.mkdir(exist_ok=True,parents=True)
    external = root/"original.css"
    external.write_text("/* existing override */")
    css.symlink_to(external)
    original_icon = platform.read(ICON_KEY)
    selected = profile()
    selected["features"] = dict.fromkeys(FEATURES, True)
    selected["features"]["studio_dock"] = False
    selected["features"]["weather"] = False
    selected["features"]["terminal"] = bool(engine.extra.terminal)
    result = engine.apply(selected, print)
    assert result["pending"], "An isolated bus must require a real GNOME login"
    assert platform.effective(ROOTS[next(u for u in ROOTS if 'blur-my' in u)] + 'applications/blur') is False
    assert platform.effective(ICON_KEY) != "OriginalIntegrationIcons"
    assert external.read_text() in css.read_text()
    assert not css.is_symlink()
    css.write_text("/* local customization */")
    engine.restore_original(print)
    assert css.is_symlink() and css.resolve()==external
    assert any(p.read_text()=="/* local customization */" for p in (engine.directory/"conflicts").glob("*/css"))
    assert not engine.extra.paths["preview"].exists()
    assert before == {r: platform.dump(r) for r in ROOTS.values()}
    assert platform.read(ICON_KEY) == original_icon
    assert platform.effective(ENABLED_KEY) == ["existing@test"]
    assert platform.read(DISABLED_KEY) is None
    assert not any(p.exists() for p in assets.targets().values())
    engine.restore_original()
    engine.apply(selected)
    # Simulate an external extension added after the preset, then preserve it on restore.
    platform.write(ENABLED_KEY, variant([*(platform.effective(ENABLED_KEY) or []), "later@test"], "as"))
    engine.restore_original()
    assert platform.effective(ENABLED_KEY) == ["existing@test", "later@test"]
    print("PASS: real dconf/GSettings, all packages, typed pipeline, exact restore, offline reapply, and unrelated extension preservation")

    from desktop_studio.recovery import trial, export_backup
    from unittest.mock import patch
    from desktop_studio import recovery
    import subprocess
    original_run = subprocess.run
    def no_timer(cmd,*args,**kwargs):
        if cmd[0]!="systemd-run":
            return original_run(cmd,*args,**kwargs)
    small=profile()
    small["features"]["finder"]=True
    engine.apply(small)
    assert not css.is_symlink()
    engine.undo()
    assert css.is_symlink()
    small["features"].update(finder=False,wallpaper=True)
    engine.apply(small)
    path="/org/gnome/desktop/background/picture-uri"
    active=platform.read(path)
    with patch.object(recovery.subprocess,"run",no_timer):
        trial(engine,profile())
        assert platform.read(path)!=active
        trial(engine,action="cancel")
        assert platform.read(path)==active
        trial(engine,profile())
        trial(engine,action="keep")
        assert not engine.read_state()["applied"]["features"]["wallpaper"]
    engine.undo()
    assert platform.read(path)==active
    engine.restore_original()
    assert Path(export_backup(engine)).exists()
    print("PASS: symlink, CSS conflict, mixed features, trial, undo, archive")

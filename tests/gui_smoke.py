"""Render the real GTK interface with an isolated fake desktop controller."""
from pathlib import Path
import sys
import tempfile
import traceback

from gi.repository import GLib
from test_engine import FakeAssets, FakePlatform
from desktop_studio.engine import Engine
from desktop_studio.ui import StudioApp
import gi
gi.require_version("Gsk", "4.0")
from gi.repository import Gtk, Gsk

temporary = tempfile.TemporaryDirectory(prefix="desktop-studio-gui-")
root = Path(temporary.name)
platform = FakePlatform()
engine = Engine(platform, FakeAssets(root / "data", root / "cache"), root / "state")
app = StudioApp(engine)
failures = []


def exercise():
    try:
        window = app.window
        assert window is not None
        assert platform.writes == 0
        assert not engine.original.exists()
        window.switches["glass_dock"].set_active(True)
        window.switches["animated_dock"].set_active(True)
        window.scales["magnification"].set_value(1.7)
        assert window.staged["features"]["glass_dock"]
        assert window.staged["sliders"]["magnification"] == 1.7
        assert platform.writes == 0, "Staging must not change desktop settings"
        window.refresh()
        assert window.staged["features"]["glass_dock"], "Refresh must preserve pending choices"
        window.perform("apply")
        GLib.timeout_add(200, after_apply)
    except Exception as exc:
        failures.append(exc)
        app.quit()
    return False


def after_apply():
    if app.window.busy:
        return True
    try:
        window = app.window
        assert engine.original.exists()
        assert engine.read_state()["applied"]["features"]["animated_dock"]
        paintable = Gtk.WidgetPaintable.new(window.get_content())
        snapshot = Gtk.Snapshot()
        snapshot.render_background(window.get_style_context(), 0, 0, window.get_width(), window.get_height())
        paintable.snapshot(snapshot, window.get_width(), window.get_height())
        node = snapshot.to_node()
        renderer = Gsk.Renderer.new_for_surface(window.get_surface())
        texture = renderer.render_texture(node, None)
        target = Path(__file__).resolve().parents[1] / ".test-artifacts/window.png"
        target.parent.mkdir(exist_ok=True)
        texture.save_to_png(str(target))
        renderer.unrealize()
        print("Screenshot:", target)
        window.perform("restore")
        GLib.timeout_add(200, after_restore)
    except Exception as exc:
        traceback.print_exc()
        failures.append(exc)
        app.quit()
    return False


def after_restore():
    if app.window.busy:
        return True
    try:
        assert not any(engine.read_state()["applied"]["features"].values())
        assert not any(w.get_active() for w in app.window.switches.values())
        assert not engine.journal.exists()
        print("PASS: GTK startup, staged switches/sliders, refresh, Apply selected, Restore original, and rendering")
    except Exception as exc:
        failures.append(exc)
    app.quit()
    return False


GLib.timeout_add(900, exercise)
GLib.timeout_add_seconds(20, lambda: (failures.append(RuntimeError("GUI test timed out")), app.quit(), False)[-1])
app.run(["desktop-studio-gui-test"])
temporary.cleanup()
if failures:
    for error in failures:
        print(type(error).__name__ + ": " + str(error), file=sys.stderr)
    raise SystemExit(1)

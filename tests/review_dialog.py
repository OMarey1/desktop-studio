"""Cancel a review without changing the desktop. Run via review_dialog.sh."""
from gi.repository import GLib
from desktop_studio.__main__ import create_engine
from desktop_studio.ui import StudioApp
from pathlib import Path
assert str(Path.home()).startswith("/tmp/")
app = StudioApp(create_engine())
passed=[]
def start():
    app.window.perform('all')
    GLib.timeout_add(600,finish)
    return False
def finish():
    dialog=app.window.get_visible_dialog()
    assert dialog and not app.engine.original.exists()
    dialog.close()
    assert not app.engine.original.exists()
    passed.append(True)
    app.quit()
    return False
GLib.timeout_add(600,start)
GLib.timeout_add_seconds(6,app.quit)
app.run(["test"])
assert passed

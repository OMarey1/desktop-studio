"""Measure a brief GTK transition sample against a real compositor."""
import gi
gi.require_version("Gtk","4.0")
from gi.repository import Gtk,GLib
from statistics import median
from desktop_studio.__main__ import create_engine
from desktop_studio.ui import StudioApp
app = StudioApp(create_engine())
frames=[]
def tick(widget,clock):
    frames.append(clock.get_frame_time())
    return True
pages = iter(["appearance","glass","motion","productivity","recovery","overview"])
def switch():
    page=next(pages,None)
    if page:
        app.window.stack.set_visible_child_name(page)
        return True
    elapsed = sorted((b-a)/1000 for a,b in zip(frames,frames[1:]))
    if elapsed:
        print("Frame clock intervals in ms",len(elapsed),median(elapsed),elapsed[int(len(elapsed)*.95)])
    app.quit()
    return False
def start():
    app.window.add_tick_callback(tick)
    GLib.timeout_add(320,switch)
    return False
GLib.timeout_add(1100,start)
app.run(["frame-sample"])

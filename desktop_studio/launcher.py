"""Local app and file search, calculator and Nautilus preview."""
import ast
import operator
from pathlib import Path
import subprocess
from concurrent.futures import ThreadPoolExecutor
import gi
gi.require_version("Gtk","4.0")
gi.require_version("Adw","1")
from gi.repository import Gtk, Gdk, Gio, GLib, Adw

def calculate(text):
    ops = {ast.Add:operator.add, ast.Sub:operator.sub, ast.Mult:operator.mul,
           ast.Div:operator.truediv, ast.Mod:operator.mod, ast.USub:operator.neg, ast.UAdd:operator.pos}
    def evaluate(node):
        if isinstance(node,ast.Constant) and type(node.value) in (int,float):
            return node.value
        if isinstance(node,ast.UnaryOp):
            return ops[type(node.op)](evaluate(node.operand))
        if isinstance(node,ast.BinOp):
            return ops[type(node.op)](evaluate(node.left),evaluate(node.right))
        raise ValueError()
    if len(text)<=100:
        try:
            return str(evaluate(ast.parse(text,mode="eval").body))
        except (ValueError,KeyError,ArithmeticError,SyntaxError,TypeError):
            pass


def file_matches(query):
    try:
        result = subprocess.run(["localsearch","search","-f","-l","6","--",query],
                                capture_output=True,text=True,timeout=3)
        for line in result.stdout.splitlines():
            if line.strip().startswith("file:///"):
                path = Gio.File.new_for_uri(line.strip()).get_path()
                if path and Path(path).exists():
                    yield Path(path)
    except (OSError,subprocess.TimeoutExpired):
        return


def preview(path,box):
    box.append(Gtk.Label(label=path.name,css_classes=["title-3"],ellipsize=3))
    if not path.is_file():
        box.append(Gtk.Label(label="Select a regular file in Files."))
        return
    size = path.stat().st_size
    mime = Gio.content_type_guess(str(path),None)[0]
    box.append(Gtk.Label(label=f"{mime}   •   {size:,} bytes",css_classes=["dim-label"]))
    if mime.startswith("image/") and size<24000000:
        box.append(Gtk.Picture.new_for_filename(str(path)))
    elif mime=="application/pdf":
        try:
            png = subprocess.check_output(["pdftoppm","-scale-to","640","-singlefile","-png",str(path)],timeout=5)
            box.append(Gtk.Picture.new_for_paintable(Gdk.Texture.new_from_bytes(GLib.Bytes.new(png))))
        except (OSError,subprocess.SubprocessError,GLib.Error):
            box.append(Gtk.Label(label="No thumbnail available"))
    elif Gio.content_type_is_a(mime,"text/plain") or mime=="application/json":
        with path.open("rb") as f:
            text = f.read(64000).decode(errors="replace").replace(chr(0),"")
        view = Gtk.TextView(editable=False,monospace=True,wrap_mode=Gtk.WrapMode.WORD_CHAR)
        view.get_buffer().set_text(text)
        box.append(Gtk.ScrolledWindow(child=view,vexpand=True))


def search(win,box):
    entry = Gtk.SearchEntry(placeholder_text="Search apps, files, actions or calculate…",height_request=50)
    box.append(entry)
    rows = Gtk.ListBox(css_classes=["boxed-list"],selection_mode=Gtk.SelectionMode.SINGLE)
    box.append(Gtk.ScrolledWindow(child=rows,vexpand=True,hscrollbar_policy=Gtk.PolicyType.NEVER))
    apps = sorted((a for a in Gio.AppInfo.get_all() if a.should_show()),key=lambda a:a.get_display_name())
    def add(title,icon,callback):
        line = Gtk.Box(spacing=14,margin_top=9,margin_bottom=9,margin_start=14,margin_end=14)
        line.append(Gtk.Image(gicon=icon,pixel_size=30))
        line.append(Gtk.Label(label=title,ellipsize=3,xalign=0,hexpand=True))
        row = Gtk.ListBoxRow(child=line)
        row.action = callback
        rows.append(row)
        if not rows.get_selected_row():
            rows.select_row(row)
    def open_row(_,row):
        if row:
            try:
                row.action()
                win.close()
            except (GLib.Error,OSError) as error:
                entry.set_placeholder_text(str(error))
    def files(q,paths):
        if win.get_visible() and entry.get_text().strip()==q:
            for p in paths:
                add(p.name+"   ·   "+str(p.parent),Gio.ThemedIcon.new("text-x-generic"),
                    lambda p=p:Gio.AppInfo.launch_default_for_uri(p.as_uri(),None))
        return False
    executor = ThreadPoolExecutor(max_workers=1)
    pending = None
    def update(*_):
        nonlocal pending
        if pending:
            pending.cancel()
        rows.remove_all()
        query = entry.get_text().strip()
        q = query.casefold()
        answer = calculate(query)
        if answer:
            add("= "+answer+"    ·    Copy result",Gio.ThemedIcon.new("accessories-calculator"),
                lambda:win.get_clipboard().set(answer))
        for title,icon,cmd in (("System Settings","preferences-system",["gnome-control-center"]),
                               ("Lock Screen","system-lock-screen",["loginctl","lock-session"]),
                               ("Files • Home","folder",["nautilus",str(Path.home())])):
            if q in title.casefold():
                add(title,Gio.ThemedIcon.new(icon),lambda cmd=cmd:subprocess.Popen(cmd))
        matches = [a for a in apps if q in a.get_display_name().casefold()]
        matches.sort(key=lambda a:not a.get_display_name().casefold().startswith(q))
        for a in matches[:6]:
            add(a.get_display_name(),a.get_icon(),lambda a=a:a.launch([],None))
        if len(q)>=2:
            pending = executor.submit(lambda: list(file_matches(query)))
            def done(task):
                if not task.cancelled() and not task.exception():
                    GLib.idle_add(files,query,task.result())
            pending.add_done_callback(done)
    win.connect("close-request", lambda *_: executor.shutdown(wait=False,cancel_futures=True))
    def navigate(_,key,*args):
        if key not in (Gdk.KEY_Up,Gdk.KEY_Down):
            return False
        row = rows.get_selected_row()
        if row:
            nxt = rows.get_row_at_index(row.get_index()+(1 if key==Gdk.KEY_Down else -1))
            if nxt:
                rows.select_row(nxt)
                adj = rows.get_parent().get_vadjustment()
                adj.clamp_page(nxt.get_allocation().y,nxt.get_allocation().y+nxt.get_height())
        return True
    keys=Gtk.EventControllerKey()
    keys.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)
    keys.connect("key-pressed",navigate)
    entry.add_controller(keys)
    entry.connect("search-changed",update)
    entry.connect("activate",lambda _:open_row(rows,rows.get_selected_row()))
    rows.connect("row-activated",open_row)
    entry.connect("stop-search",lambda _:win.close())
    update()
    entry.grab_focus()


def launch(filename=None):
    app = (Adw.Application(application_id="local.desktopstudio.Preview", flags=Gio.ApplicationFlags.NON_UNIQUE)
           if filename else Adw.Application(application_id="local.desktopstudio.Search"))
    def activate(_):
        if app.get_active_window() is not None:
            app.get_active_window().close()
            return
        win = Adw.ApplicationWindow(application=app,title="Quick Look" if filename else "Quick Search",
                                    default_width=660,default_height=550 if filename else 425,decorated=False)
        box = Gtk.Box(orientation=1,spacing=14,margin_start=18,margin_end=18,margin_top=18,margin_bottom=18)
        win.set_content(box)
        controller = Gtk.EventControllerKey()
        controller.connect("key-pressed",lambda _,key,*a:(win.close() or True) if key==Gdk.KEY_Escape else False)
        win.add_controller(controller)
        if filename:
            preview(Path(filename),box)
        else:
            search(win,box)
        close = Gtk.Button(label="Close   Esc",halign=Gtk.Align.END)
        close.connect("clicked",lambda _:win.close())
        box.append(close)
        win.present()
    app.connect("activate",activate)
    return app.run(["desktop-studio-quick"])

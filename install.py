#!/usr/bin/python3
"""Install a complete version before switching the user-local launchers."""
import argparse
import fcntl
import hashlib
import subprocess
import stat
import json
import os
from pathlib import Path
import shutil
import tempfile
from desktop_studio import __version__
from desktop_studio.recovery import replace

root = Path(__file__).resolve().parent
home = Path.home()
data = Path(os.environ.get("XDG_DATA_HOME", home / ".local/share"))
state = Path(os.environ.get("XDG_STATE_HOME", home / ".local/state")) / "desktop-studio"
base = data/"desktop-studio"
commands = home/".local/bin"
targets = {"app": commands/"desktop-studio", "rescue": commands/"restore-desktop",
           "icon": data/"icons/hicolor/scalable/apps/local.desktopstudio.DesktopStudio.svg",
           "entry": data/"applications/local.desktopstudio.DesktopStudio.desktop"}
parser = argparse.ArgumentParser()
parser.add_argument("--migrate", action="store_true", help="Explicitly upgrade existing launchers")
parser.add_argument("--rollback", action="store_true", help="Restore the previous launcher set")
args = parser.parse_args()
base.mkdir(parents=True,exist_ok=True)
lock = (base/"installer.lock").open("a")
fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
if state.exists():
    operation_lock = (state/"lock").open("a")
    fcntl.flock(operation_lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
if any((state/k).exists() for k in ("trial.json","operation.json")):
    raise SystemExit("Finish preview or recovery before switching builds.")
if any(p.is_symlink() for p in targets.values()):
    raise SystemExit("Linked launcher or icon detected. No changes made.")
pointer = base/"previous-install"
pending = base/"install-pending"
current = state/"state.json"

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.exists() else "absent"

def restore(previous):
    if (previous.parent != base or not previous.name.startswith("rollback-")
            or previous.is_symlink() or not previous.is_dir()):
        raise SystemExit("Incomplete rollback copy")
    try:
        for name in ("complete", "manifest.json"):
            item = previous/name
            if item.is_symlink() or not item.is_file():
                raise ValueError("Missing rollback metadata")
        saved = json.loads((previous/"manifest.json").read_text())
        if not isinstance(saved, dict) or set(saved) != set(targets) | {"state"}:
            raise ValueError("Incomplete rollback manifest")
        for name, expected in saved.items():
            if not isinstance(expected, str) or (expected != "absent" and
                    (len(expected) != 64 or any(c not in "0123456789abcdef" for c in expected))):
                raise ValueError("Invalid rollback checksum")
            if name in targets:
                item = previous/name
                if item.is_symlink() or (item.exists() and not item.is_file()):
                    raise ValueError("Unsafe rollback file")
                if digest(item) != expected:
                    raise ValueError("Rollback file failed verification")
    except (OSError, ValueError) as error:
        raise SystemExit("Invalid rollback copy: " + str(error)) from error
    if current.exists() and digest(current)!=saved.get("state") and json.loads(current.read_text()).get("touched"):
        raise SystemExit("Restore original before rolling back the application.")
    for k,p in targets.items():
        old = previous/k
        if old.exists():
            replace(p, old.read_bytes(), stat.S_IMODE(old.stat().st_mode))
        else:
            replace(p)
    pending.unlink(missing_ok=True)

if args.rollback or pending.exists():
    restore(Path((pending if pending.exists() else pointer).read_text()))
    print("Previous launchers restored. Backups and settings are unchanged.")
    raise SystemExit(0 if args.rollback else "Interrupted installation recovered. Run installer again.")
if any(p.exists() for p in targets.values()) and not args.migrate:
    raise SystemExit("Existing installation. Use --migrate to save and replace launchers. Desktop changes require Apply.")
previous = Path(tempfile.mkdtemp(prefix="rollback-",dir=base))
for k,p in targets.items():
    if p.exists():
        shutil.copy2(p,previous/k)
manifest = {k:digest(previous/k) for k in targets}
manifest["state"] = digest(current)
replace(previous/"manifest.json",json.dumps(manifest).encode())
(previous/"complete").touch()
dest = Path(tempfile.mkdtemp(prefix=__version__+"-",dir=base))
for kind in ("app","rescue"):
    shutil.copytree(root/"desktop_studio",dest/kind/"desktop_studio",
        ignore=shutil.ignore_patterns("__pycache__", "*.pyc", *(["ui.py","launcher.py"] if kind=="rescue" else [])))
for name in ("README.md","LICENSE","THIRD_PARTY_NOTICES.md"):
    shutil.copy2(root/name,dest/name)
def switch():
    replace(pointer,str(previous).encode(),0o600)
    for kind in ("rescue","app"):
        args_expr = "['--restore-original']" if kind=="rescue" else ""
        script = f"""#!/usr/bin/python3
import sys
sys.path.insert(0, {str(dest/kind)!r})
from desktop_studio.__main__ import main
raise SystemExit(main({args_expr}))
"""
        replace(targets[kind],script.encode(),0o755)
    replace(targets["icon"],(root/"data"/targets["icon"].name).read_bytes())
    cmd = str(targets["app"]).replace("%","%%")
    for ch in ('\\','"','`','$'):
        cmd = cmd.replace(ch,'\\'+ch)
    replace(targets["entry"],f"""[Desktop Entry]
Type=Application
Name=Desktop Studio
Comment=Customize GNOME and restore your desktop
Exec="{cmd}"
Icon=local.desktopstudio.DesktopStudio
Terminal=false
Categories=Settings;DesktopSettings;
Keywords=desktop;glass;dock;animations;restore;
StartupNotify=true
""".encode())

def check(command, cwd):
    output = subprocess.check_output(command, cwd=cwd, timeout=15, text=True)
    result = json.loads(output)
    if (result["version"] != __version__ or result["backup"]=="invalid"
            or result["recovery_required"] or result["trial"]):
        raise RuntimeError("Installed build failed diagnostics")

replace(pending,str(previous).encode())
try:
    switch()
    check([str(targets["app"]), "--doctor"], dest)
    check(["/usr/bin/python3", "-m", "desktop_studio", "--doctor"], dest/"rescue")
    pending.unlink()
except BaseException:
    restore(previous)
    raise
print(f"Installed Desktop Studio {__version__}. Desktop settings unchanged.")

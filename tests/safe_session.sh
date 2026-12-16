#!/bin/bash
set -euo pipefail
temp=$(mktemp -d)
trap 'rm -rf -- "$temp"' EXIT
export HOME="$temp" XDG_CONFIG_HOME="$temp/config" XDG_DATA_HOME="$temp/data" XDG_STATE_HOME="$temp/state" XDG_CACHE_HOME="$temp/cache" XDG_RUNTIME_DIR="$temp"
unset DBUS_SESSION_BUS_ADDRESS DISPLAY WAYLAND_DISPLAY
dbus-run-session -- bash -eu <<'INNER'
python3 install.py
app="$HOME/.local/bin/desktop-studio"
"$app" --version
"$app" --doctor
"$app" --dry-run --apply-all
test ! -e "$XDG_STATE_HOME/desktop-studio"
test ! -e "$XDG_CACHE_HOME/desktop-studio"
mkdir -p "$XDG_CONFIG_HOME/gtk-4.0"
echo '/* user stylesheet */' > "$HOME/source.css"
ln -s "$HOME/source.css" "$XDG_CONFIG_HOME/gtk-4.0/gtk.css"
for repeat in 1 2; do
    "$app" --apply-all
    grep -q 'floating-bar' "$XDG_CONFIG_HOME/gtk-4.0/gtk.css"
    "$HOME/.local/bin/restore-desktop"
    test -L "$XDG_CONFIG_HOME/gtk-4.0/gtk.css"
    test -z "$(dconf read /org/gnome/settings-daemon/plugins/media-keys/custom-keybindings)"
done
python3 - <<'PY'
import json
from desktop_studio.catalog import aurora
from desktop_studio.__main__ import create_engine
from desktop_studio.resources import WIDGET
e=create_engine()
value=aurora()
assert WIDGET in e.apply(value)["pending"]
assert e.extra.dirs[WIDGET].exists()
cfg=e.extra.paths["widgets"]
initial=cfg.read_bytes()
assert json.loads(initial)["glass_dock"]
assert json.loads(initial)["dock_show_apps"]
assert json.loads(initial)["dock_all_monitors"]
value["features"]["dock_all_monitors"]=False
value["features"]["dock_show_apps"]=False
value["sliders"]["magnification"]=1.75
e.apply(value)
assert json.loads(cfg.read_bytes())["magnification"]==1.75
assert not json.loads(cfg.read_bytes())["dock_show_apps"]
assert not json.loads(cfg.read_bytes())["dock_all_monitors"]
e.undo()
assert cfg.read_bytes()==initial
from desktop_studio.recovery import tree_hashes
from desktop_studio.assets import atomic_json
# Simulate an older installation without the dock module.
extension=e.extra.dirs[WIDGET]
(extension/"dock.js").unlink()
state=e.read_state()
state["asset_versions"][WIDGET]=tree_hashes(extension)
atomic_json(e.state_file,state)
e.apply(value)
assert (extension/"dock.js").is_file()
assert e.read_state()["asset_versions"][WIDGET]==tree_hashes(extension)
PY
cp "$app" "$HOME/before"
cp "$HOME/.local/bin/restore-desktop" "$HOME/rescue"
python3 install.py --migrate
python3 install.py --rollback
cmp "$app" "$HOME/before"
cmp "$HOME/.local/bin/restore-desktop" "$HOME/rescue"
# Force a failed post-switch diagnostic in a disposable installer copy.
mkdir "$HOME/broken"
cp -r install.py desktop_studio LICENSE README.md THIRD_PARTY_NOTICES.md data "$HOME/broken/"
echo 'raise RuntimeError("simulated diagnostic failure")' >> "$HOME/broken/desktop_studio/diagnostics.py"
if python3 "$HOME/broken/install.py" --migrate 2>"$HOME/failure"; then exit 1; fi
grep -q -- "--doctor" "$HOME/failure"
cmp "$app" "$HOME/before"
cmp "$HOME/.local/bin/restore-desktop" "$HOME/rescue"
# A hard interruption leaves a rollback marker for the next invocation.
base="$XDG_DATA_HOME/desktop-studio"
cp "$base/previous-install" "$base/install-pending"
echo interrupted > "$app"
if python3 install.py --migrate; then exit 1; fi
test ! -e "$base/install-pending"
cmp "$app" "$HOME/before"
"$HOME/.local/bin/restore-desktop"
test ! -e "$XDG_CONFIG_HOME/desktop-studio/widgets.json"
test ! -e "$XDG_DATA_HOME/gnome-shell/extensions/bay-desktop@desktop-studio.local"
test -z "$(dconf read /org/gnome/shell/enabled-extensions)"
cp "$app" "$HOME/old"
python3 install.py --migrate
python3 install.py --rollback
cmp "$app" "$HOME/old"
"$HOME/.local/bin/restore-desktop"
INNER

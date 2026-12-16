set -eu
temp=$(mktemp -d)
trap 'rm -rf -- "$temp"' EXIT
export HOME="$temp" XDG_CONFIG_HOME="$temp/config" XDG_DATA_HOME="$temp/data" XDG_STATE_HOME="$temp/state" XDG_CACHE_HOME="$temp/cache" XDG_RUNTIME_DIR="$temp"
export GDK_BACKEND=x11 GSK_RENDERER=cairo PYTHONPATH=.
xvfb-run -a dbus-run-session -- python3 tests/review_dialog.py

set -eu
python3 -m desktop_studio --search &
first=$!
trap 'kill "$first" 2>/dev/null || true' EXIT
timeout 8 gdbus wait --session local.desktopstudio.Search
sleep 1
kill -0 "$first"
timeout 6 python3 -m desktop_studio --search
wait "$first"
trap - EXIT

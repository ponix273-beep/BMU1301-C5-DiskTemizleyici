#!/bin/bash
# GNOME Shell'i ayrı bir D-Bus oturumunda sanal çıkışlarla başlat.
set -eu
if [ "${1:-}" != "session" ]; then
    dbus-run-session -- bash "$0" session 1280x720
    dbus-run-session -- bash "$0" session 1024x768 1280x720
    exit
fi
shift
export XDG_SESSION_TYPE=wayland
export XDG_CURRENT_DESKTOP=GNOME
export LIBGL_ALWAYS_SOFTWARE=1
export WAYLAND_DISPLAY="c5-$BASHPID"
args=()
for resolution in "$@"; do
    args+=("--virtual-monitor=$resolution")
done
scratch=$(mktemp -d)
trap 'kill "$shell_pid" 2>/dev/null || true' EXIT
gnome-shell --headless --no-x11 --wayland --wayland-display="$WAYLAND_DISPLAY" "${args[@]}" > "$scratch/log" 2>&1 &
shell_pid=$!
for i in {1..120}; do
    if [ -S "$XDG_RUNTIME_DIR/$WAYLAND_DISPLAY" ]; then break; fi
    if ! kill -0 "$shell_pid" 2>/dev/null; then tail -20 "$scratch/log"; exit 1; fi
    sleep 1
done
timeout 90 wayland-info > "$scratch/info"
grep -E "wl_output|width:|height:|scale:" "$scratch/info" | head -18
echo test > "$scratch/sample.tmp"
python3 temiz.py "$scratch"
kill "$shell_pid"
wait "$shell_pid" || true
trap - EXIT

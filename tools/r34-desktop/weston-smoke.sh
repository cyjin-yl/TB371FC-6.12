#!/bin/sh
# SPDX-License-Identifier: MIT
# Run from a local seat in a separately prepared Linux rootfs, not R34 BusyBox.
set -eu
die() { printf '%s\n' "$*" >&2; exit 1; }
mode=${1:-preflight}
renderer=${2:-pixman}
case "$mode" in preflight|launch) ;; *) die 'usage: weston-smoke.sh [preflight|launch] [pixman|gl]';; esac
case "$renderer" in pixman|gl) ;; *) die 'renderer must be pixman or gl';; esac
[ -c /dev/dri/card0 ] || die 'no DRM card0'
[ "$(cat /sys/class/drm/card0-DSI-1/status)" = connected ] || die 'DSI-1 not connected'
grep -qx 2944x1840 /sys/class/drm/card0-DSI-1/modes || die 'native DSI mode missing'
touch_found=no
for f in /sys/class/input/input*/name; do
    [ -r "$f" ] || continue
    if grep -qx NVTCapacitiveTouchScreen "$f"; then touch_found=yes; fi
done
[ "$touch_found" = yes ] || die 'Novatek touchscreen not registered'
command -v weston >/dev/null 2>&1 || die 'install Weston in a separate test rootfs'
command -v weston-simple-touch >/dev/null 2>&1 || die 'Weston touch example not installed'
[ "$(id -u)" -ne 0 ] || die 'use an unprivileged local seat login'
[ -n "${XDG_RUNTIME_DIR:-}" ] && [ -d "$XDG_RUNTIME_DIR" ] &&
    [ -O "$XDG_RUNTIME_DIR" ] && [ "$(stat -c %a "$XDG_RUNTIME_DIR")" = 700 ] ||
    die 'need private seat-owned XDG_RUNTIME_DIR'
socket=wayland-tb371fc-smoke
[ ! -e "$XDG_RUNTIME_DIR/$socket" ] && [ ! -L "$XDG_RUNTIME_DIR/$socket" ] ||
    die 'smoke socket already exists'
printf 'preflight OK; DRM DSI-1 2944x1840, Novatek registered, renderer=%s (not tested)\n' "$renderer"
if [ "$mode" = launch ]; then
    [ -t 0 ] || die 'launch from the local VT, not USB ACM or SSH'
    case "$(tty)" in /dev/tty[0-9]*) ;; *) die 'launch requires a local VT';; esac
    exec weston --backend=drm --renderer="$renderer" --socket="$socket" --no-config
fi

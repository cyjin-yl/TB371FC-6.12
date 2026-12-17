#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# Capability inventory only. Do not open evdev, sysfs setters or a bus endpoint.
set -eu

if [ "$#" -ne 0 ]; then
    printf '%s\n' 'usage: sh read_tb371fc_pen_caps.sh' >&2
    exit 2
fi

selected=
for event in /sys/class/input/event*; do
    dev="$event/device"
    [ -r "$dev/name" ] || continue
    IFS= read -r name < "$dev/name" || continue
    [ "$name" = NVTCapacitivePen ] || continue
    if [ -n "$selected" ]; then
        printf '%s\n' 'ambiguous: more than one NVTCapacitivePen event node' >&2
        exit 4
    fi
    selected="$event"
done

if [ -z "$selected" ]; then
    printf '%s\n' 'no NVTCapacitivePen event node' >&2
    exit 3
fi

printf '%s\n' "name=NVTCapacitivePen" "node=${selected##*/}"
for kind in ev key abs; do
    IFS= read -r bits < "$selected/device/capabilities/$kind"
    case "$bits" in
        ''|*[!0-9a-fA-F\ ]*)
            printf 'invalid capability mask: %s\n' "$kind" >&2
            exit 5
            ;;
    esac
    printf '%s=%s\n' "$kind" "$bits"
done
printf '%s\n' 'capabilities only; no inking result'

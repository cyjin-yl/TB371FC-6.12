#!/usr/bin/env bash
# Build an optional PS5169 module. The caller supplies an isolated prepared tree.
set -euo pipefail
if [ "$#" -lt 2 ]; then
    echo "usage: $0 KERNEL_SOURCE KERNEL_OUTPUT [make arguments...]" >&2
    exit 2
fi
repo="$(cd "$(dirname "$0")/../../.." && pwd)"
kernel_source="$(realpath "$1")"
kernel_output="$(realpath "$2")"
shift 2
test -f "$kernel_output/Module.symvers"
test -f "$kernel_output/include/config/kernel.release"
exec make -C "$kernel_source" O="$kernel_output" ARCH=arm64 LLVM=1 \
    M="$repo/mainline-port/drivers/usb/typec/mux" -j2 "$@" modules

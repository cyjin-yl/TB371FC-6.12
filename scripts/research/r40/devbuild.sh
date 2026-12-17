#!/bin/bash
# Incremental TB371FC kernel build in the pinned container, with the shared ccache.
# devbuild.sh [make targets...]   (default: Image modules)
# B is the work root on the build host; W holds run/build/{prepared/linux-6.12.114,out,toolchain,binutils}
# and cache-wrapper, as produced by the CI kernel bundle recipe.
set -euo pipefail
B=${TB_WORK:-/tank/hot/tb371fc-work}
W=$B/claude-dev/work
ID=fe52f76203b9376ff2d1c5c33779b99698f39de50883950f24901e4fd70ccafe
T=/work/run/build/toolchain/gcc-14.2.0-nolibc/aarch64-linux/bin/aarch64-linux-
N=/work/run/build/binutils/install/bin/aarch64-linux-
[ $# -gt 0 ] || set -- Image modules
exec 9>$B/claude-dev/devbuild.lock; flock -n 9
# LOCALVERSION= keeps the release string free of the "+" a git tree would add,
# so modules match /lib/modules/6.12.114-tb371fc-icc1.
podman run --rm --cpus=12 --memory=20g --pull=never --network=none \
  -v $W:/work -v $B/.ccache-gcc14-aarch64:/cache \
  -e PATH=/work/cache-wrapper:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin \
  -e CCACHE_DIR=/cache -e CCACHE_COMPILERCHECK=content -e CCACHE_BASEDIR=/work \
  -e CCACHE_STATSLOG=/work/ccache-build.statslog \
  -e LC_ALL=C -e LANG=C -e TZ=UTC -e KBUILD_BUILD_USER=tb371fc-ci -e KBUILD_BUILD_HOST=github-actions \
  -e KBUILD_BUILD_VERSION=1 -e "KBUILD_BUILD_TIMESTAMP=2026-12-11 00:00:00 +0000" \
  $ID make --no-print-directory -C /work/run/build/prepared/linux-6.12.114 O=/work/run/build/out \
    ARCH=arm64 CROSS_COMPILE=$T HOSTCC=gcc LOCALVERSION= KBUILD_MODPOST_WARN= KBUILD_MODPOST_NOFINAL= \
    "CC=${T}gcc -B/work/run/build/binutils/install/aarch64-linux/bin/" \
    LD=${N}ld AR=${N}ar NM=${N}nm OBJCOPY=${N}objcopy OBJDUMP=${N}objdump READELF=${N}readelf STRIP=${N}strip \
    -j12 "$@"

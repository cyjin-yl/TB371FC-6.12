#!/bin/bash
# SPDX-License-Identifier: AGPL-3.0-only
# One-time: clone GPT's last signed build tree into a private incremental dev tree.
set -euo pipefail
B=/tank/hot/tb371fc-work
S=$B/.mic52-q6asm-signed-sibling.T6RCuV
W=$B/claude-dev/work
mkdir -p $W/run/build
for d in prepared out toolchain binutils; do [ -e $W/run/build/$d ] || cp -a --reflink=auto $S/run/build/$d $W/run/build/$d; done
[ -e $W/cache-wrapper ] || cp -a $S/cache-wrapper $W/cache-wrapper
cd $W/run/build/prepared/linux-6.12.114
[ -d .git ] || { git init -q; git add -A >/dev/null; git -c user.name=dev -c user.email=dev@localhost commit -qm "producer-prepared 6.12.114 (mic52 q6asm profile)"; }
git log --oneline | head -2; du -sh $W

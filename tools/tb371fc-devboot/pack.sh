#!/bin/bash
# SPDX-License-Identifier: AGPL-3.0-only
# Package the dev build: Image + matching signed modules in the ramdisk + DTB -> boot image.
# pack.sh NAME DTB CMDLINEFILE   (env: B=dev root, BASE_RAMDISK=, PACK=, BOOTMENU=, STOCK_RECOVERY=, EXTRA_MODS=, ALL_MODULES=1)
set -euo pipefail
NAME=$1; DTB=$2; CMD=$3
B=${B:-/tank/hot/tb371fc-work/claude-dev}; W=$B/work/run/build; O=$B/img-$NAME
REL=6.12.114-tb371fc-icc1
mkdir -p $O; X=$(mktemp -d $O/rd.XXXX)
INST=$W/inst-$NAME
"$(dirname "$0")/devbuild.sh" modules_install INSTALL_MOD_PATH=/work/run/build/inst-$NAME INSTALL_MOD_STRIP=1 > $O/modules_install.log 2>&1
( cd $X && zcat ${BASE_RAMDISK:-$B/kb1/ramdisk} | cpio -id 2>/dev/null )
M=$X/lib/modules/$REL; I=$INST/lib/modules/$REL
n=0
while read -r f; do r=${f#$M/}; test -f $I/$r || { echo "missing $r"; exit 1; }; cp $I/$r $f; n=$((n+1)); done < <(find $M -name '*.ko')
# ALL_MODULES=1: every module of the build. Systems on the card get their modules
# from this ramdisk (init lends them read-only), so a general-purpose root such as
# Fedora needs the whole set; it is about 18 MB compressed.
if [ "${ALL_MODULES:-}" = 1 ]; then
  rm -rf $M; mkdir -p $M; cp -a $I/. $M/; n=$(find $M -name '*.ko' | wc -l)
fi
# audio modules (were a separate manual set in the root filesystem)
for m in qcom_q6v5_pas soundwire-qcom snd-soc-lpass-rx-macro snd-soc-lpass-tx-macro snd-soc-lpass-va-macro \
         snd-soc-wcd938x snd-soc-wcd938x-sdw snd-soc-sm8250 snd-soc-tfa98xx ${EXTRA_MODS:-}; do
  f=$(find $I -name "$m.ko" | head -1); test -n "$f"; r=${f#$I/}; install -D -m 644 $f $M/$r; n=$((n+1))
done
# boot menu: this folder's /init and the static tb-bootmenu binary
# (cargo build --release --target aarch64-unknown-linux-musl in tools/tb-bootmenu)
install -m 755 "$(dirname "$0")/init" $X/init
install -D -m 755 ${BOOTMENU:-$(dirname "$0")/../tb-bootmenu/target/aarch64-unknown-linux-musl/release/tb-bootmenu} $X/bin/tb-bootmenu
# the image's own cmdline, so a kexec'd boot image gets only what the bootloader added
install -D -m 644 $CMD $X/etc/tb-image-cmdline
# device-local: the stock recovery (prepare-stock-recovery.py). Never commit or publish an image built with it.
if [ -n "${STOCK_RECOVERY:-}" ]; then
  for f in recovery.img fdt; do install -D -m 644 $STOCK_RECOVERY/$f $X/stock-recovery/$f; done
fi
/sbin/depmod -b $X $REL
echo "modules in ramdisk: $n"
( cd $X && find . | LC_ALL=C sort | cpio -o -H newc -R 0:0 2>/dev/null | gzip -9 ) > $O/ramdisk
gzip -9 -c $W/out/arch/arm64/boot/Image > $O/kernel
python3 ${PACK:-$(dirname "$0")/../../mainline-port/scripts/pack-tb371fc-boot-v2.py} pack --kernel $O/kernel --ramdisk $O/ramdisk --dtb $DTB \
  --cmdline "$(tr -d '\n' < $CMD)" --output $O/tb371fc-$NAME.img | grep -E "image_bytes|image_sha256"
sha256sum $O/tb371fc-$NAME.img
# recovery_a is 100 MiB and its last 8 KiB hold the boot menu settings and the AVB footer; leave 1 MiB
sz=$(stat -c %s $O/tb371fc-$NAME.img)
[ $sz -le $((99 * 1024 * 1024)) ] || { echo "image is $sz bytes: too large for recovery_a"; exit 1; }

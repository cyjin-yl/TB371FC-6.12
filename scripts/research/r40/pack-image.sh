#!/bin/bash
# Package the dev build: Image + matching signed modules in the ramdisk + DTB -> boot image.
# pack-image.sh NAME DTB CMDLINEFILE
# Needs the previous image's ramdisk at $B/kb1/ramdisk (module list and init come from it)
# and the boot image packer (pack.py) next to this script's caller.
set -euo pipefail
NAME=$1; DTB=$2; CMD=$3
B=${TB_WORK:-/tank/hot/tb371fc-work}/claude-dev; W=$B/work/run/build; O=$B/img-$NAME
HERE=$(dirname "$(readlink -f "$0")")
REL=6.12.114-tb371fc-icc1
mkdir -p $O; X=$(mktemp -d $O/rd.XXXX)
INST=$W/inst-$NAME
$HERE/devbuild.sh modules_install INSTALL_MOD_PATH=/work/run/build/inst-$NAME INSTALL_MOD_STRIP=1 > $O/modules_install.log 2>&1
( cd $X && zcat $B/kb1/ramdisk | cpio -id 2>/dev/null )
M=$X/lib/modules/$REL; I=$INST/lib/modules/$REL
n=0
# EXTRA_MODS: more modules to add from the build, e.g. the flash LED set
# ("led-class-flash leds-qcom-flash v4l2-flash-led-class").
# Every module must come from this build: the kernel only accepts its own signing key.
while read -r f; do r=${f#$M/}; test -f $I/$r || { echo "missing $r"; exit 1; }; cp $I/$r $f; n=$((n+1)); done < <(find $M -name '*.ko')
for m in qcom_q6v5_pas soundwire-qcom snd-soc-lpass-rx-macro snd-soc-lpass-tx-macro snd-soc-lpass-va-macro \
         snd-soc-wcd938x snd-soc-wcd938x-sdw snd-soc-sm8250 snd-soc-tfa98xx ${EXTRA_MODS:-}; do
  f=$(find $I -name "$m.ko" | head -1); test -n "$f"; r=${f#$I/}; install -D -m 644 $f $M/$r; n=$((n+1))
done
/sbin/depmod -b $X $REL
echo "modules in ramdisk: $n"
( cd $X && find . | LC_ALL=C sort | cpio -o -H newc -R 0:0 2>/dev/null | gzip -9 ) > $O/ramdisk
gzip -9 -c $W/out/arch/arm64/boot/Image > $O/kernel
python3 ${PACK_PY:-$HOME/tb371fc-612-test/pack.py} pack --kernel $O/kernel --ramdisk $O/ramdisk --dtb $DTB \
  --cmdline "$(tr -d '\n' < $CMD)" --output $O/tb371fc-$NAME.img | grep -E "image_bytes|image_sha256"
sha256sum $O/tb371fc-$NAME.img

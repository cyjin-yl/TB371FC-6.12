# TB371FC dev boot image: build, pack, flash

This folder holds the scripts and inputs for the r40–r50 development images. Until now they existed only on the build workstation. With them, anyone can rebuild the image that boots Debian/GNOME from the microSD card on a stock-bootloader TB371FC, without the workstation's history.

| File | What it is |
|---|---|
| `devbuild.sh` | Incremental kernel build in the pinned podman image (gcc 14.2, binutils, shared ccache). Takes `make` targets; the default is `Image modules`. A flock keeps two builds from sharing the tree. `TB_WORK` overrides `/tank/hot/tb371fc-work`. |
| `devbuild-setup.sh` | One-time setup: clones the signed CI build tree (`prepared/`, `out/`, toolchain) into a private dev tree and starts a git history in it. |
| `pack.sh` | Builds a boot v2 image from `Image`, a ramdisk and a DTB. It takes the base ramdisk, swaps in the freshly signed modules (they must match the kernel's module-signing key), adds the audio set and `EXTRA_MODS`, runs depmod and packs with `mainline-port/scripts/pack-tb371fc-boot-v2.py`. |
| `dtbswap.py` | Splits a boot v2 image into kernel, ramdisk, DTB and cmdline, or rejoins it with a new DTB. Useful for DT-only experiments with no rebuild. |
| `r50.dts` | The complete flattened device tree of r50 (the board DTB plus every TB371FC edit). `dtc -I dts -O dtb` gives r50.dtb, sha256 `10a14ea0…61eb6`, the exact file that was flashed. |
| `dts-steps/` | The same edits as a series of diffs (kb1 → r40 → r42 → r47 → r49 → r50), so each one can be reviewed or carried onto another base. See below. |
| `cmdline.txt` | The kernel cmdline of r49/r50. The bootloader appends its own `androidboot.*` arguments, including the device serial number. Never commit a cmdline read back from a running device. |
| `init` | The initramfs `/init`. It sets up the USB CDC-ACM root shell (`ttyGS0`), mounts the exFAT microSD card and runs [`tb-bootmenu`](../tb-bootmenu/README.md), which prints its choice as shell assignments. Nothing heavy loads before the choice. For a card system, `init` loads the display, touch and Wi-Fi modules, mounts the entry's root (a partition by `PARTLABEL=`/`UUID=`/`LABEL=`, or an image file on the card), overlays the modules as a read-only tmpfs on `/usr/lib/modules/<rel>` (so a root never holds a module that doesn't match the kernel) and `switch_root`s. Android, fastboot and power-off are reboots; the stock recovery and other payloads are started with kexec by the menu itself. |
| `pack.sh` env | `BOOTMENU=` (required: the binary built in [tb371fc-mainline](https://github.com/cyjin-yl/tb371fc-mainline/tree/main/tools/tb-bootmenu)), `STOCK_RECOVERY=DIR` (bundles the stock recovery; such an image is device-local), `EXTRA_MODS=`. The image must stay ≤ 99 MiB, so the menu's 4 KiB settings block at the partition's end is never overwritten. |
| `wifi-load.paths` | The order in which `init` insmods the ath11k stack. |
| `ramdisk-files.txt` | Every non-module file in the base ramdisk. |

## The base ramdisk holds firmware: rebuild it locally

The base ramdisk (`kb1/ramdisk` on the workstation) contains vendor firmware: ath11k QCA6390 `amss.bin`/`m3.bin`/`board-2.bin`, the Adreno 650 `a650_*` files, the zap shader `a650_zap.*` and the Novatek touch firmware `novatek_ts_*`. None of it may be committed. To rebuild the ramdisk on another machine:

1. Take busybox (static aarch64) and `bin/gt`, the static USB-gadget helper.
2. Copy `init` and `wifi-load.paths` from here.
3. Extract the firmware from the device's own partitions: `vendor`/`modem` for ath11k, Adreno and zap; `/vendor/firmware` for touch. Follow the paths in `ramdisk-files.txt` and the method in `docs/hardware/TB371FC-HARDWARE.md` (section "Device-local files").
4. Run `find . | cpio -o -H newc -R 0:0 | gzip -9`, then pass the result to `pack.sh` as `BASE_RAMDISK`.

## Typical loop

```sh
# kernel change -> image
./devbuild.sh Image modules
dtc -I dts -O dtb -o r50.dtb r50.dts
EXTRA_MODS="led-class-flash leds-qcom-flash v4l2-flash-led-class videobuf2-common videobuf2-v4l2 \
  videobuf2-memops videobuf2-dma-contig videobuf2-dma-sg v4l2-mem2mem v4l2-cci venus-core venus-dec \
  venus-enc qcom-camss i2c-qcom-cci camcc-sm8250 s5k4h7 hi1339 gc08a3 qcom_pm8150b_charger zram" \
  ./pack.sh r50 r50.dtb cmdline.txt
```

For systems on the card (Fedora from
[tb371fc-index/rootfs](https://github.com/cyjin-yl/tb371fc-index/tree/main/rootfs)) pack every module
instead: `ALL_MODULES=1 ./pack.sh r51 r50.dtb cmdline.txt`. The root gets its modules only from this
ramdisk, read-only, in a tmpfs sized to fit (1264 modules, 66 MB unpacked, image 36.5 MB).

r51 is r50 plus `CONFIG_FW_LOADER_COMPRESS`, `_XZ` and `_ZSTD`, because Fedora ships `linux-firmware`
compressed. On 2026-12-18 the r50 build first stopped on `.cmd` files truncated by a host crash
(`unterminated call to function 'wildcard'`). Every build output written in the minute before the
crash was moved aside, and make rebuilt them.

Flash only `recovery_a`, following the procedure in `docs/research/peripherals-bringup-20261217.md`:

1. Check PARTNAME and size.
2. Back up the current `recovery_a`.
3. `dd` the image.
4. Read it back and compare the sha256.
5. Enter the image with Android's `rb-recovery` helper.

## The DT edits, step by step

| Step | Change |
|---|---|
| kb1 → r40 | Touch `panel = <&panel>` (the panel-follower link that lets the pen and touch survive a blank), four TFA98xx speaker amps enabled with corrected Primary/Secondary prefixes, the primary TDM (MI2S0, GPIO138–141) pinctrl, and the mic-diagnostic compatible dropped |
| r40 → r42 | The PM8150L flash LED node: led-0/led-1 with torch and flash current limits |
| r42 → r47 | Camera: CAMSS, the CCI buses, S5K4H7 rear, HI-1339 front, GC08A3, regulators and GPIOs (`scripts/research/r47/dtb_media.py`) |
| r47 → r49 | Rear `rotation` 180 → 90 (the module is mounted for portrait), HI-1339 `link-frequencies` 624 MHz, camcc enabled |
| r49 → r50 | PM8150B charger enabled, with the `usbin-plugin`/`usbin-src-change` interrupts (`scripts/research/r50/dtb_charger.py`) |

The phandles in the diffs (`<0xf7>` and so on) are the board DTB's own. When porting onto a source-built DT, change them to labels.

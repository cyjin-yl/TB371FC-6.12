# TB371FC peripherals on Linux 6.12: what works, why, and how to reproduce it

2026-12-17 UTC. Kernel `6.12.114-tb371fc-icc1` (the signed mic-capture build),
Debian 13 + GNOME 48 root on the SD card, booted from `recovery_a`.

This is the tutorial for everything brought up on the tablet that day:
how each blob or value is **extracted** from the stock system, and how
each fix is made **persistent** in the Linux root. The files themselves
are in [`rootfs/peripherals-overlay/`](../../rootfs/peripherals-overlay)
(same paths as on the tablet).

Nothing in this repository contains firmware, the amplifier container,
the Bluetooth address, Wi-Fi credentials or the device serial. Those
stay on the device.

## Status

| Peripheral | State | How it was checked |
| --- | --- | --- |
| Pen (active stylus) | works | user confirmed drawing; `tb371fc_pen_version` reads 1 at boot |
| Volume keys | work | user confirmed |
| Keyboard cover (keys + touchpad) | works | user confirmed; `i2c_hid_of 13-0060` probes, three input devices |
| Super / Esc on the cover | work | user confirmed after the hwdb remap |
| Bluetooth | works | controller powered with the factory address; user connected a device |
| Microphone | works | 20 dB more ADC gain gives 10x RMS; GNOME shows the source |
| Speakers (4 x TFA9894) | work | the tablet's own microphone records the 1 kHz test tone from each of the four slots; user heard it |
| Power key = screen off | **open** | blocked on the DPU CRTC-disable abort |
| 30/60/144 Hz | **open** | switching away from 120 Hz corrupts the picture and loses touch (user report) |

## 1. Pen

**Cause.** The NT36523 touch controller needs a pen-enable command whose
protocol differs by pen generation. The driver patch
`0033-input-nt36523-tb371fc-pen-protocol.patch` only sends it when the
module parameter `tb371fc_pen_version` says which one (-1 passive only,
0 old, 1 new). This tablet's pen is generation 1.

**Persistence.** Put the parameter on the kernel command line of the boot
image:

```
nt36523_ts.tb371fc_pen_version=1
```

modprobe applies `module.param=` from `/proc/cmdline`, so the driver
loaded by the initramfs already has it. Observed after boot: the
parameter reads 1 with no service involved.

`tb-pen-generation.service` is a fallback for images whose command line
lacks the parameter. Its first version failed on one boot: after its
`rmmod`, udev re-loaded the module with the default before the `insmod`
ran ("File exists"), and the pen stayed off for that boot. The script now
retries until the parameter reads 1.

**To do in source.** Make generation 1 the board default so neither the
command line nor the service is needed.

## 2. Keyboard cover

**Cause.** The cover is an I2C-HID device (`17ef:6175`, bus SE13
`a94000.i2c`, address 0x60, IRQ GPIO110, reset GPIO114, wake GPIO108). It
never answered because its bus had no pull-up supply: SDA/SCL (GPIO36/37)
read low. Stock Android keeps three PM8150A rails on at all times; Linux
turned them off as unused.

**How it was found.** In Android (root):
`cat /sys/kernel/debug/regulator/regulator_summary` and compare with the
Linux boot. `pm8150a_l1` (1.8 V), `pm8150a_l8` (1.8 V) and `pm8150a_l10`
(3.312 V) are enabled there with no Linux consumer.

**Fix.** In the board DT, on `vreg_l1c_1p8`, `vreg_l8c_1p8` and
`vreg_l10c_3p0`:

```dts
regulator-always-on;
regulator-boot-on;
```

and `regulator-min-microvolt = <3312000>` on `vreg_l10c_3p0`. After that
the HID descriptor is read (`status=0`) and GPIO36/37 idle high.

Which of the three rails feeds the pull-ups is **not** narrowed down yet;
all three are kept on, as stock does.

**Warning.** Do not try to fix pin configuration by writing TLMM
registers through `/dev/mem`. That hung the whole tablet (both remote
shells and the serial console) and needed a forced reboot. Use device
tree pinctrl.

### Super and Esc

The two keys send HID consumer usages, not keyboard usages:
`0xc0390` and `0xc0224`. `62-tb371fc-keyboard-cover.hwdb` maps them:

```
evdev:input:b0018v17EFp6175*
 KEYBOARD_KEY_c0390=leftmeta
 KEYBOARD_KEY_c0224=esc
```

Apply with `systemd-hwdb update && udevadm trigger`. libinput reads a
device's key set once, when the device appears, so on a running system
also re-bind the device (or reboot):

```sh
echo 13-0060 > /sys/bus/i2c/drivers/i2c_hid_of/unbind
echo 13-0060 > /sys/bus/i2c/drivers/i2c_hid_of/bind
```

To find the usage of any other key: `evtest` on the "Consumer Control"
node and read the `MSC_SCAN` value.

## 3. Bluetooth

The QCA6390 controller comes up with a default address and stays
unpowered until it has a public one.

**Extract (Android).** Read the factory address from the stock system
(it is shown in the device status information) and save it to a
root-only file on the device. Do not copy it anywhere else.

**Persist (Linux).** `/etc/tb371fc-bt-address` (mode 600) holds the
address. `tb-bt-address.service` runs `tb-bt-address`, which sets it with
`btmgmt public-addr` and powers the controller.

`btmgmt` hangs without a terminal, so a plain service call never returns;
the script runs it under `script -qec`.

The controller firmware files `htbtfw20.tlv` and `htnv20.bin` come from
the stock system and were already installed in the Linux root before this
day (see `direct-abl-handoff-20261217.md`).

Device names that look garbled in the scan list are devices advertising
no name or a non-text name; it is not an encoding fault.

## 4. Audio

### 4.1 ADSP firmware (extract)

In Linux, mount the stock `modem_a` partition read-only and copy the ADSP
image:

```sh
mount -o ro /dev/disk/by-partlabel/modem_a /mnt/modem
mkdir -p /lib/firmware/qcom/sm8250/lenovo/tb371fc
cp /mnt/modem/image/adsp.b* /mnt/modem/image/adsp.mdt /lib/firmware/qcom/sm8250/lenovo/tb371fc/
cp /lib/firmware/qcom/sm8250/lenovo/tb371fc/adsp.mdt /lib/firmware/qcom/sm8250/lenovo/tb371fc/adsp.mbn
umount /mnt/modem
```

The DT asks for `qcom/sm8250/lenovo/tb371fc/adsp.mbn`; the split
`.mdt` + `.bNN` set works under that name.

### 4.2 Amplifier container (extract)

In Android (root): `/vendor/firmware/tfa98xx_QS.cnt` and
`tfa98xx_YC.cnt`. Copy them to the SD card directory that Linux sees,
then in Linux:

```sh
install -m 644 tfa98xx_QS.cnt tfa98xx_YC.cnt /lib/firmware/
ln -sf tfa98xx_QS.cnt /lib/firmware/tfa98xx.cnt
```

The driver loads `tfa98xx.cnt` (module parameter `fw_name`). QS is used
because the earlier stock analysis
([round 7](2026-12-08/README-round7-stock-dt-driver-analysis.md)) recorded
that selection. The speaker-ID GPIO was not read again on this day, so the
QS choice rests on that earlier record.

### 4.3 Modules (persist)

`/lib/modules/<release>` on this image is a read-only tmpfs that the
initramfs fills on every boot, and the kernel enforces module signatures.
The audio modules of the **same build** are therefore kept under
`/usr/local/lib/tb371fc-audio-modules/kernel/...` and installed at each
boot by `tb-audio-modules.service`:

1. remount the tmpfs read-write, copy the modules, `depmod`, remount
   read-only;
2. `modprobe qcom_q6v5_pas`, wait for the remoteproc to run and for APR
   devices to appear;
3. load the Q6 services, LPASS pinctrl and macros;
4. load `snd_soc_tfa98xx` if `/lib/firmware/tfa98xx.cnt` exists;
5. load SoundWire, WCD938x and the machine driver, in that order.

The order matters. Loading the same modules by hand in a running system
gave `soundwire 3230000: link failed to connect`, a WCD938x init timeout
and card registration -110; unbinding and re-binding the SoundWire
controller then failed with an IRQ type mismatch. A clean boot with the
ordered service registers the card at about 40 s.

Modules: `qcom_q6v5_pas`, `soundwire-qcom`, `snd-soc-lpass-rx-macro`,
`-tx-macro`, `-va-macro`, `snd-soc-wcd938x`, `snd-soc-wcd938x-sdw`,
`snd-soc-sm8250`, `snd-soc-tfa98xx`.

### 4.4 Device tree for the speakers

`scripts/research/r39/dtb_enable_speakers.py` applies the change to the
decompiled DTB of the mic-capture image:

- root compatible without the `-mic-diagnostic` tag, so the machine
  driver uses its normal back-end ops;
- `i2c15` on, the unfitted redriver node at 0x1c off;
- four `nxp,tfa9894` nodes on (0x34 pri_l, 0x37 pri_r, 0x36 sec_l,
  0x35 sec_r);
- Primary TDM pins TLMM 138-141;
- q6afe `PRIMARY_TDM_RX_0` with sync mode 1, sync source 1, inverted
  sync, data delay 1;
- card `TB371FC` with `MultiMedia1` -> "Speaker Playback" next to the
  existing capture pair.

The 4 x 32-bit slot format and 6.144 MHz bit clock come from
`0031-asoc-qcom-sm8250-primary-tdm-rx.patch`, already in the kernel.

Rebuild the image with the new DTB (kernel and ramdisk unchanged) and
write it to `recovery_a` only: back up the partition first, read back and
compare the SHA-256 afterwards.

Observed on the first boot: four times `TFA9894 detected`, container
loaded, card registered. `aplay` of a 4-channel S16 48 kHz file to
`hw:0,0` after

```sh
amixer -c 0 cset name='PRIMARY_TDM_RX_0 Audio Mixer MultiMedia1' 1
```

plays. Each of the four slots alone is picked up by the internal
microphone (1 kHz component 105-331 against 0 in silence).

Which slot is which physical speaker has not been mapped by listening.

### 4.5 Microphone route

```sh
c="amixer -q -c 0 cset"
$c name='TX DEC0 MUX' SWR_MIC
$c name='TX SMIC MUX0' ADC0
$c name='TX_AIF1_CAP Mixer DEC0' 1
$c name='MultiMedia2 Mixer TX_CODEC_DMA_TX_3' 1
$c name='TX0 MODE' ADC_HIFI
$c name='ADC1_MIXER Switch' 1
$c name='ADC1 Switch' 1
$c name='ADC1 Volume' 12
```

The SoundWire "SWR read enable valid mismatch" message still appears once
at the first capture start. With the three rails of section 2 always on
it no longer stops the stream.

With the untagged card the capture back end is 2-channel; the microphone
is on channel 0 and channel 1 is silent.

### 4.6 PipeWire / GNOME (persist)

- UCM: `/usr/share/alsa/ucm2/Lenovo/tb371fc/` plus a link
  `conf.d/sm8250/TB371FC.conf -> ../../Lenovo/tb371fc/tb371fc.conf`.
  Needs the `alsa-ucm-conf` package. Devices "Speaker" (`hw:N,0`,
  4 channels) and "Mic" (`hw:N,2`).
- `/etc/wireplumber/wireplumber.conf.d/51-tb371fc-audio.conf` forces
  S16LE. PipeWire otherwise opens S24_LE; the Q6 back ends run 16-bit and
  the result is loud noise on capture (RMS about 10000 instead of 40).
- `/etc/pipewire/{client,pipewire-pulse}.conf.d/50-tb371fc-speakers.conf`
  copies stereo to both speaker pairs (`upmix-method = simple`). The
  default method leaves the second pair silent for mono content.

**Two traps.**

1. Files written by a root shell with umask 077 are unreadable for the
   desktop user. PipeWire then reports "UCM not available" and offers
   only "off" and "pro-audio". `chmod -R a+rX` the UCM, PipeWire and
   WirePlumber directories.
2. `spa-acp-tool -c 0 -vvvv list` (with WirePlumber stopped) shows why a
   card gets no profile.

### 4.7 Test tools

`tb-tone OUT.wav DBFS SECONDS CH_MASK [NCH]` writes a 1 kHz tone on the
chosen channels; `tb-level FILE.wav` prints RMS and the 1 kHz component
per half second. Together with a simultaneous `arecord` they check the
speakers without anyone listening. Start at -40 dBFS.

## 5. Remote control and sudo

The relay service for user `tablet` had `NoNewPrivileges=yes`, which
blocks sudo. It is now `no`; `sudo -n` works from the relay.

## 6. Display notes

- GNOME stores the chosen mode in `~/.config/monitors.xml`. After a
  switch to 144 Hz the file kept `<rate>144.000</rate>`; it was moved
  away so the next login returns to 120 Hz.
- 30/60/144 Hz are to be **fixed**, not removed, and are meant to become
  part of the kernel's power policy (refresh rate following load and
  power state). That work, and the CRTC-disable abort behind the power
  key and suspend problems, needs the integrated source build.

## Images of the day

| Image | SHA-256 | Change against the previous one |
| --- | --- | --- |
| `mic-capture-q6asm.img` | `715d2731…f2199e8` | starting point |
| `tb371fc-kb1.img` | `73695eb95852540f6cea0854179164051da511ff7d90d98b5665709b1305b38a` | DTB: three rails always on |
| `tb371fc-spk1.img` | `7a625c6aabc211297674be6a869380188687980dba7b4ef712c27f2a9ad221c6` | DTB: speakers; command line: pen generation |

Kernel and ramdisk are identical in all three. These are DTB and
command-line edits of a signed diagnostic build. The same content still
has to go into the DTS layers and a normal source build.

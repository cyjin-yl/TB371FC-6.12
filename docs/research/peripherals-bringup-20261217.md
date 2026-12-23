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
| Microphone | works, louder | ADC1 20 + TX_DEC0 +12 dB and a mono channel map: about 19 dB more than before (1 kHz component 64 -> 615 at the same tone) |
| Speakers (4 x TFA9894) | work | the tablet's own microphone records the 1 kHz test tone from each of the four slots; user heard it. GNOME's channel test needs `libcanberra-pulse` (section 4.8) |
| Power key = screen off/on | works (remote test) | `tb-powerkey` toggles Mutter `PowerSaveMode`; CRTC off/on no longer aborts on the r40 build |
| Touch after screen off/on | works | touch driver follows the panel and downloads the firmware again (r40) |
| 120 / 144 / 60 / 30 Hz | work, switch without a flash | r45: porch-only switches at one DSI pixel clock, as stock; measured with vblank timing; user confirmed (section 10) |
| Pen at any selected rate | works | r45: the kernel runs the panel at 120 Hz while a pen is near, as stock does, and restores the selected rate (section 10) |
| Flash LED | class devices present | r42 DTB: `white:flash-0/1`; not lit yet |
| Video codec (Venus) | works | r47: H.264 1080p hardware decode 150 frames in 0.49 s, encode 150 frames in 0.69 s (GStreamer `v4l2h264dec` / `v4l2h264enc`); firmware read from the modem partition (section 11) |
| Rear camera (S5K4H7, 8 MP) | streams | r48: raw 3264x2448 and libcamera soft-ISP 1632x1224 at 30.07 fps; colours uncalibrated (section 11) |
| Front camera (HI-1339, 13 MP) | probes only | r48: chip ID 0x1339 read over CCI1; the driver has no mode registers yet (section 11) |
| Cover-close (lid) signal | **open** | stock: BU52053 hall sensor behind the sensor hub; nothing reaches Linux yet (section 8) |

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
 KEYBOARD_KEY_c0398=pageup
 KEYBOARD_KEY_c0399=pagedown
```

Added 2026-12-23, by choice of the owner: two more consumer keys of the cover, `0xc0398` and
`0xc0399`, which had no function in Linux, are Page Up and Page Down.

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

- Microphone level: the UCM "Mic" device sets `ADC1 Volume` 20 (was 12)
  and `TX_DEC0 Volume` 96 (0 dB is 84, one step per dB). Measured with the
  speaker tone at -40 dBFS: 1 kHz component 64 before, 615 after; the noise
  floor rose from about 20 to about 110 RMS (-50 dBFS). The capture back end
  is two channels with the mic on channel 0 only, so WirePlumber marks the
  node `MONO,AUX0`; without it every mono or stereo consumer averages in the
  silent channel and loses 6 dB.

### 4.7 Test tools

`tb-tone OUT.wav DBFS SECONDS CH_MASK [NCH]` writes a 1 kHz tone on the
chosen channels; `tb-level FILE.wav` prints RMS and the 1 kHz component
per half second. Together with a simultaneous `arecord` they check the
speakers without anyone listening. Start at -40 dBFS.

### 4.8 Desktop packages that the hardware needs

| Symptom | Cause | Package |
| --- | --- | --- |
| GNOME Settings > Sound > Test: all four channels silent | only `libcanberra-alsa.so` installed; GNOME passes the PipeWire sink name as the canberra device, which the ALSA backend cannot open | `libcanberra-pulse` |
| Firefox: Bilibili (and other H.264/AAC sites) does not play | Debian's Firefox ESR decodes H.264/AAC/HEVC only through the system FFmpeg | `libavcodec61` (pulled in by `ffmpeg`) |
| GStreamer apps (GNOME Videos, Camera) | same, for GStreamer | `gstreamer1.0-libav`, `gstreamer1.0-plugins-bad` |
| camera and codec tests | — | `v4l-utils`, `libcamera-tools`, `gstreamer1.0-libcamera` |

Check of the speaker fix without listening: GSound with
`canberra.device` set to the sink name and `canberra.force_channel` for
each of the four positions, recorded by the internal mic: four bursts of
about 500 RMS over a 120 RMS floor.

The root image was full (3.3 GB) when these went in. It is a file on the
SD card and grows online: `truncate -s 10G root.img`, `LOOP_SET_CAPACITY`
(ioctl 0x4C07) on `/dev/loop0`, then `resize2fs /dev/loop0` while mounted.

## 5. Remote control and sudo

The relay service for user `tablet` had `NoNewPrivileges=yes`, which
blocks sudo. It is now `no`; `sudo -n` works from the relay.

## 6. Display: refresh rates and screen off (r40)

### Stock timings (extract)

Stock runs one timing with a constant DSI link clock (1.13 Gbps, DSC
8 bpp) and changes only porches. Mode list read on stock Android with
`DRM_IOCTL_MODE_GETCONNECTOR` (a small Python script under Termux with
root; the stock kernel has no debugfs):

| Hz | h: display / sync start / sync end / total | v: display / sync start / sync end / total |
| --- | --- | --- |
| 120 | 2944 / 3346 / 3370 / 3490 | 1840 / 1866 / 1868 / 2050 |
| 144 | 2944 / 3090 / 3114 / 3234 | 1840 / 1866 / 1868 / 2050 |
| 60 | 2944 / 3346 / 3370 / 3490 | 1840 / 3916 / 3918 / 4100 |
| 30 | 2944 / 3346 / 3370 / 3490 | 1840 / 8016 / 8018 / 8200 |

The stock panel node also sends, per rate, `FF=10, FB=01, B3=0x00`
(144 Hz) or `B3=0x40` (all others). That tells the panel IC, and the
in-cell touch and pen behind it, the frame rate.

The earlier 144 Hz mode kept the 120 Hz porches and raised the clock.
That is why the picture broke and touch stopped. Patch
`0035-drm-panel-nt36523-tb371fc-stock-refresh-timings.patch` uses the
table above and makes `prepare` read the mode from the CRTC state, so
the right `B3` is sent.

Observed on r40: `mode: 144 954676 2944 3090 3114 3234 1840 1866 1868
2050`; the user reports normal touch at 144 Hz. 60 and 30 Hz have not
been tried yet. They are kept as low-power modes; the refresh rate is
meant to follow load and power state.

GNOME stores the chosen mode in `~/.config/monitors.xml`; a saved 144 Hz
entry is applied at the next login.

### Touch firmware is lost with every panel reset

The touch firmware runs from the panel IC's RAM. Screen off/on and every
mode switch reset the panel, after which touch and pen are dead until
the firmware is downloaded again. Patch
`0036-input-nt36523-panel-follower-firmware-reload.patch` registers the
touch driver as a DRM panel follower. It needs a `panel = <&panel>`
phandle on the touch node (r40 adds it by DTB edit).

Trap: `panel_unpreparing` runs after the panel's display-off and
sleep-in. The controller no longer answers, so the pen-disable and sleep
commands fail with -110 there. The patch skips them on that path.

The first stopgap was a service that watched the kernel log and
reloaded the module after each panel prepare. It is superseded and must
be disabled on images that carry patch 0036.

### Power key

GNOME's own power-key action stays `nothing`. `tb-powerkey` (user
service, in the overlay) toggles Mutter's `PowerSaveMode` between 0 and
3 on a short press. Remote test on r40: off then on, no abort, touch
firmware downloaded again. Real suspend is still open.

## 7. Pen and refresh rate

### What stock does (observed on stock Android, 144 Hz selected)

Kernel log and SurfaceFlinger sampled together while the pen was used:

```
278.400  ctn730: check_pen_lost: pen_lost :open pen mode
278.424  [NVT-ts] nvt_support_pen_set: send Cmd 0x7B 0x01 0x01 success
279.620  [NVT-ts] nvt_check_stylus_state: Detect stylus mode
279.643  [drm:dsi_panel_match_fps_pen_setting] refresh_rate[120]
281.974  [NVT-ts] Leave PEN mode
284.420  [NVT-ts] Enter PEN mode        (and so on)
```

SurfaceFlinger `activeMode` went from 144.00 Hz to 120.00 Hz at the same
moment. So stock also does **not** use the pen at 144 Hz: about 20 ms
after the controller reports a pen it drops the panel to 120 Hz, and
only then does the controller enter pen mode. The switch is invisible
because all four stock modes are in one mode group (seamless switching,
no panel reset). The public Lenovo source pin has no
`dsi_panel_match_fps_pen_setting`; the shipping kernel is newer.

The `ctn730` line is the pen-charging/NFC chip: when the pen leaves the
charger the stock driver sends the pen-enable command `7B 01 01`.

### What Linux does now

- On r40/r41 the controller behaves the same: at 144 Hz it sends "detected
  pen" (page 5, state 1) repeatedly and never enters pen mode. After a
  switch to 120 Hz the pen works, including after screen off/on.
- After "detected" the controller sends no "left" if it never entered pen
  mode, so the state alone cannot end the override.
- Patch `0037-input-nt36523-expose-pen-control-state.patch` exposes the
  state as `/sys/bus/spi/devices/spi14.0/pen_mode` (`left`, `detected`,
  `entered`; pollable with `POLLPRI`).
- `tb-refresh` (user service, overlay) drops a 144 Hz output to 120 Hz as a
  temporary Mutter configuration when the pen is near, and restores the
  user's rate 20 s after the last pen input event. `monitors.xml` is not
  touched.

### Superseded

`tb-refresh` switched rates as a temporary Mutter configuration. User
verdict: the screen flashed, it did not notice a rate chosen in Settings
while the pen was near, and such state belongs in the kernel. It was
disabled on the tablet and is not part of the overlay. Section 10 is the
replacement: seamless switching and the pen rule inside the kernel.

## 8. Cover-close signal

Stock Android: the cover is sensed by the ROHM BU52053NVX hall sensor
behind the ADSP sensor hub (`dumpsys sensorservice`, type
`qti.sensor.hall_effect`). Observed while the user closed and opened the
cover: value 0 when closed, 1 when open.

On Linux nothing reaches the application processor:

- TLMM 158 (stock DT `isentek,OCH8801` hall IRQ, unbound in stock) and
  TLMM 175: no change.
- PM8150 GPIO4 toggles on its own; it is floating, not a lid signal.
- The cover's HID (`/dev/hidraw0` on r41) and its three input devices
  sent nothing.

Next: the sensor hub path (SSC on the ADSP, QMI sensor protocol) to read
the hall sensor and report `SW_LID`.

## 9. Building the kernel from source (reproduce)

DTB edits of a signed diagnostic image were enough up to spk1. From r40
the kernel is built from source on the workstation:

1. `scripts/research/r40/devbuild.sh [targets]` builds in the pinned
   container (gcc 14.2, binutils 2.44) with the shared ccache. A full
   build takes about 4 minutes, an incremental `modules` about 1.
   Build `modules`, not a single `.ko` target: a single target fails in
   modpost.
2. The tree is the CI-prepared 6.12.114 tree plus patches 0035 to 0038.
   `LOCALVERSION=` on the make line keeps the release
   `6.12.114-tb371fc-icc1` even though the tree is a git checkout.
3. `scripts/research/r40/pack-image.sh NAME DTB CMDLINE` installs the
   modules, replaces every module in the ramdisk with the one from this
   build, adds the nine audio modules, and packs the boot image. The
   kernel enforces module signatures, so modules from another build are
   rejected. The signing key stays on the build host.
4. Hot-swapping one module for a test: strip debug info, sign it with
   `scripts/sign-file` and the same key, copy it over, `rmmod`/`insmod`.

## 10. Seamless refresh and the pen rule in the kernel (r43–r45)

### How stock switches without a flash

Read on stock Android (`/proc/device-tree`, panel node
`qcom,mdss_dsi_panel_spinel_tianma_nt36532_dsc_3k_video`): there is a
single `timing@0` (per link 1472x1840, HFP 201, HPW 12, HBP 60, VFP 26,
VPW 2, VBP 182, 120 Hz, `qcom,mdss-dsi-panel-clockrate` 1.13 Gbps), plus
`qcom,dsi-supported-dfps-list` 120/144/60/30 and
`qcom,mdss-dsi-pan-fps-update = "dfps_immediate_porch_mode_vfp"`.

With DSC 8 bpp a DSI link carries `DIV_ROUND_UP(1472 * 8, 24) = 491`
pixels of active line, so the 120 Hz line is 491+201+12+60 = 764 DSI
pixels. Shortening HFP to 73 gives 636; 764/636 = 1.20 = 144/120. So stock
never changes the clock:

- 144 Hz: shorter horizontal front porch (201 -> 73 per link).
- 60 / 30 Hz: longer vertical front porch (vtotal 4100 / 8200).
- Active area, sync widths and back porches never change, so only the
  line and frame totals move, at a frame boundary.

That matches the stock mode list in section 6.

### What did not work, and why

- r43: all four modes on the 144 Hz line timing, only VFP differing. The
  switches were seamless, but the in-cell touch controller follows the
  line timing: running 120 Hz on the 144 Hz line while telling it "120"
  (`B3=0x40`) makes its firmware reset over and over (`Recover for fw
  reset, FD`, about every 0.35 s). The reload storm also disturbs the
  display IC it shares, and the screen went garbled. The `B3` byte is the
  stock `qcom,mdss-dsi-dispparam-pen-<rate>hz-command`, the pen scan rate.
- r43, first boot: the panel init timed out (`wait for video done timed
  out`, -110). The bootloader's splash timing engine was still running
  with the stock 120 Hz timing, which no longer matched the DSI timing.
  r44 stops leftover interface timing engines when the DPU starts.
- r44: the touch driver retried its fault recovery forever. Each retry
  downloads 240 KiB of firmware into the shared IC.

### What r45 does (patch 0038)

- Panel modes are the stock porches. The mode clocks are chosen so that
  `dsi_adjust_pclk_for_compression()` gives the same DSI pixel clock for
  all four (375888 kHz). 144 Hz comes out as 144.15 Hz, as on stock.
- DPU `atomic_check` keeps a porch-only change (same active area, sync
  widths, back porches and DSI pixel clock within 0.1%) out of the
  modeset path. In `atomic_flush` the interface timing generator is
  rewritten (enable bit untouched) together with the prefetch, and the
  INTF flush bit latches it at the next vsync.
- DSI: only `DSI_TOTAL` changes, through the timing double buffer
  (`TIMING_DB_MODE`/`TIMING_FLUSH`, stock offsets 0x1e8/0x1e4, 0x1e4/0x1e0
  with the upstream 6G register shift). The panel gets the stock `B3` byte
  via a new `drm_panel_set_refresh()`.
- Pen rule: the touch driver, a panel follower, calls
  `drm_panel_lock_refresh(panel, 120)` when the controller reports a pen
  (states 1 or 2) and releases it when the pen leaves or the panel powers
  down. The DPU picks the panel's own 120 Hz mode from
  `drm_panel.refresh_modes` and applies it with an empty atomic commit.
  The user's mode is unchanged; a rate chosen in Settings while the pen is
  near is applied as soon as the pen leaves.
- Touch fault recovery stops after 5 attempts within 10 s and re-arms at
  the next panel prepare.

Observed on r45 (user at 144 Hz, pen brought near several times):

```
19:44:22 pen=left     144.13 Hz
19:46:08 pen=detected 119.98 Hz
19:46:10 pen=entered  119.98 Hz
19:46:20 pen=left     144.12 Hz
```

Mode switches 144/60/30/120 from GNOME measured 144.07 / 59.97 / 29.99 /
119.97 Hz with nothing in the kernel log (no modeset, no touch firmware
reload). The user confirmed that everything works.

Rates are measured with `DRM_IOCTL_WAIT_VBLANK` over 60 frames.

Still open: lowering the rate when idle, for power. It can use the same
lock mechanism with a lower rate.

## 11. Video codec and cameras (r47, r48)

### Facts from stock (observed on Android)

- Venus firmware: `/vendor/firmware_mnt/image/venus.mdt` and `venus.b00`
  to `b10`, `b19`, on the `modem_a` partition (vfat). Stock reserved
  memory `pil_video_region@86e00000` matches mainline `video_mem`.
- Fitted sensors (`persist.vendor.camera.main` / `.front`): rear
  `ofilm_s5k4h7_rear_i`, front `txd_hi1339_front_i`. The GC08A3 rear
  second source is not fitted on this unit.
- Rear: CCI0 bus 0, address 0x10, CSIPHY0, MCLK0 (camcc 73) 24 MHz on
  GPIO 94, reset GPIO 93, rails 1.8 V (L5C), 2.8 V (L13A), 1.2 V (L3C);
  `sensor-position-roll` 90, `yaw` 180 (= rear facing).
- Front: CCI1 bus 0, address 0x20, CSIPHY1, MCLK1 (camcc 75) on GPIO 95,
  reset GPIO 92, rails 1.8 V (L5C), 2.8 V (L4C), 1.1 V (L2C); roll 270.

### Device tree (`scripts/research/r47/dtb_media.py`)

Applied to the decompiled r42 DTS: Venus `okay` with
`firmware-name = "qcom/sm8250/lenovo/tb371fc/venus.mdt"`; camcc, both
CCIs and camss `okay`; the two sensor nodes with endpoints to camss ports
0 and 1; the five camera rails pinned to the stock voltages (the mainline
board defaults would have given 3.0 V analog and 0.8 V digital); two
`cam_mclk` pin states. r47 left camcc disabled: camss then waits for its
power domains (-517) until the deferred-probe timeout (-110).

`rotation` must follow the stock *roll* (90 rear, 270 front). With 180,
libcamera compensates with H+V flip, the sensor's Bayer order changes
from GRBG to GBRG and stream start fails with EPIPE (libcamera 0.4 simple
pipeline). `cam --orientation=rot180` showed the same and streamed.

### Firmware stays on the device

`tb-venus.service` mounts `modem_a` read-only at `/run/tb-modem` and then
loads `venus-core`, `venus-dec`, `venus-enc` (the driver loads its
firmware at probe, so it must not autoload first:
`/etc/modprobe.d/tb371fc-venus.conf`). The firmware path is a set of
symlinks `/usr/lib/firmware/qcom/sm8250/lenovo/tb371fc/venus.*` into that
mount. Nothing is copied off the partition.

### Modules (ramdisk)

`EXTRA_MODS` for `pack-image.sh`: `videobuf2-common videobuf2-v4l2
videobuf2-memops videobuf2-dma-contig videobuf2-dma-sg v4l2-mem2mem
v4l2-cci venus-core venus-dec venus-enc qcom-camss i2c-qcom-cci
camcc-sm8250 s5k4h7 hi1339 gc08a3` (plus the flash LED set).

### Checks

```sh
# codec
gst-launch-1.0 filesrc location=x.mp4 ! qtdemux ! h264parse ! v4l2h264dec ! fakesink sync=false
gst-launch-1.0 videotestsrc num-buffers=150 ! video/x-raw,width=1920,height=1080,format=NV12 ! v4l2h264enc ! h264parse ! mp4mux ! filesink location=hw.mp4
# rear camera, raw
media-ctl -l '"msm_csiphy0":1->"msm_csid0":0[1],"msm_csid0":1->"msm_vfe0_rdi0":0[1]'
media-ctl -V '"msm_csiphy0":0[fmt:SGRBG10_1X10/3264x2448],"msm_csid0":0[fmt:SGRBG10_1X10/3264x2448],"msm_vfe0_rdi0":0[fmt:SGRBG10_1X10/3264x2448]'
v4l2-ctl -d /dev/video0 --set-fmt-video=width=3264,height=2448,pixelformat=pgAA --stream-mmap --stream-count=5 --stream-to=raw.bin
# rear camera through libcamera (needs libcamera-ipa and the dma-heap udev rule)
cam -c1 -C30 -s role=viewfinder,width=1632,height=1224
```

ffmpeg's `h264_v4l2m2m` encoder segfaulted on the first frame; GStreamer
works. Firefox ESR decodes in software through `libavcodec61`.

### Front camera HI-1339 (r49)

Patch `0039-media-i2c-hi1339-tb371fc-streaming-driver.patch` (on top of the
round13 skeleton `mainline-port/drivers/media/i2c/hi1339.c`) carries the two
4-lane modes (4208x3120 and 4208x2368, RAW10, 30 fps, link 624 MHz) in
`hi1339_regs.h`. The sensor also needs a 1984-write init sequence. Most of
that sequence is code for the sensor's own MCU (0x2000–0x2dxx), so it is a
firmware blob: the driver loads it with
`request_firmware("hi1339/tb371fc-init.bin")` and the repo does not carry it.

Extract it on your own tablet:

```sh
# Android (root): copy the vendor module description
cp /vendor/lib64/camera/com.qti.sensormodule.AX6637_txd_hi1339_front.bin /sdcard/
# any machine with Python 3
python3 tools/tb371fc-camx-regs.py com.qti.sensormodule.AX6637_txd_hi1339_front.bin --init-bin tb371fc-init.bin
# expect: 1984 entries, 7936 bytes
# Linux on the tablet
sudo install -D -m 644 tb371fc-init.bin /lib/firmware/hi1339/tb371fc-init.bin
```

The same tool prints every register block in a CamX `sensormodule` .bin;
its output matched the mainline S5K4H7 tables exactly.

Observed on r49 (2026-12-17):

- Both cameras are listed by `cam -l` and stream at 30 fps; the rear one no
  longer needs `--orientation` now that its rotation is 90.
- Front frames through the libcamera soft ISP are almost all white (mean
  255/252/255). Raw RAW10 samples sit at mean 670 and 875 for the two
  column phases with many pixels at 1023, so the sensor delivers data but
  is overexposed or the pattern is wrong. The sensor reports pixel rate
  499.2 MHz and HBLANK 784. Next: set exposure low by hand on
  `/dev/v4l-subdev25` and capture raw from `/dev/video3`
  (`msm_vfe1_video0`, links csiphy1 → csid1 → vfe1_rdi0) to see whether
  the level follows; then confirm the Bayer order (driver says SGRBG10).

### 4K playback and Firefox (2026-12-17 evening)

Observed while the owner played 4K at 2x:

- Firefox decoded in software: its RDD process used ~93% of a core. The
  Firefox build has V4L2-M2M decode (`h264_v4l2m2m`, `hevc_v4l2m2m`,
  `vp9_v4l2m2m`), and `/usr/lib/firefox-esr/v4l2test -d /dev/video15`
  reports `V4L2_SUPPORTED TRUE` (output H264 VP80 VP90 HEVC MPG2, capture
  NV12). It stays off unless forced, so the overlay now ships
  `usr/lib/firefox-esr/browser/defaults/preferences/tb371fc-media.js`
  (force hardware decode, allow HEVC, disable AV1 because Venus has no AV1).
  Confirmation inside the owner's Firefox is still pending: after a
  restart, a Firefox process should hold `/dev/video15` open.
- Venus sat at its lowest clock (`video_cc_mvs0_clk` 240 MHz, source
  720 MHz) during 4K decode. GStreamer decoded the 4K30 test clip at about
  45 fps, enough for 1x but not 2x. Cause: the decoder sizes clocks for
  `inst->fps`, which is 30 unless the player calls S_PARM. Also,
  `load_scale_v4()` returns early at stream start, before any payload is
  cached. Patch 0040 measures the bitstream queue rate and rescales; the
  driver's own formula (200 cycles per macroblock) gives 204 MHz for 4K30
  and 408 MHz for 4K60, so 2x uses the 444 MHz step. Built; not yet
  measured on the tablet.
- Many tabs: the kernel has no zram, no zswap and no PSI, and there is no
  swap, so memory exhaustion freezes the desktop instead of compressing.
  r50 adds `CONFIG_ZRAM=m` and `CONFIG_ZSMALLOC=m` (zstd and lz4
  backends). The overlay's `tb-zram.service` gives a zram swap of half of RAM
  at priority 100, with `vm.swappiness=150` and `vm.page-cluster=0`, and
  `tmp.mount.d` caps the tmpfs `/tmp` at 25% of RAM. The 2026-12-17
  freeze proves the need: about 3.7 GB of raw camera frames in `/tmp`
  livelocked userspace (USB still enumerated, but the relay and the serial
  getty went silent) until a forced reboot. r50 also turns on
  `CONFIG_PSI` (pressure stall info, which systemd-oomd and GNOME's
  low-memory monitor read). It changes `task_struct`, so the incremental
  build recompiles nearly all of the roughly 9,600 objects.
  WebRender itself runs on the GPU (`libgallium` is mapped); its threads
  used about 70% of a core at 2944x1840 during video.

Charging state (owner report 2026-12-17: GNOME shows "charging" on and
off and notices the charger late, while the level rises):

- Nothing on r49 reports the charger: the PM8150B driver (0030) is
  blacklisted and its DT node disabled, so GNOME sees only the MM8013
  battery. mm8013 takes STATUS from the gauge DSG flag, which follows the
  momentary current; with the screen and CPU load near the charge current
  it flips. That matches the report; it was not measured (the tablet was
  offline).
- Patch 0041 makes the battery report the charger's own state
  (CHGR_STATUS_1: fast/taper/full/inhibit) while the charger is online,
  and DISCHARGING while it is not. The charger gets the USBIN
  `usbin-plugin` and `usbin-src-change` interrupts from the stock DT, so
  plug and unplug show within about half a second.
- r50 DTB: `scripts/research/r50/dtb_charger.py` enables `charger@1000`
  with those interrupts. The overlay still blacklists the module
  (`tb371fc-charger-manual.conf`); load it by hand for the first attended
  run, then drop the blacklist. The driver only lowers FCC/FV to the
  battery node (2 A, 4.4 V) and stops on gauge temperature, BAT_OV or a
  read error.

HI-1339 gain: 0x0212 has no effect. Writing the low byte of 0x0204 (the
mode tables put 0x00c0 there) changes the image, so patch 0039 now drives
0x0204 and exposes the gain as 16 x gain (16..256). The old wrong register
explains the white frames: libcamera's AGC raised gain, saw no change, and
ran exposure and gain to their maximums (3328, 240).

Lesson: a raw 4208x3120 frame is 16.4 MB. Captures of 75–110 frames into
`/tmp` (RAM) exhausted memory and took the tablet's relay offline. Keep
raw captures to a few frames or write them to the SD card.

### Still to do

- HI-1339 exposure and Bayer order (above).
- libcamera tuning file for S5K4H7 (colours).
- Rear focus actuator (GT9772 at 2.8 V on L7C) and the flash LED as torch.

## Images of the day

| Image | SHA-256 | Change against the previous one |
| --- | --- | --- |
| `mic-capture-q6asm.img` | `715d2731…f2199e8` | starting point |
| `tb371fc-kb1.img` | `73695eb95852540f6cea0854179164051da511ff7d90d98b5665709b1305b38a` | DTB: three rails always on |
| `tb371fc-spk1.img` | `7a625c6aabc211297674be6a869380188687980dba7b4ef712c27f2a9ad221c6` | DTB: speakers; command line: pen generation |

| `tb371fc-r40.img` | `6b7f8fd1d56041d7f76371319cef51d685b54a6a067ace31f53b0eb58d3ea499` | source build with patches 0035 and 0036; all modules from that build; DTB: touch `panel` phandle |

| `tb371fc-r41.img` | `72bf93d7d41c625312869fa6aad74befa89d507767b065132de9360e8c90f96f` | corrected patch 0036 in the ramdisk; config: `HIDRAW`, `LEDS_QCOM_FLASH`, `LEDS_CLASS_FLASH`, `V4L2_FLASH_LED_CLASS`, `DMABUF_HEAPS_SYSTEM` |

| `tb371fc-r42.img` | `a627d4d9…` | DTB: flash LED controller `led-controller@d300` enabled, two flash LEDs (300 mA torch, 1 A flash, 1.28 s timeout); `EXTRA_MODS` adds the flash LED modules |

| `tb371fc-r43.img` | `0e837f02…` | first kernel refresh switch (one pclk, 144 timing for all rates) — failed: panel init -110, touch resets |

| `tb371fc-r44.img` | `83e4c832…` | stops the bootloader's display timing engine at KMS init (boot clean); 120 on the 144 line still made the touch firmware reset |

| `tb371fc-r45.img` | `22cfb605…` | stock porches at one DSI pclk (patch 0038): 120/144/60/30 seamless, pen holds 120; bounded touch recovery |

| `tb371fc-r46.img` | `2c51ca9e9f197fb24cfd424668c1059117c43eeb152e8f17bc42a4b4636d3f52` | r45 with the experiment code removed; this is exactly patch 0038 |

| `tb371fc-r47.img` | `1b951b602350cbfe86bd0351bd151f582ae1ef2c1b002b6cb8fa71874c70fe31` | DTB: Venus, CCI, camss, sensors (`dtb_media.py`); media modules in the ramdisk |

| `tb371fc-r48.img` | `03487ba04a7f4facc40a68e08ba96f9dd4521a4d997a269c9d9d46fd3e5fe97d` | DTB: camcc `okay` as well (cameras probe) |

| `tb371fc-r49.img` | `84e69cebd093f5cfe40cf629da9111c9b453f0589c82ca190fc550bfd66fa911` | full HI-1339 driver; DTB: rear rotation 90, front `link-frequencies` 624 MHz |

The r40 ramdisk holds the first version of patch 0036, which still sent
the pen-disable and sleep commands at unpreparing (-110). The patch in
this repository is the corrected one; it was tested as a hot-loaded
module and goes into the next image.

Kernel and ramdisk are identical in the first three. Those are DTB and
command-line edits of a signed diagnostic build. The same content still
has to go into the DTS layers and a normal source build.

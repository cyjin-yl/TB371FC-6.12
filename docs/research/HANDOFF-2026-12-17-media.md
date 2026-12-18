# Handoff — TB371FC media and audio, 2026-12-17 ~21:30 UTC

Branch `claude/loving-albattani-29n7oo`, draft PR #171. The details are in
[peripherals-bringup-20261217.md](peripherals-bringup-20261217.md),
sections 4.6–4.8, 10 and 11.

## Tablet state now

- `recovery_a` holds **r49**
  (`84e69cebd093f5cfe40cf629da9111c9b453f0589c82ca190fc550bfd66fa911`,
  20,291,584 B). The tablet is running Linux from it.
- Backups `recovery_a-pre-r47/r48/r49.img` and the stock `recovery_a.img`
  are in the Android backup folder `/data/local/tmp/tb371fc-bak-20261216/`.
  Restore stock only when the owner asks.
- The root image on the SD card was grown to 10 GB (6.4 GB free).
- `/lib/firmware/hi1339/tb371fc-init.bin` is installed on the tablet
  (sha256 `773c9d88…c53c`, device-local, never commit it).

## Done and verified

| Item | Result |
| --- | --- |
| GNOME speaker test (4 channels) | fixed: `libcanberra-pulse` installed; four bursts measured |
| Microphone gain | ADC1 20, TX_DEC0 96, MONO/AUX0 map: about +20 dB |
| Venus H.264 hardware decode and encode | 1080p, 150 frames: decode 0.49 s, encode 0.69 s (GStreamer `v4l2h264dec/enc`) |
| Rear camera S5K4H7 | libcamera streams at 30 fps; rotation 90 in r49 means no `--orientation` |
| Front camera HI-1339 | probes, streams at 30 fps, but the frames are almost all white (see below) |

## Open, in order

1. **HI-1339 image level.** The raw mean is 670/875 of 1023 with many
   clipped pixels. Set `exposure` low on `/dev/v4l-subdev25`, capture raw on
   `/dev/video3` and check whether the level follows. Then check the Bayer
   order (the driver says SGRBG10) and the pixel rate (the driver now
   reports 499.2 MHz with HBLANK 784).
2. **Firefox and Bilibili.** `libavcodec61` is installed. The owner should
   restart Firefox and confirm playback.
3. S5K4H7 libcamera tuning (colours); GT9772 focus; torch at low current.
4. PR #171 review comments from the owner:
   - 0036: `panel_going_down` is toggled without `ts->lock`.
   - 0037: `pen_mode_show` needs a bounds check on `names[]`.
   - `tb-powerkey`: an empty glob.
   - `dtb_enable_speakers.py`: fragile regex.
   - `tb-audio-modules`/`tb-bt-address`: quoting.

   UniXNU #167 was merged.
5. Move the DTB edits made by `dtb_media.py` into the DTS layers, and
   build normally from source.

## Rules that still hold

- **Flashing:**
  - Write only `recovery_a`, and check PARTNAME and size first.
  - Back up the partition before each write and compare the sha256 on
    read-back.
  - Enter recovery only through the Android `rb-recovery` helper.
- **What stays off the repo:**
  - The PIN, serial, Wi-Fi credentials and Bluetooth address.
  - Camera serials.
  - The amplifier containers, Venus/ADSP firmware, CamX `.bin` files and
    `tb371fc-init.bin`.
- **Tests:**
  - Speaker tests run at −40 dBFS for about 1.5 s.
  - No `/dev/mem` register writes.

## CI note

`round13-driver-closure` fails at its `--verify-git-add-only` step, and
`main` already fails it too: six files modified since the PR #62 anchor.
The workflow only ran because `hi1339.c` is in its path filter. The
skeleton is unchanged (the driver is patch 0039). Explained on PR #171.

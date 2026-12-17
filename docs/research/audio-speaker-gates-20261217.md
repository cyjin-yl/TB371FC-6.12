# TB371FC speaker diagnostics: admission before touching the amplifiers

2026-12-17 UTC · **Source-only. Do not boot this as a playback image.** This
follows #160 and applies to the #161 source receipt after 46/47 (and the
independent pen operation 48). It does not change either signed artifact,
ordinary r38 boot, or the separate ADSP-only DTB.

## Fix and boundaries

1. 0031's fixup **adds** a format bit via `snd_mask_set_format()`; it does
   not force a singleton. A mixed S16/S24/S32 request can therefore leave
   unsupported formats available on the Lenovo link. The diagnostic
   `PRIMARY_TDM_RX_0` now intersects with S16_LE and returns `-EINVAL`
   for an empty intersection. Four channels, 48 kHz, four 32-bit slots,
   0/4/8/12 byte offsets, 6.144 MHz and existing Q6 sync settings stay
   unchanged. No policy or parameter changes on the other DAIs/boards.
2. The audio-only source names a distinct
   `lenovo,tb371fc-audio-diagnostic` root compatible, with original board
   and SoC fallbacks. The DTS explicitly leaves ADSP, SE15, the ASoC
   card and four amplifiers disabled. A second, diagnostic-only guard
   rejects TFA9894 codec admission **before** I²C, GPIO allocation/reset,
   or asynchronous firmware loading. It is deliberately not a run-time
   writable override or permission to power up a speaker. Older diagnostic
   DTBs lack this marker; do not pair them with the new source or assume
   they have this protection.
3. Board default already keeps the amp children disabled; the direct-ABL
   display parent disables SE15 and ADSP. #161's input-safe profile
   additionally disables the card and keeps the signed codec in
   `manual-only/`, outside the module indexes. None of those default
   paths changes here. The additional guard applies only to the tagged
   diagnostic and NX TFA9894 device.

## What the stock evidence supports

[Round 7](2026-12-08/README-round7-stock-dt-driver-analysis.md) records
the stock `tfa98xx_QS.cnt` selection and Primary TDM RX on QUP15/I²C15
(amplifier I²C addresses) and TLMM 138–141 (TDM signal pins). Its container
and mixer metadata map:

| Address | Slot | QS name | Reset GPIO |
| --- | ---: | --- | ---: |
| 0x34 | 0 | pri_l | 115 |
| 0x37 | 1 | pri_r | 116 |
| 0x36 | 2 | sec_l | 118 |
| 0x35 | 3 | sec_r | 117 |

This distinguishes right-side routing from the earlier board labels.
Neither listening nor a real reader here has independently verified
physical output, amplifier revision/rail ownership, or the four actual
calibration states. The stock wire sample width was S32_LE. S16_LE in a
32-bit slot is a Linux 6.12 Q6 implementation choice, **not** attenuation
or an assertion of analog compatibility.

## Why 'probe without firmware' and 'quiet PCM' aren't gates

In the imported TFA98xx driver, I²C probe allocates reset GPIO and pulses it
**before** the revision read. Even an absent container does not make
probe read-only. When a container is found, its asynchronous callback
sets default profile/vstep `0/0` and preloads `tfa_dev_start` on the
internal clock before the first playback request. Some mixer profile and
volume changes can also start or unmute the devices. This is why the
old optional probe/load indication is not a go-ahead in this diagnostic.
0032 blocks three persistent-write paths; it does not independently
certify all container register operations or calibration state. Low PCM
amplitude cannot make an unmeasured preload or amplifier gain safe.

### Required evidence before any later audible test

- First use only a **separately approved, isolated ADSP** diagnostic
  with I²C15/amp, charger and sound card disabled, e.g. the #161 ADSP-only
  DTB matched to its exact signed Image and dependencies. Stage the exact
  approved ADSP firmware on the device only. Record real remoteproc/APR
  progress and relay/display continuity. Never count ALSA device
  enumeration as probe safety or playback.
- Before any later hardware admission change, independently confirm the
  actual OEM speaker variant/address map, supply/reset behavior, exact
  device-local firmware/container identity, and a known-good record of
  valid calibration for **all four** amps. Reuse an existing authorized
  OEM reading if available. Do not scan I²C or load this driver merely
  to obtain a revision; do not infer fitted revision from QEMU.
- Separately review preload/mute and measured volume bounds: validate
  the chosen output profile and max permissible step, the state before
  the first PCM, an independent stop condition and attenuated stimulus.
  Account for DSP process gain and startup transients. A missing OEM
  calibration or unproven mute is a blocker, not a reason to guess a
  dBFS, vstep, profile, or supply. No calibration/write commands, no
  container swap, and no autoplay in this PR.

## Reproduce the source test

Start from the exact #160 or #161 prepared Linux 6.12.114 source. For
#161, the recorded preimages are:

- `sound/soc/qcom/sm8250.c`:
  `58453450f188a4e5735b54a26d12121ca4a6227add796b863b9db6a417e88769`
- `sound/soc/codecs/tfa98xx-downstream/tfa98xx.c`:
  `83cd18d5b7fa9d8cbe47a81321c24443d15c74d8f433115ae1593157c955be68`

Apply `0034-asoc-tb371fc-speaker-diagnostic-gates.patch` only to a
disposable copy. Run the tests with Linux's `pcm_params.h` and
`asound.h` headers available in that tree:

```sh
python3 -B scripts/research/r34/test_tb371fc_speaker_gates.py "$linux" "$audio_dts"
python3 -B -O scripts/research/r34/test_tb371fc_speaker_gates.py "$linux" "$audio_dts"
```

The test compiles the actual fixup and guard with upstream mask helpers,
uses synthetic I²C/OF/ALSA fixtures, checks S24/S32 rejection and empty
intersection, confirms untagged paths are unchanged, and rejects any
automatic DT enablement in the diagnostic. No kernel build, signing,
DT runtime, or audible output is implied.

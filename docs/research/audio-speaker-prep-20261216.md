# Speaker bring-up preparation for the direct-ABL 6.12 kernel (2026-12-16)

> **Historical plan, not an approved bring-up procedure.** The later
> [passive-only evidence checklist](tfa9894-offline-speaker-qualification-20261217.md#passive-only-evidence-intake-follow-up-2026-12-17-utc)
> supersedes the no-container probe, regmap reads and low-level tone below.
> None proves a non-energizing or non-destructive path.

**Nothing in this note was run on the tablet.** It is desk work: reading the
repository's evidence and Linux 6.12.114, writing a device-tree layer and two
kernel patches, and compiling them. Each statement is tagged:

- **observed today**: read on the tablet on 2026-12-16 under
  `6.12.114-tb371fc-icc1` (reported by the session that ran the device; not
  re-read for this note);
- **repo evidence**: recorded earlier in this repository; the file is named.
  Much of it is static analysis of stock files that are *not* in the repository,
  so it cannot be re-checked from here;
- **source**: read in Linux 6.12.114 or in the driver patch carried here;
- **compiled**: built for this note, in a scratch tree;
- *inferred*: a conclusion, not a reading;
- **unknown**: no evidence found.

## Result in one paragraph

The speaker path has a complete description on paper and every piece of
kernel code it needs exists in the 6.12 configuration, but it cannot work from
the current CI bundle: the audio modules are not in the signed cohort, the
machine driver in that kernel does not configure the TDM port, the amplifier
driver in that kernel can write amplifier OTP memory, and neither the ADSP
image nor the amplifier container is staged. The earlier community release
(R160–R163 scripts) reached sound with the same hardware description, on a
different 6.12 build with out-of-tree modules; that recipe is the main source
for the values used here.

## What the hardware is

| Item | Value | Status |
| --- | --- | --- |
| Amplifiers | four I2C clients at 0x34–0x37 bound to `tfa98xx` on Android bus 6, DT nodes `/soc/i2c@884000/tfa98xx@34..37`, compatible `tfa,tfa98xx` | repo evidence: [android-peripheral-inventory](2026-11-23/android-peripheral-inventory.md) and its JSON (only `compatible`, `name`, `reg` were captured) |
| I2C bus | `i2c@884000` = QUP wrapper 2, serial engine 15 = mainline `&i2c15`, pins TLMM 44/45 (`qup_i2c15_default`) | repo evidence for the address; source (`sm8250.dtsi`) for the label and pins |
| Same bus | `redriver@1c` (`onnn,redriver`, unbound on Android), RTC6226 FM tuner at 0x64 (bound on Android) | repo evidence: [round 7](2026-12-08/README-round7-stock-dt-driver-analysis.md) |
| Reset lines | 0x34 → TLMM 115, 0x35 → 117, 0x36 → 118, 0x37 → 116, active high | repo evidence: [HARDWARE_MATRIX](../HARDWARE_MATRIX.md), round 7. The raw stock properties are not in the repository |
| Amplifier interrupt lines | — | **unknown** |
| Amplifier supplies | — | **unknown**. The driver carried here requests none |
| Chip revision | "TFA9894 N1A1" in the docs; the driver accepts revision IDs 0x0a94, 0x1a94, 0x2a94, 0x3a94 | the name is repo evidence from container analysis; the revision register has not been read under Linux in this port. `0x1a94` in the QEMU contract is a model parameter, not a reading |
| Audio interface | primary TDM, AFE port `PRIMARY_TDM_RX_0` (0x9000), TLMM 138 `mi2s0_sck`, 139 `mi2s0_data0`, 140 `mi2s0_data1`, 141 `mi2s0_ws` | repo evidence: round 7 (from the stock machine module and mixer XML); pin functions match `sm8250.dtsi` `pri_mi2s_active` (source) |
| Frame | 4 slots × 32 bit, 48 kHz, bit clock 6.144 MHz, channel byte offsets 0/4/8/12, stock sample format S32_LE | repo evidence: round 7 |
| Sync settings | `sync-mode 1`, `sync-src 1`, `data-out 0`, `invert-sync 1`, `data-delay 1`, `data-align 0` | repo evidence: comment in `scripts/prepare-r160-sound-dt.sh`, quoting the vendor `msm-audio-lpass.dtsi`. The vendor file is not in the repository |
| Slot per amplifier | 0x34 slot 0 (`pri_l`), 0x37 slot 1 (`pri_r`), 0x36 slot 2 (`sec_l`), 0x35 slot 3 (`sec_r`) | repo evidence: round 7, read from the container. [AUDIO_PORT.md](../AUDIO_PORT.md) and the board DTS label 0x35 "Primary Right" instead; that predates round 7. Not confirmed by listening |
| Speaker variant | `tfa98xx_QS.cnt` selected; vendor GPIO 1171 = TLMM 71 (gpiochip base 1100), high = QS | repo evidence: [tfa9894-cached-metadata](2026-11-23/tfa9894-cached-metadata.md) (the cached name, read on Android) and round 7 (the GPIO mapping). The cached-metadata note itself warns that the name is one shared slot for four amplifiers |
| ADSP memory | `adsp_mem` 0x8a100000, 0x1d00000 bytes | source (`sm8250.dtsi`); repo evidence says the stock carve-outs match ([round 15](2026-12-08/README-round15-wireless-rproc-thermal-audio.md)) |

Today on the tablet (**observed today**): `/proc/asound/cards` has no sound
card, no remoteproc is running, and the only I2C adapters are `i2c-3`, `i2c-5`
and `i2c-11`. That matches the diagnostic device tree: it disables `&adsp` and
`&i2c15`, the amplifier nodes are `disabled` in the board file, and `/sound`
is the empty node from `sm8250.dtsi` (compiled: checked in the platform
diagnostic DTB).

## What the kernel has

Baseline configuration (extracted from
`docs/research/2026-12-09/evidence/round17-Image.xz`, sha256 of the config
`fc30ee63…28d3b30`, the one the CI recipe starts from):

- `=m`: `SND_SOC_QCOM`, `SND_SOC_SM8250`, all `SND_SOC_QDSP6_*`, `QCOM_APR`,
  `QCOM_Q6V5_PAS`, `QCOM_SYSMON`, `QCOM_PD_MAPPER`, `QCOM_PDR_HELPERS`,
  `QCOM_QMI_HELPERS`, `QRTR`, `QRTR_SMD`, `RPMSG_QCOM_GLINK_SMEM`,
  `PINCTRL_SM8250_LPASS_LPI`, `SOUNDWIRE`, `SND_SOC_TFA98XX`, WCD938x and the
  LPASS macros.
- `=y`: `QCOM_CLK_RPMH`, `QCOM_RPMHPD`, `QCOM_AOSS_QMP`, `QCOM_SMP2P`,
  `QCOM_IPCC`, `QCOM_PDC`, `RPMSG_QCOM_GLINK`, `I2C_QCOM_GENI`.
- `SND_SOC_TFA989X` (the upstream driver) is not set.

### Where `SND_SOC_TFA98XX` comes from

Upstream 6.12 has only `tfa989x.c`. The CI recipe
(`scripts/research/build/icc_kernel_bundle.json` at producer commit
`bf6038b`, operations 8 and 27) applies
`mainline-port/patches/0003-wip-ASoC-codecs-add-support-for-TFA98xx-based-on-dow.patch`
(the sdm845-mainline import of the NXP downstream driver, v6.7.14) and
`mainline-port/patches/round11/0001-asoc-tfa98xx-linux-6.12-compat.patch`.
`snd-soc-tfa98xx.ko` is in the recipe's baseline module list, so it is already
in the signed cohort.

That driver (**source**):

- matches `nxp,tfa9894` and handles revision byte 0x94;
- takes its register setup, DSP patch, profiles and TDM slot assignment from a
  container file named by the module parameter `fw_name` (default
  `tfa98xx.cnt`), requested with `request_firmware_nowait`. Its
  `set_tdm_slot` and `set_fmt` callbacks do nothing;
- does not start an amplifier while no container is loaded
  (`dsp_fw_state != TFA98XX_DSP_FW_OK` skips `tfa_dev_start`);
- **as built by CI has no MTP guard.** `scripts/r160-sound/tfa98xx-mtp-guard.py`
  was only applied to the externally built R161 module. Unguarded, the driver
  can unlock the MTP key and store calibration results in amplifier OTP.

Compiled here: the four driver sources build for arm64 against 6.12.114 with
gcc 13.3 (40 warnings, no errors), with and without the guard.

### Machine driver

`sound/soc/qcom/sm8250.c` in 6.12.114 (**source**) acts on two back ends
only, `PRIMARY_MI2S_RX` and `TERTIARY_MI2S_RX` (bit clock 1.536 MHz, I2S).
For every other q6afe port it requests no clock and sets no slot layout, and
its fixup forces 48 kHz, 2 channels, S16_LE on every back end. `q6afe-dai`
does support `PRIMARY_TDM_RX_0`, but only if the machine driver calls
`set_sysclk(Q6AFE_LPASS_CLK_ID_PRI_TDM_IBIT)`, `set_tdm_slot` and
`set_channel_map`. So this board needs a machine-driver change.

The earlier release solved it with a generated out-of-tree module
(`scripts/r160-sound/make-tb371fc-sndcard.py`). That generator asserts on the
text of an older copy of `sm8250.c` and does not apply to 6.12.114 as is.

### ADSP

`qcom_q6v5_pas` for `qcom,sm8250-adsp-pas` (**source**): PAS id 1, proxy
power domains `lcx`/`lmx`, clock `xo`, AOSS QMP load state `adsp`, auto-boot.
It requests exactly the name in `firmware-name`; the board file sets
`qcom/sm8250/lenovo/tb371fc/adsp.mbn`. The loader accepts one squashed file,
or the stock `.mdt` content under that name with `adsp.b00`… next to it.

The q6 services in `sm8250.dtsi` carry
`qcom,protection-domain = "avs/audio", "msm/adsp/audio_pd"`, so APR waits for
the audio protection domain. On 6.12 that needs **no userspace daemon**: the
QRTR name service is in the kernel, and `qcom_pd_mapper` (in-kernel since
6.11, with an SM8250 table) is an auxiliary driver created by the remoteproc
code. It needs the modules `qcom_pd_mapper` and `qrtr_smd` to be loadable. The
`adspr.jsn`/`adspua.jsn` files are not used. `rmtfs` and `tqftpserv` are not
needed for the ADSP.

## What was prepared

### Device tree: `sm8250-lenovo-tb371fc-direct-abl-audio-diag-6.12.dts`

On top of the platform diagnostic:

- `&adsp` on, firmware path `qcom/sm8250/lenovo/tb371fc/adsp.mbn`;
- `&i2c15` on, `typec-mux@1c` off, the four amplifier nodes on with their
  existing reset GPIOs; name prefixes for 0x35/0x37 follow round 7;
- a TLMM state for 138–141 (8 mA, no pull, as in the R161 recipe;
  `sm8250.dtsi`'s own `pri_mi2s_active` sets `output-high` on three of the
  pins and was not reused);
- `&q6afedai` `dai@24` (`PRIMARY_TDM_RX_0`) with the sync settings above,
  `&q6asmdai` `dai@0`;
- `/sound`: `qcom,sm8250-sndcard`, model `Lenovo-TB371FC`, front end
  `MultiMedia1`, back end "Speaker Playback" → the four amplifiers.

Compiled: preprocessed with the 6.12.114 `include/` and `dtc` 1.7.0 after
applying `0016-dts-tb371fc-linux-6.12-compat.patch` to the board file; no
warning that the platform diagnostic does not already have. Not booted.

Not in the device tree, on purpose: the speaker-ID GPIO (the driver here does
not read one), amplifier interrupts and supplies (unknown), the WCD938x and
microphones, the FM tuner.

### `0031-asoc-qcom-sm8250-primary-tdm-rx.patch`

Adds `PRIMARY_TDM_RX_0` to the 6.12.114 machine driver: 6.144 MHz bit clock,
four 32-bit slots, offsets 0/4/8/12, four channels. Sample format stays
S16_LE because `q6routing` in this kernel records a width for S16_LE and
S24_LE only; the earlier recipe ran the same way. Compiled (`W=1`, no
warnings, object only). Not run.

### `0032-asoc-tfa98xx-block-mtp-writes.patch`

The output of `tfa98xx-mtp-guard.py` as a patch, so that the CI module can
carry the guard. Compiled. Not run. It is a partial guard: profile and
volume-step selection still write the volatile MTP shadow, and a container
can carry arbitrary register writes.

### Module roots (`scripts/research/r34/seal_platform_cohort.py`)

Added to `EXTRA_ROOTS`: `qcom_q6v5_pas`, `qcom_pd_mapper`, `qrtr_smd`, `apr`,
`q6core`, `q6afe`, `q6afe_dai`, `q6afe_clocks`, `q6asm`, `q6asm_dai`, `q6adm`,
`q6routing`, `pinctrl_sm8250_lpass_lpi`, `snd_soc_sm8250`. Their dependencies
(`qcom_q6v5`, `qcom_common`, `qcom_sysmon`, `qcom_pil_info`, `mdt_loader`,
`qcom_glink_smem`, `qmi_helpers`, `pdr_interface`, `snd_q6dsp_common`,
`snd_soc_qcom_common`, `snd_soc_qcom_sdw`, `soundwire_bus`,
`pinctrl_lpass_lpi`) follow through `modules.dep`. `snd_soc_tfa98xx` is
already a baseline module.

*Inferred:* the names are the ones the 6.12 Makefiles produce and every one
is `=m` in the baseline configuration, so the seal should find them; the seal
fails closed if one is missing. The workflow and its trigger file were not
touched, so no build has checked this.

`pinctrl_sm8250_lpass_lpi` is there because the earlier recipe needed the two
LPASS hardware votes (`LPASS_HW_MACRO_VOTE`, `LPASS_HW_DCODEC_VOTE`) held for
the port to run, first through a helper module and from R191 on through this
pinctrl driver. Whether the TDM port really needs them was not measured here.

## Blockers, in order

1. **Kernel recipe does not take the new patches.** The CI producer applies a
   pinned operation list; 0031 and 0032 are not in it. Until the producer is
   extended (as was done for the PM8150B charger), the CI `snd-soc-sm8250.ko`
   leaves the TDM port unconfigured and the CI `snd-soc-tfa98xx.ko` is
   unguarded. Building both as external modules is not an option on this
   kernel: `MODULE_SIG_FORCE=y` and the signing key exists only inside the CI
   build.
2. **Audio modules are not in the signed cohort.** Needs a CI run with the
   new roots.
3. **ADSP firmware is not staged.** Stock location:
   `/vendor/firmware_mnt/image/adsp.mdt` and `adsp.b00`–`adsp.b18` (repo
   evidence: round 15). It must be placed as
   `/lib/firmware/qcom/sm8250/lenovo/tb371fc/adsp.mbn` (squashed, or the
   `.mdt` under that name plus the `.bNN` files). It is not in this
   repository and must not be.
4. **Amplifier container is not staged.** Stock location:
   `/vendor/firmware/tfa98xx_QS.cnt` (26,245 bytes, sha256
   `a3f641609cbb617ea2c3169e5a9edc6c04f89a342e99fd96dacc44f216cdfa81`, repo
   evidence). The earlier recipe loaded it as
   `lenovo/tb371fc/tfa98xx_QS.cnt` through `fw_name=`. Without it the card can
   register but the amplifiers stay off.
5. **Driver quality.** The TFA98xx driver is a vendor import, not an upstream
   codec driver: legacy GPIO numbers, global state shared by the four
   instances, no regulator or runtime-PM handling, calibration and MTP code
   paths. It is the only driver available for TFA9894 in 6.12; the upstream
   `tfa989x` covers TFA9890/9895/9897 only (**source**).
6. **Unverified on this boot path:** TLMM 44/45, 71, 115–118 and 138–141 have
   never been requested under the direct-ABL kernel. On this tablet touching
   TLMM 28–31 hangs the SoC
   ([direct-abl-boot](direct-abl-boot-20261216.md)), so each new pin range is a
   first. *Inferred* to be safe because the R161 release used the same pins.
7. **Bit clock stays on** after the stream closes (same as the MI2S back ends
   and the earlier recipe). Power cost only; noted, not fixed.
8. Not addressed: microphones, headset, UCM/PipeWire profile for this card
   name (the draft in `mainline-port/ucm2/` expects controls this card does not
   have), suspend/resume, ADSP crash recovery.

## Safety

A smart amplifier protects its speaker with a model that comes from the
container and from a calibration value stored in the amplifier. With the wrong
container, or with calibration cleared, protection is wrong and the speaker
can be damaged at levels that sound normal.

- Use only the container the stock system selected on this unit (QS). Check
  its hash before use. Do not try YC "to compare".
- Do not load the driver against real amplifiers without the MTP guard. Check
  for `MTP guard` lines in the log after every step; any hit means the driver
  tried a persistent write.
- Do not select a calibration profile. (The driver creates no calibration
  control for revision byte 0x94, and hides profiles it recognises as
  calibration profiles; source.)
- The driver's own reset pulse and cold start happen at probe and at first
  playback; that is expected. A register dump before and after is the way to
  see what changed.
- First sound: one amplifier at a time is not selectable from the machine
  driver (all four share the link), so limit level instead — the softest
  profile the container offers, PCM scaled far down (-40 dBFS or lower),
  a 1 kHz tone or pink noise for a second, a hand on the tablet, stop at any
  distortion, rattle or heat. Raise in small steps. No sweeps and no full
  scale until the calibration state has been read back and looks sane.
- Sixteen-bit samples in 32-bit slots are full scale at 16 bits; the slot
  padding does not attenuate. Volume has to come from the source or from the
  amplifier profile.

## Bring-up order

Each step has one new thing and a check; stop at the first failed check.

1. On Android, read-only: the items in the next section.
2. Extend the kernel recipe with 0031 and 0032; CI run with the new roots.
   Check: the cohort contains the fourteen roots, `strings` of
   `snd-soc-tfa98xx.ko` shows `MTP guard`.
3. Boot the **platform** diagnostic DTB with the new cohort. Nothing audio is
   enabled; this only proves the bundle.
4. Audio DTB, ADSP firmware staged, **no container**, `snd-soc-tfa98xx` kept
   from loading (blacklist). Load `qcom_q6v5_pas`. Check: remoteproc
   `running`, `aprsvc:service:*` devices appear, no watchdog reset.
5. Load the q6 modules and `pinctrl_sm8250_lpass_lpi`. Check: all bind, no
   TLMM hang.
6. Let `i2c15` and the amplifier driver probe, still without a container.
   Check: four `TFA9894 detected` lines, `Failed to read` for the container,
   no `MTP guard` hits, USB shell still alive. The driver does not print the
   full revision; read register 0x03 of each amplifier through regmap debugfs
   and record it.
7. Load `snd_soc_sm8250`. Check: card `Lenovo-TB371FC` in
   `/proc/asound/cards`. Do not play.
8. Stage the QS container, reload the amplifier driver with
   `fw_name=lenovo/tb371fc/tfa98xx_QS.cnt`. Check: profiles listed as mixer
   controls for all four prefixes, no `MTP guard` hits.
9. `amixer cset name='PRIMARY_TDM_RX_0 Audio Mixer MultiMedia1' 1`, then the
   first sound as described under Safety, on `hw:0,0`, 4 channels, 48 kHz,
   S16_LE.
10. Identify which address is which physical speaker (one channel at a time
    in the 4-channel stream) and correct the name prefixes if round 7 is wrong.

## To read from the device

| Unknown | Where | How |
| --- | --- | --- |
| Raw stock amplifier node properties (reset, interrupt, supplies, any vendor property) | Android | `/sys/firmware/devicetree/base/soc/i2c@884000/tfa98xx@34` … `@37`, every property |
| Raw stock TDM node (sync settings, slot count/width, clock, pin states) | Android | device-tree nodes with `qcom,msm-dai-tdm*` compatibles and the `msm_cdc_pinctrl` node for the primary interface |
| Speaker-ID level | Android | `/sys/class/huaqin/interface/hw_info/tfa98xx` (already read: QS); GPIO 71 level from `/sys/kernel/debug/gpio` if available |
| Chip revision | Linux, step 6 | register 0x03 of each amplifier, regmap debugfs (read-only) |
| Calibration state (MTPEX, stored impedance) per amplifier | Linux, step 6 or 8, before any playback | regmap debugfs register dump of each amplifier, decoded with `tfa9894_tfafieldnames.h`; the driver exposes no calibration control for this chip. The register addresses were not worked out for this note |
| Whether the LPASS hardware votes are needed | Linux, step 9 | repeat once without `pinctrl_sm8250_lpass_lpi` only if step 9 works |
| ADSP firmware file list and sizes on this unit | Android | `ls -l /vendor/firmware_mnt/image/adsp.*` |
| Whether TLMM 44/45, 71, 115–118, 138–141 are safe to request | Linux, steps 5–6 | no hang, `/sys/kernel/debug/gpio` |
| Slot ↔ physical speaker | Linux, step 10 | listening |
| Stock playback sample format actually used | Android | `/proc/asound/card0/pcm*/sub0/hw_params` during playback |

## Sources

- Repository: `docs/AUDIO_PORT.md`, `docs/HARDWARE_MATRIX.md`,
  `docs/DRIVER_ROADMAP.md`, `docs/research/2026-11-23/` (peripheral inventory,
  TFA cached metadata, TFA module prototype), `docs/research/2026-12-08/`
  (rounds 7, 10, 13, 15), `scripts/prepare-r160-sound-dt.sh`,
  `scripts/prepare-r161-tfa-dt.sh`, `scripts/r160-sound/`,
  `scripts/r163-config/r163-audio.sh`, `scripts/r191-config/`, the board DTS
  and the round-15 DTS under `mainline-port/arch/`.
  `docs/research/2026-11-23/evidence/android-stock.json` holds no audio
  device-tree nodes.
- Linux 6.12.114 (tag `v6.12.114`): `arch/arm64/boot/dts/qcom/sm8250.dtsi`,
  `qrb5165-rb5.dts`, `sound/soc/qcom/sm8250.c`, `sdw.c`, `common.c`,
  `qdsp6/q6afe-dai.c`, `q6afe.c`, `q6routing.c`, `q6asm-dai.c`,
  `drivers/remoteproc/qcom_q6v5_pas.c`, `qcom_common.c`,
  `drivers/soc/qcom/qcom_pd_mapper.c`.
- The README's statement that the earlier release had working speakers was
  taken as given; no log of it is in the repository.

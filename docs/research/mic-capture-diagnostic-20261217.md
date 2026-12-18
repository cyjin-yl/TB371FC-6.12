# TB371FC internal microphone: opt-in capture diagnostic

2026-12-17 UTC. Standalone source candidate based on #161 (`c50dc99a`).
Not installed, no kernel or DTB built for this lane, no capture run. Default,
input-safe, ADSP-only, charging and speaker profiles are unchanged.

## Why this route

- The owner read-only checked the live stock card name (`kona-qrd-snd-card`),
  `mixer_paths_qrd.xml` and the paired QRD platform route, not generic
  `mixer_paths.xml`. QRD `handset-mic` and `speaker-mic` use two ADCs on
  `TX_CDC_DMA_TX_3` with `SWR_MIC`, not the generic DMIC1/DMIC4 path.
  `speaker-mic` is a capture use case, not amplification. No microphone
  location or channel order follows from those names. The in-repo
  [Round 15 stock observations](2026-12-08/README-round15-wireless-rproc-thermal-audio.md)
  independently record this route and both WCD SoundWire slave identities.
- Owner live stock FDT corroborates separate RX/TX WCD938x slaves and
  separate WSA devices, GPIO32 active high/deasserted and inactive low with
  16 mA drive (active-low reset), three codec supplies from PM8150 S4, mic
  bias supply from BOB, and all four mic bias settings at 1800 mV. The
  candidate uses real board regulator handles (`vreg_s4a_1p8`, `vreg_bob`)
  and leaves GPIO28–31 reserved. It does not import the R190 fixed stand-ins,
  edit the GPIO reservation, or copy raw downstream bus IDs/port maps.
  The stock GPIO function number is not a portable DT function name; the
  mainline GPIO function and reset polarity follow the upstream SM8250
  WCD9380 binding. The codec driver performs reset after enabling supplies.
- The upstream [SM8250 MTP topology](https://github.com/gregkh/linux/blob/v6.12.114/arch/arm64/boot/dts/qcom/sm8250-mtp.dts)
  and previous same-board [R190 DTS recipe](../../scripts/prepare-r190-mic-dt.sh)
  agree on WCD9380 upstream compatibles and RX map `1 2 3 4 5` / TX map
  `2 3 4 5`. These arrays map codec ports to master ports; vendor port/type/
  channel-mask triplets use a different format. Linux must actually
  enumerate and identify both slaves before this candidate is accepted.
  Upstream [SM8250 swr2](https://github.com/gregkh/linux/blob/v6.12.114/arch/arm64/boot/dts/qcom/sm8250.dtsi)
  has five inputs, zero outputs; [the SoundWire driver](https://github.com/gregkh/linux/blob/v6.12.114/drivers/soundwire/qcom.c)
  assigns playback DAI indices first, so `<&swr2 0>` is capture here.
  Both WCD slave components are necessary even in a capture-only profile;
  RX/VA macros provide clock/control dependencies, not a playback link.
- First pass isolates only `AMIC1 -> ADC1 -> TX SWR_ADC0 -> DEC0`.
  The vendor's second path `AMIC5 -> ADC4/INP5 -> TX SWR_ADC3` is not wired
  in this DT. The [R191 route](../../scripts/r191-config/tb371fc-mic-route.sh)
  records corruption with two active SoundWire ports on its kernel and
  narrows to the first mic. The [community status table](../../README.md)
  reports main mono working and secondary mic not working in its setup.
  No original R191 PCM, exact hw_params/stream log or independent receipt
  was found in this review, so that is a historical maintainer report and
  not evidence of success on this direct-ABL candidate.
- Mainline maps the vendor backend name to `TX_CODEC_DMA_TX_3` (DT DAI ID
  120, APR AFE ID 0xb037); `MultiMedia2` is the only front end. The DT
  sets Q6ASM direction `TX` and defines neither a playback back end nor
  sidetone. The diagnostic-only machine-driver patch also restricts the
  card to the expected one FE and one BE, limits requested PCM to
  48000 Hz / S16_LE / 1 channel, and does not start a headset jack or
  MBHC detection. The ordinary WCD driver still initializes its own
  internal controls/IRQ state. Keep USB-C analog mux and WSA/TFA amps off.
  Do not auto-enable the older dual-capture/headphones UCM draft.

## Source checks

`python3 -B scripts/research/r34/test_tb371fc_mic_capture_diagnostic.py`
and the same command with `-O`: 7/7 each. Tests pin the seven inherited
profiles and reject playback, amp/charger changes, dual-input routing and
format widening. Native `git apply --check`, apply and reverse-check also
passed on the exact 0031 and 0031+0034 C preimages. Patch SHA-256:
`0a9e9fd799cbdbafdcd7a2de41253b330a98ce15d8a41df4c20f92f6bd507858`.
These are source tests, not kernel/DTB compilation or capture.

## Package gate (separate owner-approved build)

1. Use the reviewed 6.12.114 producer tree. Apply
   `0035-asoc-tb371fc-mic-capture-diagnostic.patch` after 0031, or after
   both 0031 and 0034 if including the speaker safety changes. Do not
   change an existing build's source, trigger marker, or signing identity.
   Update the diagnostic producer's pre/post hash receipt. Reconcile any
   newer input/display baseline before a build; this branch is not proof
   of r38b scanout or touch under a new image.
2. Before building, verify GPIO32 remains free and GPIO28–31 reserved,
   the real S4A/BOB regulators are available (`CONFIG_REGULATOR_QCOM_RPMH`),
   and the config enables `SND_SOC_WCD938X_SDW`, `SOUNDWIRE_QCOM` and
   LPASS TX/RX/VA macros. If the real RPMh regulator provider cannot bind,
   stop instead of attaching dummy regulators or assuming bootloader votes.
3. Opt in to the new mic DTB only. Decompile and verify the two DAI links,
   TX-only FE, both SoundWire clock/control nodes, ADSP enabled, and
   charger, WSA, SE15, USB-C analog mux, all four TFA nodes disabled.
   Validate the normal input-safe and ADSP-only DTBs remain unchanged.
4. Add [these opt-in roots](../../scripts/research/r34/mic-capture-6.12.roots)
   to the one-build #161 closure: same Image, release, config, module
   hashes, embedded certificate, dependency graph and depmod indexes.
   WCD MBHC/class-H, regmap SoundWire and LPASS macro-common are
   dependencies; don't copy a different Image's R190/R191 modules.
   Require the actual SoundWire controller module, not just its bus core.
   Keep the TFA98xx and charger modules outside the active tree as in #161.
   Stock ADSP firmware (including split segments when applicable) stays
   device-local only; use the authorized board copy, never a package from
   a different SM8250 board. No recording service, boot mixer sequence,
   SSH recording, firmware bundle, or unattended flash/reboot.

## First attended test

Only after exact package checks, owner approval and rollback readiness:

1. Qualify ADSP-only separately: capture-only depends on signed firmware,
   Q6V5 remoteproc running, PDR mapper/QRTR/SMD and APR audio/AFE/ASM/ADM
   services. If this fails, stop before codec power and keep a bounded log.
2. Boot the mic variant. Confirm actual regulator bindings before codec
   probe, then both expected WCD SoundWire devices attached, no WSA or TFA
   claimed, no DSP restart, and no regression to screen/input/network.
   The board card `TB371FCMic` must have one capture PCM and **no playback
   PCM** and no headset jack. Resolve card and capture device from the
   actual enumeration, not historical `hw:0,2`.
3. While no media service is opening this card, inspect actual controls
   before touching any. On the isolated card, the first route uses
   ADC1 Switch, ADC1_MIXER Switch, TX0 MODE=ADC_HIFI, TX DEC0 MUX=SWR_MIC,
   TX SMIC MUX0=ADC0, TX_AIF1_CAP Mixer DEC0, and finally
   MultiMedia2 Mixer TX_CODEC_DMA_TX_3. Check alternate ADC mixers and
   DEC1–7 are off. Leave factory-level input gain or use the observed
   QRD ADC1 value 6 if the exact control matches. Do not apply an OEM
   `TX_CDC_DMA_TX_3 Channels` control blindly. Abort and restore the
   changed capture controls if any required name/value or channel
   precondition is missing. No playback controls, speaker or headset
   amplifier, second input, or loopback/sidetone.
4. Only in the attended capture test with explicit permission, open exact
   `hw:` (not `plughw:`) at 48 kHz / S16_LE / mono for a few seconds.
   Validate active hardware parameters, soundwire stream, no XRUN, and a
   time-varying response to a non-speech cue above idle, not only a nonzero
   startup transient. Retain only metadata/aggregate energy for this
   diagnostic, no raw PCM. Close capture and restore the changes. A card
   listing, byte count, zero-filled data or successful open is not mic
   acceptance. Stop on PMIC/bus/probe errors, hangs or unexpected
   power changes. Two-channel/noise cancellation, UCM/PipeWire and
   suspend/resume are follow-ups.

## Separate speaker boundary

This does not admit TFA playback and does not change #163. A first speaker
test needs per-amp revision/IRQ/supply/reset and confirmed QS-container
identity, trustworthy stored/valid calibration per amp, and an audited
probe/container path that cannot reset-start or unmute an unqualified
amplifier. Missing container alone is not safe: the imported driver can
toggle reset during probe, and the asynchronous callback can start the DSP
before PCM. Software gain alone cannot establish safe analog gain. Use
the separate speaker lane and preserve its power-off guard.


## Pack readback and first-boot checkpoint (2026-12-17 UTC)

The exact same-run ADSP-only image was rebuilt from a verified delta in the
tablet's tmpfs. Its entire hash matched the host-verified signed pack.
The GENI51 boot ID and whole recovery partition were checked before RAM
reconstruction; the boot ID was rechecked afterward. The staged candidate
was not flashed or booted.
Do not infer a startup test from this. A subsequent reset will discard
the RAM candidate; after a disconnect, resumption first checks boot ID
and reads back the staged hash rather than writing anything.

The recovered same-board Android ADSP firmware is the **split** Qualcomm
MDT representation, not a self-contained squashed MBN. The private
qualification adapter for this build checks the unchanged MDT header under
the expected basename, the exact required partner segments and their
checksums, mode/ownership, and absence of another firmware path or
persistent overwrite. It passed a dry-run check on the private host set
plus five negative cases. Do not use an older single-image helper or
combine the header and segments by filename order. A signed kernel image
does not authenticate the OEM firmware set; qualify both independently.
The firmware stays private and has not been staged to the running tablet.

The first ADSP validation must not load SoundWire capture, operate a
speaker, or open a capture PCM. Require a healthy boot, network and
recovery path before changing a partition, then a separate attended
maintenance session for actual PAS/Q6/APR. Only a clean running ADSP
and received APR audio services without restart qualifies this checkpoint.
A firmware read, a reported remoteproc device, or signed-module admission
by itself is not a pass. The follow-on capture-only image stays separate.

### Signed ADSP-only DTB and OEM segment bounds

An independent offline check on 2026-12-17 at 06:22 UTC parsed the
memory-region phandle from the signed ADSP-only DTB and checked all 20
OEM ELF32 program headers against the
[Linux v6.12.114 MDT loader](https://github.com/gregkh/linux/blob/v6.12.114/drivers/soc/qcom/mdt_loader.c#L315-L405).
The exact private split set has 18 loadable segments, 17 requiring files.
The relocatable footprint and the DT reservation both equal 30,408,704
bytes (29 MiB), including the loader's page-aligned high address: **zero
headroom**. The check rejected each of an undersized reservation, a missing
segment, and file size greater than memory size. Do not mix firmware from
another unit/profile or resize an adjacent reserved region. This proves
only offline segment coverage and sizing. It does not authenticate PAS,
prove the reservation's runtime usability, or qualify sound hardware.


### Independent comparison of the two signed DTB variants

Read back both exact signed images, then parsed their embedded DTBs rather
than inferring status from the patch text. ADSP-only enables the ADSP PAS
node, leaves all three SoundWire controllers disabled, and does not expose
the `TB371FCMic` card. In Mic-capture only, the RX and TX SoundWire
controllers, codec and diagnostic sound card are enabled; the third
SoundWire controller remains disabled. The `TB371FCMic` card has just the
MultiMedia2 front end (DAI ID 1) and the capture backing link (AFE DT DAI
ID 120). WCD reset resolves to GPIO32 active low; IO/RXTX/buck resolve to
SMPS4 and mic bias to BOB. Four TFA speaker nodes and the charger remain
disabled in both signed variants. These are static bindings and node
statuses, not current measurements, runtime rail ownership, PCM
registration or actual microphone capture.

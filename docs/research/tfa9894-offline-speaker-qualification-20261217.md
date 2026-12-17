# TB371FC TFA9894: offline speaker qualification

2026-12-17 UTC. Source/file analysis on top of [#163](https://github.com/cyjin-yl/TB371FC-6.12/pull/163).
**This diagnostic is intentionally not a boot, probe, calibration or playback
path. Speaker power must stay off.** No Image, DTB, module, firmware or
workflow changes.

## What the owned OEM files actually show

The previously frozen [stock firmware receipt](2026-11-23/evidence/stock-firmware-bundle.json)
names a single QS container (26,245 bytes, SHA-256
`a3f641609cbb617ea2c3169e5a9edc6c04f89a342e99fd96dacc44f216cdfa81`).
A bounded offline inspection of the exact pinned archive and member verified
their SHA-256 values, the PM 3_01 declared size and CRC, four devices, twelve
global profile entries and two livedata entries. Each device refers to eleven
profiles. The [cached stock metadata](2026-11-23/tfa9894-cached-metadata.md)
corroborates **a shared QS firmware-request name**, not each amplifier's
identity, successful load, calibration, or GPIO strap level.

Match by I²C address, not sorted numerical order. The owner QRD selector
labels and reset GPIOs come from the [Round 7 stock trace](2026-12-08/README-round7-stock-dt-driver-analysis.md);
the field values below come from the bytes of the exact QS container.

| QS index | I²C | Name / stock QRD selector | Reset GPIO | Declared RX sinks `TDMSPKS / TDMDCS` | Declared source-3 `TDMCF2S` |
| ---: | --- | --- | ---: | --- | ---: |
| 0 | 0x34 | pri_l / left-up-speaker | 115 | 0 / 1 | 0 |
| 1 | 0x37 | pri_r / right-up-speaker | 116 | 0 / 1 | 1 |
| 2 | 0x36 | sec_l / left-down-speaker | 118 | 2 / 3 | 2 |
| 3 | 0x35 | sec_r / right-down-speaker | 117 | 2 / 3 | 3 |

**Correction to Round 7's interpretation:** `0x24[15:12]` is
`TDMCF2S`, the slot for **output source 3** in both imported TFA9894
field maps. `0x23[3:0]` and `0x23[7:4]` select input sinks 0 and 1.
The unique output-source numbers are not proof of a one-to-one playback
input or physical speaker assignment. The secondary voice profile even
overrides the recorded RX sink pair to 0/1. Resolve sink enables, the
DSP routing/mono mix and physical output independently before treating
this as a playback map. All four container device IDs are zero, not
per-amplifier silicon revision reads.

| On all four lanes | Verified declarations | What this does **not** prove |
| --- | --- | --- |
| Profile 0 `music` | sets AMPE=1, DCA=1, references two active files | safe amplifier/boost enable or a muted preload |
| `ringtone`, `ringtone_hs`, `voip`, `lowpower`, `mmi`, `lowvolume` | likewise AMPE=1 and DCA=1 | a safe analog gain; the word `lowvolume` is not a bound |
| `powerdown.standby` | active PWDN=1; no active file descriptor | an inert way to probe, or a guarantee of the state *before* this profile is selected |
| `calibrate.cal` | active AMPE=1 and DCA=0, with a file descriptor | valid stored calibration, or a passive way to read it |

The packed ABI distinguishes a bitfield descriptor (16) from the default
restore boundary (17). The tool reports active and default sections
separately, and tracks opaque file/patch/DSP message entries rather than
interpreting embedded code as safe. It never translates a digital setting
or a volume step into a measured sound-pressure or analog gain limit.

## Reproduce without touching an amplifier

Use an **already retained, authorized offline file** in its existing
private workspace. Invoke precisely one of:

```sh
python3 -I -B scripts/research/audio/inspect_tfa9894_speaker_cohort.py --archive "$OEM_ARCHIVE"
python3 -I -B scripts/research/audio/inspect_tfa9894_speaker_cohort.py --container "$OEM_QS_COPY"
```

The script requires the exact archive/member pins or exact standalone
QS size/hash. It rejects links/special files and kernel/device paths,
reads the named tar member into memory, decodes a bounded structure and
prints only selected fields, names, counts and the blockers. It writes
no persistent files and never opens a hardware interface. It cannot
choose YC, rewrite/extract anything, execute the OEM driver, or authorize
a later hardware step. An exit status of zero means the offline metadata
parsed, **not** that the amp gate passed. Do not publish the firmware,
raw register lists, diagnostic exports, audio or device identifiers.

Synthetic positive and negative checks:

```sh
python3 -B scripts/research/audio/test_tfa9894_speaker_cohort.py
python3 -B -O scripts/research/audio/test_tfa9894_speaker_cohort.py
```

## What would actually remove a blocker

For each of 34/37/36/35, find a **pre-existing, authorized OEM service
receipt or cached diagnostic export**, not a new register read. If no
such record exists, mark these fields missing. Keep raw receipts private.
Record the owner-unit/stock-build provenance, acquisition time and source
digest, I²C address, checked silicon revision, documented supply/reset/IRQ
behavior, the source/spec for the calibration policy, and the recorded
`MTPOTC`, `MTPEX`, and `R25C` with units and valid OEM bounds. Use the
matching silicon field map, distinguish a model/preset from the stored
coil measurement, and account for a policy that obtains impedance from
DSP instead of an MTP one-time result. Do not substitute a nominal load
or a different unit, or assume a completed bit is enough. The QS file
and current source review do not supply those four actual calibration
receipts.

Do **not** run the historical `r161-tfa-probe.sh`, modprobe the codec
with a missing container, change an ALSA control, or read a TFA
register/debugfs/sysfs attribute to fill missing fields in this diagnostic.
The imported driver's I²C probe pulses reset before revision detection.
On container arrival it selects profile/vstep 0/0 and starts preload
before any PCM; standby selection in this code still touches hardware.
The three-op MTP guard is not a zero-write guarantee. Even a register
“read” may send a bus address phase or clear sticky state. #163's tagged
OF probe rejection, disabled SE15/amplifier nodes and #161's separated
module paths are preserved. A safe later hardware admission design
would need to establish muted startup/failure and genuine output limits
independently, not work around these gates.

Source interpretation: the exact imported
[tfa98xx patch](../../mainline-port/patches/0003-wip-ASoC-codecs-add-support-for-TFA98xx-based-on-dow.patch)
contains the packed layouts, driver flow and N1/N2 field definitions.
The [Goodix TFA9894 datasheet](https://www.goodix.com/en/docview/TFA9894%20SDS_Rev.4.1?objectId=51&objectType=document&version=269)
describes separate DSP protection, boost and Class-D stages. Neither
source identifies the live state of this unit's four amplifiers.

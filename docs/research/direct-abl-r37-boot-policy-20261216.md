# Direct-ABL r37: boot recipe audit and same-slot review gates

2026-12-16 UTC · **Proposal, not initramfs configuration or an updater.**
The [companion manifest](direct-abl-r37-boot-policy-20261216.json) separates
the witnessed boot inputs from proposed defaults. Neither document is
consumed by a loader. No board, boot or workflow change is part of this
review.

## Exactly which r37?

| Evidence | What it establishes |
| --- | --- |
| [#155 handoff](HANDOFF-20261216-2300UTC.md), `1b1b619` | Direct-ABL recovery image recipe. At handoff the r37 write had **not happened**. The `mkinit37.py` recipe and CPIO are not in this checkout. |
| Owner session, 23:02 UTC | The 19,587,072-byte direct-ABL r37 image booted in slot `_a`. The verified `recovery_a` image-length prefix SHA-256 was `4c5be3b192c274566f52872ad08814a828c6ee081e06803b9f672fd78b37f406`. The earlier `not flashed` note is historical. |
| [CI run 49919492634](https://github.com/cyjin-yl/TB371FC-6.12/actions/runs/49919492634), head `b507815c`, artifact 17057173992 | Same-run Image and 62 signed AArch64 modules, not a boot test. The final artifact was independently checked against the ZIP digest, Image SHA-256, embedded certificate, configuration, and all 62 module hashes and CMS signatures. It contains no firmware or private signing key. |
| Repository `initramfs/init-v56-5-controlled-linux-6.12-r37` and `load-linux-6.12-r37` | Separate V56.5 Arch/KDE **kexec** loader, with a different Image hash and command line. Do not change it or transplant it into this direct-ABL boot. |

The candidate Image SHA-256 is `8f74cbe6c2d617bf086ea6ecfb066af2323bd706701f3b1e33bb5e3ddb754509`.
The certificate SHA-256 is
`cb1b79791380ecb5e5e562ee0f5c14b7c276a404f33f068312f24002c53ab544`.
`6.12.114-tb371fc-icc1` is used by several builds; matching that string
does **not** establish compatibility. Keep the Image, config, DTB, CPIO,
certificate and module manifest together. No module needs conversion to
built-in merely to encode order. In particular, do not substitute a
module from a local build or the independent #161 diagnostic draft.

### Package contents are not startup policy

The platform sealer's `wifi-cohort.json.module_load_order` is a packaged
dependency traversal. It includes `qcom_pm8150b_charger` and the
baseline `snd_soc_tfa98xx` (without the later 0032 MTP guard), and lists
`msm` before `qcom-refgen-regulator`. Required probe sequencing and
runtime suppliers are not all ELF dependencies: the artifact also
lists `ath11k_pci` before the PCIe PHY and WCN power-sequence modules.
Never replay that list as an init script.

The operator independently extracted the exact recovery CPIO's early
display table and `wifi-load.paths`. The manifest records both
**verbatim basenames and their relative order**. These are planned
insertion attempts, not a timing trace of driver binding. In r37,
REFGEN is first in the display table and `michael_mic` first in the
deferred list; charger and TFA98xx are absent from both. The deferred list
includes the Bluetooth transport (including its linked `btbcm` dependency,
which is not evidence of Broadcom hardware). A future Bluetooth hold-out
needs a separate variant, not a silent change to this recorded boot. The 42
ordered CPIO names were found in the signed artifact; the 37 illustrative
default names in the JSON are disjoint from its hold-out list and satisfy
that artifact's static module-dependency ordering. This is a host check,
not a proof that the reduced list boots.

## Proposed stable-boot gates

| Gate | Keep on the proved path; stop or report on failure |
| --- | --- |
| Same build | Check the exact receipt, signing certificate embedded in Image, enforced module verification, and actual module/signature inventory. Verify the boot payload and the userspace reachability of the same module tree, not only the release string. |
| Display and touch | Keep the supported 120 Hz configuration. Retain the observed display sequence, especially REFGEN before DRM/DPU/DSI and `msm`; preserve the Novatek touch module and current calibration. Check sustained picture and touch before declaring success. No auto mode changes, DPMS/blanking, lock action that blanks, or suspend. 60 Hz and 144 Hz are not accepted modes for this baseline. CRTC-disable and suspend/resume remain unqualified. |
| Wi-Fi and relay | Keep the witnessed load order, notably Michael MIC before the Wi-Fi chain, and retain the QCA6390 PHY/PMU/pwrseq, PCIe, ath11k, MHI/QRTR/QMI closure. Do not turn a probe order inferred from dependencies into a new default. Require endpoint and firmware-ready evidence, then association and routed traffic, then the existing paired relay online. Preserve the current identity and local profile; an enabled service or a local process is not a post-boot reconnect result. |
| RTC and battery | Keep signed `rtc-pm8xxx` for enumeration and the existing MM8013/I²C3 telemetry (`CONFIG_FUEL_GAUGE_MM8013=y`). RTC presence is not wall-time persistence; use independently verified network time and don't write RTC/NVM offsets. Gauge voltage/current/temp/capacity don't prove that Linux is charging. |
| Keep experiments out | The normal candidate must not auto-load the charger or codec. Check both initramfs and installed/rootfs module paths and DT probe policy; an alias blacklist alone does not block an explicit module load. For a future safe default, keep risky nodes disabled or modules outside the indexed boot tree. No auto-start of optional Bluetooth or audio. Do not add private NVM/audio firmware or experiment with charger limits/suspend. This does not unload anything on the current live device. |

A manually loaded charger has been observed separately; it does not
authorize making it a default or rebooting through that active charge
test. Do not enable the guarded speaker/ADSP diagnostics, copy unpaired
modules, or promote new pen, keyboard, audio or alternate refresh
features based on package installation or input-node creation.

### Bluetooth boundary: UART setup is not an adapter

The initial r37 included the signed transport and UART6/serdev binding,
not the firmware. In a separate attended check at **23:11–23:15 UTC**, the
operator staged verified Debian `20250410-2` QCA firmware only in the
device-local Debian root and rebound the isolated UART. The kernel logged
both `qca/htbtfw20.tlv` and `qca/htnv20.bin` plus completed QCA UART setup.
Wi-Fi remained up. Those files were **not** added to the recovery image,
this repository or the signed cohort.

[Linux 6.12.114 btqca.c](https://github.com/gregkh/linux/blob/v6.12.114/drivers/bluetooth/btqca.c#L803-L911)
derives QCA6390 rampatch/NVM filenames from its actual ROM version, not
the WCN399x `cr*` naming. The management readback still had **0 configured,
1 unconfigured controller**, missing-options **0x02**, which
[the kernel defines as public address](https://github.com/gregkh/linux/blob/v6.12.114/include/net/bluetooth/mgmt.h).
`hci0` is therefore not proof of a usable adapter, scanning or pairing.
Leave it optional until a unit-specific, lawful, device-local identity
source and supported provisioning mechanism are independently established.
Do not copy a guessed/shared address, write controller NVM, or store a
unit address or private firmware in Git.

## Same-slot update checklist (manual, separately approved)

1. **Choose an attended window.** Treat current Linux-to-recovery as
   untested. Do not reboot while the manually enabled charger is delivering
   current. Stop if thermal or display teardown is still in testing, the
   console is not independently reachable, the relay
   is the only access path, or there is no clear return route to Android.
   The existing confirmed recovery entry is the operator's Android helper.
   The observed PON binding and recovery-mode DT property are not proof
   that a direct Debian reboot will return to this recovery.
2. **Bind all evidence to a specific artifact and target.** Resolve the
   actual partition identity and size and confirm slot `_a`. The proposed
   image must fit `recovery_a`; record its exact bytes and SHA-256 after
   staging as well as the Image, DTB, initramfs and same-run certificate
   receipts. No prefix match or stale staged push is sufficient.
3. **Preserve verified rollback first.** Make a full byte-count backup of
   the current `recovery_a`, read back/verify its SHA-256, and keep a
   separately accessible verified copy. Preserve any existing stock
   recovery backup untouched; it is different from rollback to the
   previous tested image. If backup/hash/access cannot be verified, stop.
4. **Get the owner's approval for this exact write and reboot.** A previous
   r37 authorization is not authorization for a new image. Change only
   `recovery_a`; no slot switch or direct writes to `recovery_b`, `boot`,
   `super`, `misc` or userdata. Do not replace or augment the existing
   recovery helper. Verify the actual written
   **image-length prefix** hash before using the tested Android recovery
   entry. A whole-partition hash is a separate check for a full backup
   or rollback, not interchangeable with the image hash.
5. **Judge success from the next boot.** Check the exact boot evidence,
   120 Hz display/touch, Wi-Fi route and the relay's existing identity
   after reconnect. A good previous session does not pass this gate.
   No unattended retries. If the approved rollback is needed, restore
   only the exact matching full backup, verify the whole partition,
   and re-check the known entry path with the owner.

This is not a script or automatic reboot design. It does not attest the
current battery mode, a future cold boot or any ability to restore without
the owner.

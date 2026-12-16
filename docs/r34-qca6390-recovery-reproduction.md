# R34 Wi-Fi recovery: offline assembly

The [successful hosted run 49876047306](https://github.com/cyjin-yl/TB371FC-6.12/actions/runs/49876047306) built exact candidate `15b5ae52d0a12f39934bd73fa89485f8b18849bf`. [Artifact 17040556680](https://github.com/cyjin-yl/TB371FC-6.12/actions/runs/49876047306/artifacts/17040556680) ZIP was verified before assembly.

| Component | SHA-256 |
| --- | --- |
| Hosted ZIP | d176db81e665f7903c45f9a10216072298d8451b0d89da74ce5d07901f729f7a |
| Raw Image | 8b7cde3068c4ea2c62c123294101168de1c0a5ae0faafb16b26c827c2b0175ac |
| Embedded certificate DER | 3196c425e10a2ca1568ebbeda0fc4e988c2dd3bc3024cff808a602c3bcca7333 |
| Candidate DTB | 20d7b59374ec4b60b202cb35b3c312c548021ab758c06ca810bdb50546a07816 |
| Compressed kernel | 94a1748fc17ca3345974c53dfac2ee286f2a8bbd529081eac9283306f57d436f |
| Compressed initramfs | 87e76ea118b80c4db7c9cf69ea7cb645c2762a8a59c0a4b6f8a757ff36aa09b5 |
| Recovery | fc43e21ebf4434e1514612ba570973a05ffb13cd7cd0121dc3c448fa1c087f42 |

Recovery was 19,230,720 B versus the packer's conservative 100,663,296 B limit and the measured 104,857,600 B recovery_a backup size. Android boot v2 header, payload hashes and AOSP ID were verified.

## Assemble

1. Verify archive hash and the cohort manifest. Require the exact certificate uniquely embedded in the kernel, `CONFIG_MODULE_SIG_FORCE=y`, and SHA-256, exact-certificate detached CMS verification and vermagic `6.12.114-tb371fc-icc1 SMP preempt mod_unload aarch64` for all 46 modules. Keep all 32 baseline modules. Old unsigned or differently signed modules are rejected even if vermagic matches; the old signer private key was not exported.
2. Run `scripts/prepare-r34-wifi-dt.sh` on the exact original R34 DTB. Check the candidate digest above; only PCIe0 and its PHY are enabled, with the QCA6390 endpoint attached to existing PMU rails.
3. In fresh staging, extract original R34 initramfs. Replace the flat lib/modules with the artifact's versioned tree; update the original direct USB PHY insmod to locate that module recursively. Compute the transitive closure of `module_roots` using staged modules.dep and keep cohort `module_load_order` for those 14 entries. Write their absolute paths to /wifi-load.paths. Immediately after the original USB PHY insmod, start a background loop that insmods those paths and records each result and PCI/IEEE80211 sysfs listings in /run/wifi.log. Preserve original diagnostic timeout and remaining init logic.
4. Use Fedora `atheros-firmware-20261124-1.fc45.noarch`; stage verified **uncompressed** amss.bin, board-2.bin, m3.bin and Notice.txt under lib/firmware/ath11k/QCA6390/hw2.0/. [Exact hashes and package verification](https://github.com/cyjin-yl/TB371FC-6.12/pull/157#issuecomment-7781785940). The kernel does not support compressed firmware. Generic board IDs 4/255 are available, but Lenovo board selection is unverified.
5. Repack sorted, NUL-delimited newc cpio (archive owner 0:0), using `gzip -9n` on it and the raw Image. Use the original R34 Android boot v2 packer and original R34 command line, substituting only kernel, initramfs and DTB. Verify the result and compare to the capacity before considering a hardware test. Fresh builds have fresh signing keys; compare digests only for the exact artifact and assembly above.

## Rollback and acceptance

Keep a hashed pre-test recovery_a backup and original known-good R34 image. Only separately authorized recovery_a tests, no slot change or other partition writes. On failure, restore known-good recovery_a. Record separately: (1) PCIe link and endpoint 17cb:1101; (2) ath11k binding, MHI readiness, QMI response/firmware and selected BDF; (3) actual WLAN PHY/interface. None are shown by offline verification alone; see the live receipt below. A PHY is not proof of usable RF, AP association, DHCP or internet.

## Live receipt: one owner-authorized physical boot

On 2026-12-17 at 04:17–04:19 Beijing time, the operator saved and checksum-verified the current 104,857,600-byte `recovery_a` backup (SHA-256 `2b4e41778685cb7b22a1e1a1c04d186d24b6947377a6c04e7b75c36d1257b8a4`), and verified its prefix against the exact R34 image. Only `recovery_a` was written, using the 19,230,720-byte candidate above; direct-I/O readback matched. The normal reboot returned to Android slot `_a`; the existing `rb-recovery` Termux helper then entered recovery without switching slots.

- **PCIe:** `17cb:1101` enumerated at `0000:01:00.0` and bound to `ath11k_pci`; BAR0 and 32 MSI vectors were reported. An initial PHY link-not-up warning preceded enumeration. This one successful sequence does not establish repeatability across cold boots.
- **Driver and firmware:** QCA6390 hw2.0 reported successful MHI power setup. QMI reported chip ID `0x0`, family `0xb`, board ID `0xff`, and firmware `0x10121492`. The exact selected board-data entry was not shown in this receipt.
- **WLAN:** The kernel exposed `phy0` and `wlan0`. `ip link set wlan0 up` succeeded (flags `0x1002` → `0x1003`); operational state remained down while unassociated. A subsequent passive scan using Debian trixie's signed `iw 6.9` and libnl, staged in RAM only, exited 0: **47 BSS entries** (2.4 GHz: 32; 5 GHz: 15; 6 GHz: 0). No SSID or BSSID was retained. Passive scanning on 2.4/5 GHz is verified; association, DHCP/IP, throughput and broader RF quality remain unverified.

## Association follow-up: crypto dependency and signed regulatory database

A subsequent authorized AP association attempt stopped before PSK validation: `failed to allocate michael_mic shash: -2` preceded RX-defrag/DP-peer setup failure and `failed to insert STA entry for the AP (error -2)`. The original build config has `CONFIG_CRYPTO_MICHAEL_MIC=m`, and its installed module is listed in the build's modules.order, but the original hosted public archive and staged 46-module cohort did not include its signed bytes. This path uses a runtime crypto alias rather than an ELF module dependency.

The revised cohort explicitly selects `michael_mic` from the same signed build, requires its generated `crypto-michael_mic` alias, and loads it before ath11k. The exact [repair build 49896969965](https://github.com/cyjin-yl/TB371FC-6.12/actions/runs/49896969965) was triggered once on `37b45dfc8078ebc9a9ca386a320f0ed7dc12dd65`. Do not reuse the earlier table's hashes for the new build, or relax module signature enforcement. Keep association/IP pending until tested.

Separately, `regulatory.db` reported `-2` (file not found). The original build config requires a signed database and uses kernel regdb keys. Fedora `wireless-regdb-2026.09.03-1.fc45.noarch` passed `rpm -V`. Offline detached CMS verification succeeded against the upstream Linux 6.12.114 `wens` certificate, and the exact certificate occurs in the old cohort's `cfg80211.ko`. New packaging should verify the same trust anchor in the rebuilt module and stage both `regulatory.db` (SHA-256 `7e236caecd939c8ec98be4870bf30422f28ffef2565a38aaaa2d9ddabd0c2641`) and `regulatory.db.p7s` (`50332f0db09b8bcc719235ec4985c27377f2cc2f42abb7b5dcf951866c5a888a`) under `/lib/firmware/`; preserve normal regulatory handling and validate kernel acceptance separately. No regulatory override or additional trusted key was applied.

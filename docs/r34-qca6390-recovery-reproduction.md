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

Keep a hashed pre-test recovery_a backup and original known-good R34 image. Only separately authorized recovery_a tests, no slot change or other partition writes. On failure, restore known-good recovery_a. Record separately: (1) PCIe link and endpoint 17cb:1101; (2) ath11k binding, MHI readiness, QMI response/firmware and selected BDF; (3) actual WLAN PHY/interface. None are shown by offline verification. A PHY is not proof of usable RF, AP association, DHCP or internet.

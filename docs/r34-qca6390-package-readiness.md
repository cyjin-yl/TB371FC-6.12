# R34 QCA6390 evidence and packaging gate

Draft only: this records the build contract. It does not publish firmware, modify the existing ICC producer/profile, run CI, or authorize activation, flashing, or booting.

| Input | Verified value |
|---|---|
| R34 compressed kernel | `bdedce586ab49e00eb70c853220cec9dca9c2efe98e3a4c34ebdf7e7b99c1763` |
| R34 raw Image | `3b7344bcf8f461f3e63d03423f010cc61eb3c702a6cffabf8b3254ce75b90aa5` |
| [Exact ICC artifact](https://github.com/cyjin-yl/TB371FC-6.12/actions/runs/49087115373/artifacts/16665119840) | `33ce0bd315a4e2936ba0752b1ae0e9362dc4cb64ef2a1267f25c8099c2657481` ZIP |
| Producer / source | `bf6038b13a3483406a99a3eee9647f9ae67e392d` / `920e1db2525283d98831803c4be2ee217c396aa6` |
| R34 source DTB / static candidate | `0bd0b4eb197595ba8de1dfee5f78d68292a85f8da6f4e23d4445a483fa09c60c` / `20d7b59374ec4b60b202cb35b3c312c548021ab758c06ca810bdb50546a07816` |
| Existing module ABI | `6.12.114-tb371fc-icc1 SMP preempt mod_unload aarch64` |
| Existing embedded module certificate SHA-256 | `4094b569290c50497a2b0da00e78aa2d4b7320d585ce8a72ead70814fe461461` |

The exact ICC ZIP exports 32 modules for `usb-qce-hash-bwmon-msm-venus-core-v1`, not the complete kernel build output. The WLAN modules are in `modules.order` but not in the artifact. The producer removed its private key, and did not publish it. R34 enforces signatures; matching vermagic is insufficient.

## Next build input and output contract

1. Starting from the pinned producer, extend `scripts/research/build/icc_kernel_bundle.py`, its recipe `scripts/research/build/icc_kernel_bundle.json` and its paired tests. Use the existing Venus profile's explicit resolution/validation helpers as the model. Add a separate opt-in profile, retaining the entire Venus profile baseline. Do not edit the default profile, qualification labels, source identity, signature checks, or key retention policy. Only add an explicit opt-in selector in `.github/workflows/icc-kernel-bundle.yml` after tests prove that default selection and legacy output remain unchanged.
2. Export `ath11k_pci` and `phy_qcom_qmp_pcie` as roots, plus `pwrseq_qcom_wcn`, `pci_pwrctl_pwrseq` and `qrtr_mhi` because runtime/modalias-triggered components need not be direct dependencies. Resolve a complete dependency closure from the **same** built tree, including `ath11k`, `cfg80211`, `mac80211`, `pwrseq_core`, `pci_pwrctl_core` and `qrtr` whenever they are modules. Validate only the resolved configured names; do not assume the legacy msm8996 PHY or ath11k AHB bus is required for QCA6390 PCI.
3. Create the new Image and all included modules together under one fresh build key. Verify every module against the certificate embedded in the exact Image, preserve enforced signing, and never publish the private key. Emit Image SHA-256, certificate fingerprint, per-file compressed and unpacked hashes where applicable, module dependency closure and installation paths, architecture, vermagic, and a dependency map validated for that Image. Reject omitted roots, missing dependency paths, a mixed certificate, or missing previously exported R34 drivers.
4. Firmware candidate: Fedora `atheros-firmware-20261124-1.fc45.noarch` (`linux-firmware-20261124-1.fc45.src.rpm`); package integrity was checked with `rpm -V`. R34 has `CONFIG_FW_LOADER_COMPRESS` disabled. Stage uncompressed `ath11k/QCA6390/hw2.0/{amss.bin,board-2.bin,m3.bin}` with the accompanying notice. Verify hashes against the evidence comment on this PR. Existing board-2 contains generic QMI board IDs 4/255 and named Xiaomi variants; there is no proven Lenovo-specific board match.
5. Keep original R34 unchanged; carry a content-addressed candidate DTB and separately identified initramfs. Treat physical acceptance as sequential gates: PCI endpoint `17cb:1101` enumerates; ath11k binds and QMI/board firmware responds with evidenced board selection; a WLAN PHY appears. None has yet been demonstrated in the candidate.

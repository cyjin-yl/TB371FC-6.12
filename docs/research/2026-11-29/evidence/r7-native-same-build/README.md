# Native R7 media with modules from the same kernel build

This retains the exact diagnostic media entry point actually executed at
`/work/r7-same-build-media-1248-20261129-01/repack.py`, together with a compact
result. It uses the existing Fedora root, target `depmod`, early-init helper,
module ABI checker and signed Kbuild outputs. It does not replace the fresh R7
construction recipe or grant the new files the historical frozen qualification.

## Why the modules had to change

Enabling the PSCI CPU power-domain provider changed the kernel's BTF type data.
The established certificate and all 84 imported-symbol CRC checks still
matched, but the first native diagnostic run rejected old modules with
`failed to validate module [...] BTF: -22`. This included `autofs4` and the
`icc_bcm_voter` dependency of `qnoc_sm8250`, which is on the UFS supplier path.

That run did execute the corrected `/init.tmpfs`, load SELinux policy and start
systemd in initrd. It did not mount the real root. Matching the release string,
signature certificate and imported-symbol CRCs alone was insufficient to reuse
the old split-BTF modules with this kernel.

The source of that observation is
`/work/r7-native-psci-init-1248-20261129-01/board-run-01/serial.log`, SHA256
`3d88397fc1bdf20104905aff56f9eca6f32933ab8139eccfcf8c0397b164ac4d`.
The first policy-load success appears before systemd's initrd startup; module
BTF failures follow at approximately 10 and 22 seconds of guest uptime.

## Actual construction and checks

The retained command, executed in the SSD build container through the existing
`agent-heavy` admission wrapper and a visible tmux pane, was:

```sh
python3 -u /work/r7-same-build-media-1248-20261129-01/repack.py
```

The retained [repack.py](repack.py) is byte-identical to that executed entry point.
Its paths bind this specific diagnostic and it refuses an existing output image.
It is a historical, reproducible construction entry rather than a new general
rootfs framework.

The construction copied the sealed 4 GiB ext4 image into a new file and installed
all 84 signed modules from
`/work/r7-psci-domains-1248-20261129-01/modules/lib/modules/6.12.114-tb371fc-research7-rpmh-clock`.
The initrd retained its original 24-module supplier/dependency set and received
the corresponding new module bytes. Both module indexes were regenerated with
the target Fedora `depmod`.

The readback covered all 107 replaced ext4 files, including their contents,
SELinux extended attributes and modes. The new kernel Image, config, System.map,
BTF and Module.symvers were recorded in the copied root; its runtime metadata
explicitly identifies the development profile. The original root image's
fingerprint remained unchanged, and `e2fsck -f -n` returned zero.

The initrd comparison checked every archive entry. All 24 included module
payloads changed to the new signed bytes, with corresponding index updates.
Non-module entries, the early cpio prefix and the previously tested optional-audit
early-init helper stayed unchanged. The same-build ABI check passed for all
84 modules; the kernel build's signature verification also covers all 84.

## Outputs

| Input | Bytes | SHA256 |
| --- | ---: | --- |
| PSCI kernel Image | 41,103,368 | `b3afbda5791c34553cb9ccd94a6e4df72cc3edf703d55d1dadcd8b7e5ae69a86` |
| New initrd | 32,434,014 | `eb656b6cfc18ee9588b09c5bcf1d12b422b0aacf41bdb0df1b6c35a10b2a5873` |
| New ext4 root | 4,294,967,296 | `8d77c15e3a932477943f69eedf9e2e4e33a8ac7e990df910f054b55a500792c2` |

The media paths are
`/work/r7-same-build-media-1248-20261129-01/initramfs-r7-psci-same-build.img`
and
`/work/r7-same-build-media-1248-20261129-01/fedora45-r7-psci-same-build.ext4`.
[The result summary](result-summary.json) binds the full retained result and
entry point and records all construction command exit codes.

These inputs are consumed through the existing `launch_second_stage.run_prepared`
paused-layout checks, with a fresh root disk snapshot. No physical tablet was
booted or written. The media result records construction and readback, not a
successful real-root boot: the first combined-QEMU attempt stopped at a separate
AMBA peripheral-ID abort before init. Later boot observations must remain separate.

## Relationship to the optional build profile

`build_rpmh_candidate.py --cpu-power-domains` defines a fresh construction
profile and still generates a new signing certificate. The actual kernel used
here was the separately recorded incremental diagnostic that retained the
established certificate. The optional profile leaves the historical resolved
config bytes unchanged by default. The old frozen runtime qualification has
not been extended to these new development inputs.

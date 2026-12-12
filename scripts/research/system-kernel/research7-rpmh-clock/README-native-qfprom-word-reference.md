# Explicit native QFPROM word reference input

This is an optional **software-reference experiment** for the existing native
MSM28 path. It uses the unchanged QFPROM model in QEMU commit
`4409e9e210450043bd01065cbf1c2e7ce7e553c3`.
The default remains off. No value is inferred from a model read, a successful
probe, a device-tree layout, or a missing input.

## Input and evidence boundary

The only accepted CLI input, on both the separate build and run, is:

```text
--native-qfprom-word-reference 0x40000000
```

The Python API keyword is `native_qfprom_word_reference=None`.
A selected value must be a string exactly equal to `0x40000000`.
Short values, uppercase spellings, whitespace, integers, booleans, and other
complete words are rejected. Selection requires the CPUFreq profile and
explicit native MDSS, with that path's existing QCE/BWMON, USB, UFS, synthetic
USB input, and MSM28 requirements. Other profiles do not inherit the input.

The old named-cell observation recorded a decoded speedbin of 2. It did **not**
capture a complete raw speed byte or the corrected 32-bit word. Fixed Linux
6.12.114 maps the cell at offset 0x19b with DT `bits=<5 3>` (offset 5, width 3) to an aligned read at
0x784198 followed by extraction of bits 31:29. The new selection describes:

| Field | Value and meaning |
| --- | --- |
| Complete software input | `0x40000000` |
| Constraint from the decoded named cell and fixed source mapping | mask `0xe0000000`, masked value `0x40000000` |
| Unobserved physical bits | mask `0x1fffffff` |
| Explicit synthetic zero bits | mask `0x1fffffff` |
| Named-cell decoded value | 2 |
| Full physical word, calibration, GPU and physical qualification | false |

The low 29 bits are experimental zero, not measured, reserved-safe, or
calibrated. The consumer does not generate or pad a word from the decoded bin.
The caller must provide the complete literal. A650's source table maps fuse
value 2 to supported-hardware bit 3; that mapping alone does not establish
working GPU clocks, GMU, firmware, memory translation, or command execution.

The source basis is fixed:
[SM8250 QFPROM cell and GPU consumer](https://github.com/gregkh/linux/blob/85d82e0d7c2dfd3e75d34f35b7ebbf41f45c9c4e/arch/arm64/boot/dts/qcom/sm8250.dtsi),
[QFPROM word alignment and readl](https://github.com/gregkh/linux/blob/85d82e0d7c2dfd3e75d34f35b7ebbf41f45c9c4e/drivers/nvmem/qfprom.c),
[NVMEM bit extraction and little-endian result](https://github.com/gregkh/linux/blob/85d82e0d7c2dfd3e75d34f35b7ebbf41f45c9c4e/drivers/nvmem/core.c),
and [A650.2 speedbin table](https://github.com/gregkh/linux/blob/85d82e0d7c2dfd3e75d34f35b7ebbf41f45c9c4e/drivers/gpu/drm/msm/adreno/a6xx_catalog.c).

## Selection, launch, and retention

`native_qfprom_word_configuration` constructs the finite selection.
`bind_native_qfprom_word` requires the same typed record on build
and run. Its schema is `tb371fc-native-qfprom-word-reference-v1`.
The build stores `native_qfprom_word_reference`; this is a fixed
source-identity **declaration**. Build has no QEMU-source argument and does not
claim to read the model files.

The run uses its existing required QEMU-source directory. Before launch, it
checks the exact four identities below using the existing bounded regular,
no-follow snapshot routine, retaining current file metadata. It records actual
identities under `native_qfprom_word_reference_sources` in both
launch and run JSON. The final retention path rechecks the same named files,
content, and inode observations and stores:

```json
{"native_qfprom_word_reference_retention":{"verified":true,"source_count":4}}
```

That JSON is a format example, not an executed receipt. Failure instead records
`verified:false` with a bounded error. The final check also runs
when the unchanged legacy or strict L3 validator rejects the guest. It preserves
the original rejection. A new final-retention failure cannot convert a failed
guest into a pass, and prevents an otherwise successful return from being
accepted.

All four files are pinned to QEMU 4409:

| Path | Bytes | SHA-256 |
| --- | ---: | --- |
| `hw/misc/qcom-sm8250-qfprom-gpu.c` | 14206 | `b8f73818274494fb5cd095494cbcc62ec69019fdfb5480f8d5565b7415985bfc` |
| `include/hw/misc/qcom-sm8250-qfprom-gpu.h` | 667 | `e504ecec5d8bfec64baa2985e68a7e65947f6547795a6e22376b053906767620` |
| `tb371fc/docs/qfprom-gpu-physical-observation-20261129.json` | 2049 | `fd6a36c4777cfd04da04ac01c279134854b20a2ddc9d5921690a3dad2054648a` |
| `tb371fc/docs/qfprom-gpu-mainline-word-reference-policy.json` | 2989 | `7aede0d7ee51979955c975313d8ab6c677b9a81cd727b4e0a006ecd06cd97367` |

Only two machine parameters are appended when selected:
`qfprom-gpu-enabled=on` and
`qfprom-gpu-speed-bin-word=0x40000000`.
The consumer never adds legacy byte or slope inputs. The model still accepts
only a little-endian four-byte read at 0x784198; it rejects other access forms
and writes. This input adds no file descriptor, QMP channel, guest code, DT
edit, module, firmware, or kernel configuration.

Without the selector, the old command and old records acquire no QFPROM key
or additional source reads. The original 184-record and strict CPU/L3
conditions, 600-second deadline, seven-descriptor launch, full DT and whole
64 MiB UFS checks remain in force. A selected source record describes inputs;
it does not assert that QFPROM was read or that GPU initialization completed.

## Historical policy and compatibility

The original word-policy JSON remains unchanged, including
`status=draft_for_review_not_a_native_run_selection` and
`native_value_selected=false`. This new opt-in records a separate,
explicit experiment. It does not reinterpret that old document as an approval
or silently satisfy all of its historical acceptance clauses.

There is historical old-binary comparison evidence:
[the fixed word-component projection](https://github.com/cyjin-yl/qemu-tb371fc/blob/4409e9e210450043bd01065cbf1c2e7ce7e553c3/tb371fc/evidence/qfprom-mainline-word/word-component.json)
is 7716 bytes, SHA-256
`c8fd0bd43b216e7fec7ac552e76835b846e2e50ca8d5dd140ed2ca604aaa8d24`,
and records two genuine-old comparisons for historical binaries. It does not
constitute a new round trip with this experiment's exact ELF.

The new selection keeps
`word_mode_migration_or_snapshots_supported=false` and
`actual_pre_word_compatibility_qualified=false`.
The current word implementation blocks migration and snapshots. This path
performs a cold launch only; it neither supplies an incoming stream nor invokes
savevm/loadvm. The historical byte/slope policy and ABI are untouched.

## Authored regression coverage

The independent `test_native_qfprom_word_reference.py` suite covers
the literal and profile admission, exact build/run record matching, unchanged
default command, the two explicit machine properties, real source-file
snapshot/retention rejection, and build/run failure bookkeeping on owned
fixtures. Compilation, DT decoding, and subprocess execution are simulated
only where the fixture says so; the new selector, payload binding, source
snapshot, retention and existing finite protocol parsers are exercised.

These are authored host tests until a normal source workflow executes them.
They do not provide a native guest, physical fuse, calibration, GPU, CMS, or
migration qualification. Existing test methods are not replaced.

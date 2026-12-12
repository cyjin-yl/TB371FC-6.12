# Standalone native QCE AF_ALG probe

## Status and scope

This standalone probe is reserved for a later, separately validated full-DT
native guest run. The source workflow now compiles its C source with the existing
cross compiler, checks its static AArch64 ELF entry point, and runs the 13 ordinary
parser fixtures normally and with Python optimization. Actual results belong to
the corresponding normal CI run; these commands do not execute the probe or a guest.
The old PID1, USB plan, bundle cohort, DT, boot arguments, QEMU command and existing
runtime acceptance conditions remain unchanged.

The probe requires a preloaded, live qcrypto module from the separately
authenticated hash-only QCE bundle (hash22 or its explicit BWMON23 successor). It does not load a module, select a different
algorithm when a bind fails, modify ICC state, or force a device probe. Module
file/signature provenance, the exact kernel/config, QEMU identity, and original
full DT remain the caller's existing input/launch obligations.

The three userspace cases are:

| Case | Exact AF_ALG driver name | Key | Message | Expected SHA256/HMAC digest |
| --- | --- | --- | --- | --- |
| SHA256 abc | sha256-qce | none | abc, 3 bytes | ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad |
| RFC 4231 case 2 | hmac-sha256-qce | Jefe, 4 bytes | what do ya want for nothing?, 28 bytes | 5bdcc146bf60754e6a042426089575c75a003f089d2739839dec58b964ec3843 |
| RFC 4231 case 6 | hmac-sha256-qce | 131 bytes of aa | Test Using Larger Than Block-Size Key - Hash Key First, 54 bytes | 60e431591ee0b67f0d8a26aacbf5b77f8e0bc6213728c5140546040f0ee37f54 |

These fixed public vectors contain no private key material. The Python reader
uses independent hashlib/HMAC results as well as the complete public digest
literals. The parser does not execute AF_ALG or the C program.

## Why these binds and requests reach the fixed driver

All Linux sources in this document are fixed to v6.12.114 commit
[85d82e0d7c2dfd3e75d34f35b7ebbf41f45c9c4e](https://github.com/gregkh/linux/tree/85d82e0d7c2dfd3e75d34f35b7ebbf41f45c9c4e).

- [crypto/api.c](https://github.com/gregkh/linux/blob/85d82e0d7c2dfd3e75d34f35b7ebbf41f45c9c4e/crypto/api.c)
  matches cra_driver_name exactly before accepting a priority-selected generic
  algorithm. The probe supplies sha256-qce or hmac-sha256-qce, not sha256 or a
  generic software name.
- [crypto/af_alg.c](https://github.com/gregkh/linux/blob/85d82e0d7c2dfd3e75d34f35b7ebbf41f45c9c4e/crypto/af_alg.c)
  accepts CRYPTO_ALG_KERN_DRIVER_ONLY in salg_feat/salg_mask and passes the name
  and flags to the hash type. Both values are explicitly 0x1000 here. This flag
  is an algorithm-selection property, not an independent hardware measurement.
- [crypto/algif_hash.c](https://github.com/gregkh/linux/blob/85d82e0d7c2dfd3e75d34f35b7ebbf41f45c9c4e/crypto/algif_hash.c)
  uses crypto_alloc_ahash in hash_bind. A completely extracted first message
  with no MSG_MORE uses crypto_ahash_digest and waits for its completion.
  Each probe message is in one 4096-byte-aligned buffer and is at most 54 bytes.
  Exactly one sendto with flags=0 is attempted; a partial send is a failure,
  never retried as a second request.
- [drivers/crypto/qce/sha.c](https://github.com/gregkh/linux/blob/85d82e0d7c2dfd3e75d34f35b7ebbf41f45c9c4e/drivers/crypto/qce/sha.c)
  registers exactly sha256-qce and hmac-sha256-qce for the ahash table.
  Nonempty qce_ahash_digest sets first_blk and last_blk and enqueues actual work.
  HMAC setkey with a key longer than 64 bytes allocates sha256-qce, submits that
  digest, and waits before retaining the normalized key. Thus the 131-byte
  setkey is a separately important blocking stage.
- [drivers/crypto/qce/common.c](https://github.com/gregkh/linux/blob/85d82e0d7c2dfd3e75d34f35b7ebbf41f45c9c4e/drivers/crypto/qce/common.c)
  and [dma.c](https://github.com/gregkh/linux/blob/85d82e0d7c2dfd3e75d34f35b7ebbf41f45c9c4e/drivers/crypto/qce/dma.c)
  remain the native programming and DMA paths. No register sequence is
  reproduced or emulated by this userspace probe.

The long-key source path requires a SHA normalization request in addition to the
three user vectors. The probe's user-space result does not prove how many
descriptor or IRQ transactions occurred. Their number and association must be
established from the same-run QEMU trace separately.

## Module and device identity observations

Before opening an AF_ALG socket, the owned worker requires:

1. /sys/module/qcrypto/initstate is exactly live plus LF.
2. /sys/bus/platform/devices/1dfa000.crypto resolves to that device under
   /sys/devices, and its resolved driver is /sys/bus/platform/drivers/qcrypto.
3. The driver's module link resolves to /sys/module/qcrypto.
4. The device's OF link resolves to
   /sys/firmware/devicetree/base/soc@0/crypto@1dfa000; compatible bytes exactly
   retain qcom,sm8250-qce, qcom,sm8150-qce, qcom,qce with NUL separators.
5. One bounded /proc/crypto snapshot contains exactly one entry for each exact
   driver, with the expected generic name, module qcrypto, type ahash, async yes,
   block size 64, and digest size 32.

The parser source is
[crypto/proc.c](https://github.com/gregkh/linux/blob/85d82e0d7c2dfd3e75d34f35b7ebbf41f45c9c4e/crypto/proc.c)
and the ahash field writer is
[crypto/ahash.c](https://github.com/gregkh/linux/blob/85d82e0d7c2dfd3e75d34f35b7ebbf41f45c9c4e/crypto/ahash.c).
The probe deliberately does not interpret proc's selftest label as evidence that
disabled algorithm selftests ran. Registration and these identity checks alone
cannot satisfy any of the three digest cases.

The two AF_ALG sockets for each case are new. HMAC sets ALG_SET_KEY on the
transform socket before accept. The accepted operation socket gets one complete
send and one 32-byte receive. Both sockets must close successfully. No timeout
option, software fallback, empty-message request, continuation, or selftest
request is used.

## Atomic records and actual process outcome

The C marker is TB371FC_QCE_NATIVE_HASH_V1. Each record uses one complete
/dev/kmsg write, shorter than 768 bytes. A partial/failed log write exits with
code 2 and cannot produce a valid complete report. If initial /dev/kmsg open
fails, one failure record is attempted on stderr; this is not a success path.

One process is created with AArch64 clone's fork semantics: SIGCHLD, a copied
address space, no shared VM or substitute stack. The worker performs the
identity checks and vectors. The parent emits the actual wait4 child PID,
raw wait status, exited/code/signal interpretation, and EINTR retry count
after the child has been waited and reaped.

The complete successful record inventory is 61:

- start, worker identity, identity phase, module, and two algorithm records;
- three case records, 23 syscall begin/end pairs, and three full digest records;
- worker_end, actual process wait result, and parent end declaration.

The Python reader requires the exact sequence, driver names, key/message sizes,
selection flags, complete return values, zero success errno, all 32 digest
bytes, and actual successful wait4 status for the same worker PID. It rejects
extra or repeated invocations, unexpected fields, malformed numbers, split
records, bad prefixes, missing rows, and partial digests.

Syscall begin/end records preserve actual rc/errno. elapsed_ns brackets both
the begin-record write and the actual syscall; it is not a hardware latency
measurement. A semantic identity mismatch has rc=0/errno=0 plus its specific
failure stage, not an invented kernel errno. A begin record with no matching
end remains an incomplete observation.

The worker's wait4 result is separate from the parent's end marker:
parent_process_exit_observed remains false. The later outer caller must still
observe the probe parent's actual process termination and the surrounding guest.

## Timeout boundary

The probe and parser require the unchanged outer QEMU 600-second ceiling.
They do not install signal timers, claim a local hard deadline, or rely on
SO_RCVTIMEO. The fixed AF_ALG hash path calls crypto_wait_req; a missing native
completion can leave the task waiting inside the kernel. A successful signal
installation or socket timeout would not establish that this wait is bounded.

The setkey stage for the long key can itself wait for a native SHA completion.
Every potentially blocking AF_ALG syscall is announced before entry, so an
outer timeout can identify the last observed phase without inventing a return
value or errno. Neither the parser nor this candidate changes the outer timeout.

## Source and ordinary verification entry points

New files in scripts/research/system-kernel/research7-rpmh-clock:

- qce_native_hash_probe.c: freestanding AArch64 source; no libc, module load,
  MMIO, QEMU launch, or default PID1 integration.
- qce_native_hash_probe.py: bounded serial reader, independent vector oracle,
  strict ordered parser, and final serial reread.
- test_qce_native_hash_probe.py: 13 authored ordinary parser/file fixtures;
  no C execution, AF_ALG socket, module, native request, or guest qualification.
- README-qce-native-hash-probe.md: this contract.

The normal source workflow uses the existing cloud cross compiler and the
project's current freestanding flags for the compile and ordinary test commands:

~~~sh
aarch64-linux-gnu-gcc -Os -std=c11 -Wall -Wextra -Werror \
  -ffreestanding -fno-builtin -fno-stack-protector -fno-pie \
  -nostdlib -static -no-pie -Wl,--build-id=none -Wl,-e,_start \
  qce_native_hash_probe.c -o qce-native-hash-probe

python3 -B test_qce_native_hash_probe.py -v
python3 -B -O test_qce_native_hash_probe.py -v

python3 -B qce_native_hash_probe.py \
  --serial retained-serial.log --output qce-probe-review.json
~~~

The compile and ordinary test commands are wired into source CI; their actual
success must be read from that run. The serial-review command still requires a
separately retained native run. The parser will not overwrite an existing output
or follow a serial symlink. It reads at
most 1 MiB of original serial, at most 128 marker records, at most 1024 bytes per
selected line, and emits at most 256 KiB of JSON. A second complete serial read
must match before any successful report is published.

The review schema is tb371fc-qce-native-hash-probe-review-v1. Even if
userspace_vectors_completed and worker_reaped_success become true, all of these
remain false in this parser:

- physical_hardware_tested
- full_dt_qualified
- qemu_dma_trace_verified
- qemu_irq_delivery_verified
- signed_module_bytes_independently_verified
- parent_process_exit_observed
- external_manifest_linked
- local_deadline_enforced

A future runtime integration must authenticate the new executable and original
signed hash-cohort inputs, bind these records to the same full serial snapshot and
actual parent/guest exit, and separately prove the native QCE/BAM/SMMU/IRQ path
from same-run trace. QN01 admission or old QS01/QH01 QTest results cannot replace
that evidence. The strict CPUFreq/L3 and remaining dependency gates stay intact.

## Fixed source identities

| Source at Linux 85d82e | Bytes | SHA256 |
| --- | ---: | --- |
| include/uapi/linux/if_alg.h | 1601 | 804e002172a453d2479563e1a51aa02b585405562531cf2868efe23a46e8c958 |
| include/uapi/asm-generic/unistd.h | 31240 | aec51e459e2b113bcf8e16c99be09d5384fe3f4fa4a16100dfe0e71dbc0e172a |
| include/linux/socket.h | 15892 | 5b1ccd2da913fc10771555e048d13c39eb80b6a78cba0b470758eea83d66c9dd |
| crypto/api.c | 16953 | bd41c6c13db9cc5034d06f083ca338c4063aa1b839425d8861cc6b0494aa1326 |
| crypto/af_alg.c | 28378 | fd2e8ea29c00070d159a02e16bfc81053c374123b709b8041d0facb2f57032b0 |
| crypto/algif_hash.c | 9847 | 23b1d14a7ab6d012769c2fe547c9e8289db49298fcad3ffa957fdd6e03c3360d |
| crypto/proc.c | 2710 | 058dac0eaec7bf45d8a4899dc2d48e306ce35351e75a736ffd5453069f47d0a1 |
| crypto/ahash.c | 17344 | 9f7020a55b29b67fbc3129574eb783108f0ed1788e5960e5a1e10858f0b8a97e |
| drivers/crypto/qce/core.c | 7033 | 52c8e2822fc43945894009ff68ae65455cf8f9933d9bfe673bc8c929c056b7b2 |
| drivers/crypto/qce/sha.c | 13995 | 79eb37d0a9ceccbf3a2a8a91158409a82975a6b6ce72dad1e6bc5460c9ebd7ae |
| arch/arm64/boot/dts/qcom/sm8250.dtsi | 177179 | e3d1dedd45c0c84b84ae11e5b46038f148199d2ec218808c676688a95158d3af |

The HMAC public vectors are [RFC 4231 section 4](https://www.rfc-editor.org/rfc/rfc4231#section-4).

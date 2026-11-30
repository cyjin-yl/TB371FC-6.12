# Two bounded bootstrap dependency recipes — unexecuted preparation

These sources implement the exact current-C1 tool read and the independent fixed public RPM/header qualification. They are **not executed** by this preparation, and do not call any media, exporter or guest entrypoint.

## Sources and entry interface

| Source | Bytes | SHA-256 |
| --- | ---: | --- |
| qualify_tools.py | 13088 | 6a0cb34d364b578b492a3d1af99e4a6ab3a021bb3643ba59cbb6e4540ac3cd05 |
| qualify_headers.py | 19661 | ef5d35f0b9a0659946bd5b0262b63b5f77fb1da1771e95c41f5f6d9584e11219 |
| qualify-bootstrap-dependencies-host.py | 14754 | 6bda9719139bcf90f36dad3161f969f2d46944a9445a56b9d19fc8ef799ced2e |

After independent review, the root operator may choose **one** job using the host script:

```
python3 /home/ezra/tmp/tb371fc-publish-91bf/hwen-bootstrap-dependencies-preparation01/qualify-bootstrap-dependencies-host.py --job tools --recipe-sha256 6bda9719139bcf90f36dad3161f969f2d46944a9445a56b9d19fc8ef799ced2e
```

The separate header command substitutes `--job headers`; it is not chained automatically to tools. Both require an absent exact host output directory. The control script reads/hash-pins the selected full worker before building a small remote bootstrap which independently hashes the transported bytes before execution. Direct standalone worker execution lacks that transport identity and fails before work.

Tools host output is `ROOT/hwen-bootstrap-tools-qualification01`; headers host output is `ROOT/hwen-bootstrap-headers-qualification01`. Only the future headers job writes inside C1, exclusively to `/build-hwen-91bf/hwen-control-recovery-01/hwen-bootstrap-headers-01`. The tools worker returns evidence on stdout and creates no C1 files.

## Fixed instance and reads

Both jobs use full C1 ID `c1b39497c162b3d43f2dad1f85ccc8627f88f91df7a4d76def482143178176d9`, exact name/PID2043602/start/ec92, explicit cwd `/`, and actual before/after inspect of the seven allowed fields. No alternate container or old C1 /work path is selected.

Tools reads only four initial public executable paths: cross GCC, QEMU user, readelf and dpkg-query. It follows at most16 literal symlink targets under the explicit /usr/bin or /usr/libexec/qemu-binfmt prefixes, records full9stat and hashes ordinary root-owned payloads. Unexpected targets stop admission. GCC and QEMU user must match the existing exact hashes. Installed-tool hardlink counts are recorded, not falsely assumed to be1.

Exactly three commands run: dpkg-query for the three named versions/status rows, GCC --version, GCC -dumpmachine. Clean child environment contains only PATH/LC_ALL/TZ. No source is compiled; neither QEMU user nor readelf is executed. Installed package database versions are not described as verification of every package payload or signed .deb.

## Header RPM scope

The header job reads only the fixed HTTPS Fedora RPM (128120B/60383ef4...), without ambient proxy credentials or redirects, and verifies its full bytes before decoding. No RPM script, package manager or install is called.

The RPM header parser admits the exact known gzip/xz/zstd payload forms. Python decompression has a4MiB output ceiling; zstd, if required, is one actual bounded direct child with its current tool identity before/after. No unselected RPM member is written. Exactly seven ordinary, unique, singlelink SELinux headers must have their individually fixed length/hash, totaling65850B. The fresh result contains current RPM/header metadata before and after and never claims an RPM GPG-signature verification. The public source reference is build_early_init.py10877B/5ed18306782a44b20c6bf022976c6dc029b0829ec5a72352575ae35440fb493d at the fixed public Git ref in scope.json.

## Bounds and lifecycle

Tools:180s worker,300s remote client,420s host. Headers:90s worker,210s remote client,330s host. These host margins explicitly accommodate previously observed Docker startup delay; they do not extend a worker's deadline. Each version/package query is30s; optional zstd is15s. Tools read cap32MiB/file and64MiB total across both identity passes. Query text is64KiB per stream; decompressed RPM is4MiB; tools/header terminal receipts are1MiB/256KiB.

Seven host supervision helpers are AST-identical to the reviewed8acb ancestor controller. New worker subprocesses have nonblocking bounded stdin/stdout/stderr, an owned pidfd, bounded waits, TERM10/KILL1 only for their unreaped own child, actual wait/ECHILD proof, and honest failure if reaping is not established. No unrelated PID or process group is signaled. The host preserves the failed worker's existing log even if its exit is nonzero, instead of dropping failure evidence.

On every newly introduced failure-formatting path the worker disarms its working alarm before formatting the exception. This directly avoids the double-exception loss observed in the separate original v5 attempt. The original v5 source is unchanged.

Header success is written to a private draft, followed by the final pending-signal/deadline decision and one atomic canonical replacement. A corrective failure draft is used if cancellation arrived before the seal. Publication failure leaves the original incomplete receipt and returns nonzero; CLI success requires actual publication. Tools uses an in-memory terminal seal and host preservation. No runtime tests or selfcheck children were run for this preparation; static syntax/AST results are in preparation-result.json.

## Current exclusions and remaining gates

D1 PRoot and host-library recovery are deferred, separately scoped reads, not part of either executable job. No rootfs transfer, old initrd/TZ, signing private key, bootstrap build, policy build, new filesystem, media export or VM is accessed. A tool/header PASS would only qualify those inputs, not a compiled ELF or media success.

scope.json contains the exact minimum dependencies and proof boundaries. Root retains authority for a single future launch after review.

## Addendum to the prior media-v3 plan

The prior report's source-reconstruction scope described the transformation step as in-memory/no file write. That step was followed by exclusive saving of the three public C review copies; their separate source-reconstruction result f3c07769... records those actual files. No compilation occurred.

The original v5 canonical attempt subsequently **failed** at its1800s working deadline and then lost its worker JSON because SIGALRM interrupted traceback formatting. Its original host8445B/d92686d2... and worker log1670B/a29cb07e... are preserved in ROOT/hwen-fedora-ancestor-qualification01-actual-evidence, with review7401B/8ded74b2.... No remote tar PID/starttime or tar reap receipt was emitted. The old planning document remains an immutable snapshot, not a successful ancestor qualification. Neither recipe here retries or resumes that canonical task.

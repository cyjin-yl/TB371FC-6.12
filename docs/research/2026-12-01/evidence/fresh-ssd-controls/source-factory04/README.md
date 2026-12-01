# Source factory04: preserve historical archive extraction

## Observed failure

The actual source01 reconstruction reached the complete baseline inventory
check, then failed because its JSON had 17407166 bytes and SHA256
`cdcd011435564c4cb8a1184377b9be7cdda7b7b2fbda7c343934debf74573efe`.
The required baseline remains 17407164 bytes and
`e53f5933bb470b3388da103dd3e4af25ed50d0389425dcda4c7f12e27e3dea31`.

The complete inventory comparison had identical path sets and exactly one
different row: `tools/testing/selftests/powerpc/primitives/asm/asm-compat.h`.
GNU tar preserved the link target
`../.././../../../../arch/powerpc/include/asm/asm-compat.h`; the historical
Python data filter recorded
`../../../../../../arch/powerpc/include/asm/asm-compat.h`.
The extra `./` accounts for the two additional JSON bytes. The failed
source01 tree and receipts remain at their original paths.

## Narrow correction

The extractor now uses the same `tarfile.extractall(filter="data")` semantics
as `scripts/research/build/prepare_kernel.py`. It extracts beneath the new
baseline parent, then renames the newly extracted top-level directory to
`linux`. The producer therefore no longer precreates that final destination.
The extractor rejects existing destinations and verifies the canonical link.

`historical-extraction.diff` contains the complete change. Remaining edits
create explicit second-generation control, work, download and schema names
and bind their changed source identities. The 30 ordered public generation
steps, 34 real command phases, original source pins and resource/ownership
gates remain intact. Source runtime `9bab5d3e…`, outer runtime `77111b8f…`,
owned-tree component `5769e818…` and support `9a030900…` are byte unchanged.
Original public provision, tools and patch receipts remain at their recorded
paths.

## Actual result

An independent diagnostic reconstruction first completed all 30 steps in
198.608 seconds and restored both original inventory identities.

The formal source02 producer then ran from 07:29:07 to 07:33:09 UTC on
2026-12-01. All 30 steps and 34 child commands succeeded; every child command
was actually reaped. The producer elapsed 241.767 seconds, and its bounded
outer elapsed 252.875 seconds. The outer reported actual exit 0, wait/reap,
ECHILD and a closed owned process tree.

| Actual output | Identity |
| --- | --- |
| Baseline inventory | 17407164 bytes / `e53f5933bb470b3388da103dd3e4af25ed50d0389425dcda4c7f12e27e3dea31` |
| Candidate inventory | 17407395 bytes / `7a6c83e1e86291a0377a0cf6d5d9725a97fa0221d4c96c957bb4d6c8a50a6105` |
| Source02 producer receipt | 110467 bytes / `86edaab5519c1844cf6aeed8ccd58623844a830cf1f778562c4cf366d4d33646` |
| Source02 outer receipt | 59580 bytes / `28af9b4a94216594b49f5b9832c6d0a3fca089372d4b79089b959d0101a2fad5` |

The candidate adds only the HWEN test DTS and changes only the KTZ8866 driver
and its Kconfig entry. The retained baseline was fully re-inventoried after
the candidate changes. Source01 failure, diagnostic success, formal source02
success and kernel02 binding have separate original receipts under
`../source02-kernel02-actual/`.

The source02 work is `/build-hwen-ssd-91bf/source-reconstruction02-1c9330`;
source roots are the corresponding
`reconstructed-baseline02-1c9330/linux` and
`reconstructed-hwen02-1c9330/linux`. Host inspection before and after source02
confirmed the same new C2 container ID, PID, start time, immutable image,
single SSD bind and memory policy.

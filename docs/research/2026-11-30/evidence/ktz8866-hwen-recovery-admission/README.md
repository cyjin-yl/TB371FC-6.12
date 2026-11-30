# HWEN recovery admission evidence

This packet preserves the exact sources and raw receipts for the completed compiler-only admission and twelve recovery metadata test groups. See [the report](../../ktz8866-hwen-recovery-admission.md) for the result, scope and remaining gates.

- compiler-revision02: the tested add-only producer, unchanged unbound outer, exact source diff, static review and preparation evidence.
- compiler-original-unexecuted: the first compiler audit preparation, preserved as unexecuted.
- compiler-corrected: the reviewed read-only integer-fd correction, both source diffs and preparation evidence.
- compiler-actual: original body result/stdout, parent and host receipts, host/capture source, and root raw review.
- metadata-preparation: exact twelve-group test and one-child harness, preparation records and root static review.
- metadata-actual: original body result/stdout, parent and host receipts, host/capture source, and root raw review.
- compiler-evidence-copy: the exact seven-file public-copy operation and original evidence.

The body result and log intentionally have identical bytes for each successful test. Keeping both preserves the original output roles. Full current stat descriptors are retained as Python-generated JSON integers. Immutable raw diff files retain original whitespace.

The manifest contains exact host source identities and exact publication payload identities. The proposal and preparation receipt are control artifacts outside this committed packet; the manifest does not contain a recursive hash of itself.

Neither the synthetic 13-phase/84-module fixture nor the fake baseline/live adapter is actual kernel, signature, ABI, baseline, media or guest qualification. The independent compiler-only body performed real evidence reads and live metadata checks. It did not run a compiler, perform a new source-tree inventory, or install a production closure.

All formal production gates remain unbound in this snapshot. Original failed runs and earlier prepared sources are preserved. This is a documentation/evidence addition on top of 50b762e81282e8de50a8de94c077d6960a36f590.

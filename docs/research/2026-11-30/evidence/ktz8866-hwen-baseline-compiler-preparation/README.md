# Baseline recovery and compiler probe evidence

This directory accompanies [the technical report](../../ktz8866-hwen-baseline-recovery-compiler.md).

The evidence states are kept explicit:

- **Baseline recovery:** frozen preparation, reviewed plan and immutable launch request; no completed producer/outer qualification is included.
- **Public historical inputs:** six actual byte copies, then 42 available origins in a closed 43-origin audit; the old public certificate remains explicitly unavailable.
- **Construction-file coverage:** failed attempt 01 remains failed; attempt 02 completes the precise remainder, covering 3,165 selected ordinary Makefile/Kbuild files under the pinned configuration.
- **Compiler resource probe:** five actual successful queries, original outputs, actual child/process/FD cleanup and finite read-only scopes; the new compiler validator is not runtime-qualified by this package.

The prerequisite is the published FD/control recovery increment at commit [67444e6e13c4ae0790b9395265c4dfed35714b9f](https://github.com/cyjin-yl/TB371FC-6.12/blob/67444e6e13c4ae0790b9395265c4dfed35714b9f/docs/research/2026-11-30/evidence/ktz8866-hwen-fd-recovery/manifest.json). This directory does not duplicate those 60 files.

## File groups

| Group | Contents |
| --- | --- |
| baseline/ | Exact producer, outer and host sources; original preparation README, plan, AST proof and receipt; two derivation diffs; root static review; immutable launch |
| public-inputs/ | Actual copy/audit worker and host sources, original C1 and host receipts, and the bounded receipt-capture provenance |
| userprogs/ | Original partial attempt 01, difference attempt 02, both host sources, source review and two exact primary build files |
| compiler/ | Exact probe and host sources; plan and source preparation receipt; actual host receipt and agent review |
| compiler/actual/ | Original terminal result and all ten stdout/stderr files |
| manifest.json | Exact proposed path/byte/SHA closure, original host paths and nine-field metadata, preservation and scope declarations |

The manifest covers every proposed file except itself. Each raw file has an original path, observed source metadata and byte identity. Packaging-time host metadata never replace the original container metadata inside preserved receipts.

Preparation receipts describe the moment their sources were frozen. The original baseline prepared-unexecuted and tests_executed=false flags are unchanged. The report distinguishes them from the later launch request and actual completed compiler probe.

The old sysroot directory has not been restored. Complete selected construction-file coverage is limited to the pinned target/configuration and does not provide a simultaneous full-tree snapshot or a new global final stat for earlier files.

Current tool hashes are new observations; historical records supply version strings, not historical binary hashes. Include queries identify and stat the resource directory without reading include files.

The two original baseline .diff files retain all bytes, including context-line whitespace. The manifest lists explicit line-number exceptions and hashes. No mutable runtime checkpoint or large payload is included.

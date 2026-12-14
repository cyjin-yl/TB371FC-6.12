# Explicit native Venus runtime inputs and observations

This slice connects the reviewed Venus root observer to the Linux consumer
build and run pipeline through an explicit --native-venus switch. It reports
bounded module-operation and sysfs-identity observations. It does not establish
that Venus entered or completed probe, authenticated or executed firmware, or
completed a video session.

The source base is 983e38fd00f4cfa6466b1ede29a5e1f5354cfe9a, tree
f0a992446ef62b70b457fbcd59076bf5c0818e4e. The three source paths are the consumer
Python helper, test_native_venus_runtime.py and this document. Production C,
existing tests, kernel patches, DT sources, QEMU models and workflows are not
edited by these three paths. Ordinary CI and the complete cross-repository
runtime integration are separate steps. This authored candidate has not
executed tests, a compiler, QEMU or a guest.

## Explicit admission

The native_venus API parameter is a strict Boolean, default false. Only build
and run expose its store-true CLI flag. The input-only check-venus-core-bundle
command does not acquire that flag. The existing venus_core_inputs=True
build/run refusal remains; it is not an alias for runtime permission.

The first runtime version requires CPUFreq and the complete native MDSS chain:
QCE/BWMON, USB, UFS, explicit synthetic USB inputs and explicit QCE SMMU SID.
It also requires native_videocc=True, memory-snapshot input selection and
memory extraction. The old printk diagnostic-input mode remains mutually
exclusive. QFPROM remains an independent explicit selection, including its
unchanged fixed source origin and final retention.

Default false adds no Venus fields, source reads or observation. Orphan Venus
build fields reject. Marker presence cannot opt in. Existing USB21/BWMON23/
MSM28 public generators and validator entrypoints retain their profile gates.

Caller compiler arguments containing CONSUMER_NATIVE_VENUS reject, including
define/undefine variants. Build emits exactly one
-DCONSUMER_NATIVE_VENUS=1; the independent extraction-macro gate remains.

## One true N and four separate views

N is derived from the admitted manifest, in the existing 29..64 range. Neither
the historical 32-module cohort nor its five-node root closure is hardcoded
as a generic gate or execution claim.

The real read_cpufreq_bundle(..., venus_core_inputs=True,
l3_icc_memory_snapshot_inputs=True) admission still checks public bytes, ABI,
config/Image IKCONFIG and the declared dependency graphs. Its full summary
remains unchanged as icc_kernel_bundle in every stage. Build never inserts
old base-plan keys into that summary or renames the selection MSM28.

The reviewed root plan filters the union load order by the common Venus root
reachability from both declared graphs. USB/QBW/MDSS predecessor segments,
global slots, direct masks and required masks come from that same selection.
Shared MDT reuse cites its matching original open/load/close receipt.
EEXIST and an unreturned operation are not converted to success.

The same manifest/root plan and actual QCE probe identity generate four files:

| Header | Bound view |
| --- | --- |
| usb-module-plan.h | True-N USB predecessor view |
| native-qce-bwmon-plan.h | True-N QBW view, probe identity and transitive root masks |
| native-mdss-plan.h | True-N MDSS view, separately hashed MSM root view and predecessors |
| native-venus-plan.h | Venus root and shared predecessor plan |

The three base-view SHA values remain distinct. Their configuration schemas
are tb371fc-native-venus-usb-reference-v1,
tb371fc-native-venus-qce-bwmon-v1 and tb371fc-native-venus-mdss-v1.
They retain the software device choices but name the true N and their own
view SHA. They are not disguised as an old plan schema.

Pure plans and compile-header results keep their original source-only false
fields, including runtime_wired=False. Build and runtime facts live in
separate records; an execution stage must not rewrite a pure plan's hash.

## Build and complete package binding

Build admits the full public bundle, compiles the existing standalone QCE
probe, and passes its actual ELF identity to native_venus_compile_headers.
The unchanged complete PID1 C then compiles with the original native chain,
memory extraction, all four retained headers and the new unique macro.

The C remains 167435 bytes, SHA-256
52a23714e157a0664271feed1bbc8fae95212b26b3f0c6ee2581a4f9bfd0e597.
Its observer, census and snapshot transport are unchanged. Actual source
identity is checked before and after compilation, rather than trusted simply
because a new source was first seen.

replace_native_venus_payloads packages all N selected modules, actual init and
actual QCE probe into the authenticated old archive skeleton. Only the checked
runtime slots are requested by the C observer. Packaging every selected file
does not mean every module was loaded.

A small pure append helper contains the original newc append implementation.
Old exact23/exact28 callers keep their checks and construction; no second
serializer was introduced.

check_native_venus_payloads rebuilds the root and all four views, verifies
actual probe/init ELF identities and header bytes, and uses the unchanged
kernel and full-DT predicates. It checks every selected module byte and mode.
It also reads the original archive skeleton, verifies INITRD_SHA, invokes the
same packer and compares the entire uncompressed newc stream. Extra non-module
leaves, including firmware or scripts, and changes to the old skeleton reject.
The set of .ko paths alone would not establish that property.

## Stage records and named-file retention

The same true-N bundle summary is retained as `icc_kernel_bundle`; each
later stage adds only the facts available at that stage.

| Stage | Venus-specific facts |
| --- | --- |
| Prepare, in the separate wrapper integration | Root-only configuration and the admitted root plan; no invented probe, header or init identity |
| Build | Configuration, root plan, compile-header binding, Venus-header identity, actual init identity and actual C-source identity |
| Launch | Those same six build fields and four current named-file captures |
| Run | The launch fields plus the separate finite observation result |

The six build fields are `native_venus_configuration`,
`native_venus_plan`, `native_venus_compile_headers`,
`native_venus_header`, `native_venus_init` and `native_venus_sources`.
The last is a one-file mapping for `mm8013_ktz_consumer_init.c` to its
actual bytes/SHA-256 identity. Build records reject runtime-only captures or
observations. The source-only plan and view objects are not mutated to say
that they executed.

`native_venus_input_capture` has exactly four absolute-path keys: the
checked C source, `native-venus-plan.h`, `init` and `build.json`.
Each entry uses the existing content identity and regular-file stat capture.
The build JSON is parsed with duplicate-key rejection and compared to the
bound build record. These are current named-file retention observations,
not a claim about a closed runtime file descriptor or an atomic filesystem
snapshot.

The original eight QCE/BWMON captures and one MDSS capture remain independent.
The complete public bundle, all four actual headers, probe, init, Image and
archive are checked again before observations can be qualified and in final
retention. QFPROM and VIDEOCC retain their own actual source captures and
final checks. No capture substitutes for the original seven inherited
launch FDs.

## Existing child protocols with explicit same-N admission

Three new thin entrypoints are
`validate_native_venus_usb_log`, `validate_native_venus_qbw_log` and
`validate_native_venus_mdss_log`. Each reconstructs the same-N compile
binding before entering a shared existing protocol body with the appropriate
explicit view, predecessor rows and masks. The existing public USB, QBW and
MDSS entrypoints still perform their original header/profile checks and
retain their original protocol order and failure conditions.

The QCE probe parser is still loaded from its checked real source. UFS keeps
its existing independent receipt path. The new Venus observer does not grant
any of the five existing children a pass. Conversely, those five results do
not establish that the Venus root modules succeeded.

The QEMU command receives no new Venus argument or FD. The generated init
contains the explicitly selected observer. The existing full-DT checks,
184-check prerequisite, strict CPU/L3 validator, 600-second timeout
and 64-MiB serial/trace limits remain unchanged. This slice adds no firmware
file, PAS service, HFI backend or successful readiness constant.

## Normal serial input, failure facts and the selected total gate

Only the bounded serial tuple acquired after QEMU returns zero and the
original pre-observation retention checks pass is a Venus observation input.
Its original bytes and identity are held separately from the mutable failure
observations map. The current named serial file is also captured and checked.

Timeout, nonzero QEMU exit, and retention failure before that normal tuple
leave Venus observation unavailable. A later `finally` read of failure
serial is retained by the original failure path; it cannot fill the missing
Venus tuple. This also keeps memory extraction's existing input boundary.

A strict CPU/L3 rejection can occur after the original normal tuple exists.
Final retention may then preserve the independent Venus diagnostic from
those same bytes. The original strict error stays the primary error. A
separate parse or retention failure is bounded and does not replace it.

The result schema is `tb371fc-native-venus-runtime-observation-v1`:

- `diagnostic_available` means the real bounded parser accepted a complete
  record sequence or an explicitly incomplete prefix.
- `verification_completed` additionally requires a complete protocol,
  current input retention and current serial retention.
- `observation.required_module_receipts_zero` remains the parser's separate
  readiness result. A complete, retained sequence with a negative module
  receipt can have verification completed while this condition is false.
- `passed`, `qualified`, runtime, probe, firmware, PAS9, HFI, physical and
  live-seq0 qualification fields remain false. `probe_errno` remains null.

The selected runtime total gate requires verification completed and all
required module receipts zero, in addition to the original five children,
184 checks and strict CPU/L3 gate. This is a necessary module-loading
condition; it does not prove a Venus probe, firmware boot or video operation.
Negative receipts and incomplete prefixes remain in the independent
diagnostic even when that selected gate fails.

A module-begin record precedes open. Without its matching end, the observer
does not infer that finit_module was called, returned or blocked. Reuse means
a reference to a prior receipt, with success determined separately from exact
definition/dependency checks and all three real operation returns. Sysfs
read errors, transient driver links and module initstate are not probe
return values.

If the original path succeeded but final source, header, archive or serial
retention fails, run.json is written with the failed result before the helper
raises a nonzero outcome. It does not leave a successful guest verdict.

The independent child has a 128-KiB compact-JSON budget. If its nested
observation exceeds that budget, the record explicitly marks omission, retains
the omitted object's identity and makes diagnostic/verification false. It
does not silently truncate a successful report.

## Focused authored tests and limits

The new independent suite has 13 methods. It reuses owned fixture construction
without inheriting old test classes or editing their methods. Its valid
dynamic-N archive cases are N30, N32 and N64 with bounded-depth graphs; these
are authored cases, not predictions or observations of a runtime cohort.

The suite exercises actual public-bundle admission, config/Image IKCONFIG,
declared graphs, same-N header generation, complete newc reconstruction,
fixed-source loading, all three shared protocol bodies, the real memory
decoder and actual named-file/inode retention. It checks false/default
isolation, strict typed selectors, direct macro overrides, old input-only
refusal, distinct view hashes, altered metadata/headers/ELFs, and extra
non-module archive leaves.

The build control-flow case supplies explicit inert ELF compiler outputs;
the compiler is not run. The run control-flow cases supply authored QEMU
returns, serial bytes and a separately mocked global strict verdict. Four
old DT decoders and QEMU source qualification are explicit fixture boundaries.
The new payload checker, child protocol predicates, Venus parser and decoder
are not replaced by successful mocks.

Failure cases cover timeout, nonzero exit, source change after exit zero but
before the normal serial tuple, negative or unreturned module operations,
late source/header/serial changes, and preservation of the original strict
error. The selected total gate is checked independently from retaining the
diagnostic. Actual seven-FD cleanup is asserted after the fixture call.

The tests do not execute modules, a guest, firmware or hardware. They do not
replay installed-tree modinfo/depmod or CMS authentication. The C observer
and its previous host syscall-boundary tests are unchanged. This slice itself
does not establish a new complete AArch64 compile, a native Venus probe,
current runtime completion, or any SCM/HFI component qualification. Those
require their own actual, retained evidence.

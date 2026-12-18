# Explicit L3 ICC diagnostic kernel inputs

This is an input admission option for one fixed observational kernel source
contract. It does not change CPUFreq/L3 expectations, execute a source preflight,
or qualify any kernel diagnostic record.

The consumer's default remains unchanged for existing bundles without a
`diagnostic_profile` key. The default now rejects the presence of that key,
including a recognized value, an unknown value, and JSON null. It never infers
consent from an input manifest.

## Selection

The new option is `--l3-icc-diagnostic-inputs`.

- `check-msm-bundle` accepts it as an explicit input-only selection.
- `build` requires both the CPUFreq profile and `--native-mdss`.
- `run` requires the retained CPUFreq/native-MDSS build and the same explicit
  selection. The original native USB/UFS/QCE/BWMON prerequisites still apply.
- No legacy15, USB21, hash22, BWMON23, or other diagnostic combination is added.

A selected bundle must retain the exact module profile
`usb-qce-hash-bwmon-msm28-v1` and diagnostic marker
`icc-l3-floor-observation-v1`. The selection is a strict boolean at the Python
interfaces. Integer, string, or null substitutes are rejected.

The bundle reader, full declared dependency checks, MSM root plan, and
USB/native/MDSS segmented plans receive the selection explicitly. The option is
not added to the QEMU command, the shared USB command options, or any kernel
argument. It creates no new descriptor, C definition, device-tree change, model
property, or runtime success flag.

## Fixed producer source declarations

The caller supplies the external `bundle.json` digest. The existing reader
checks every declared public payload against that manifest; whole-artifact
pins remain the wrapper's responsibility. For this selected diagnostic
contract, its `producer.files` entries must exactly match these three fixed
source identities and mode `0644`:

| Producer source | Bytes | SHA-256 |
| --- | ---: | --- |
| `scripts/research/build/icc_kernel_bundle.py` | 111785 | `8828e04240bd7707371445579f48b3dfffb2cb11af315e4cc1ad66ba8f1b4411` |
| `scripts/research/build/icc_kernel_bundle.json` | 40118 | `cd14865984358a0bd70034af02407713cf8d20ddc61244bc2457914b3865e499` |
| `mainline-port/backports/linux-6.12/icc-bundle/0007-interconnect-observe-l3-init-floor.patch` | 2992 | `82cf7d35fb4b10159b2a9f08a1555d00c0ebeb663fe168fd5bd4dcfe9b3b125c` |

These declarations describe the producer source reviewed at
`2d2817aa54e974cde22cf0ad48d7d0c42d91054f`.
The integration at `69fa0bae3fe1440a32c9e9bf9f7811e836de5517`
only adds the two producer workflow selections; it does not change these three
source blobs.

The fixed producer first verifies the original 43-operation recipe, appends
only operation 44, requires the exact diagnostic source-check marker, and
checks the operation receipt and retained core.c target before and after the
build. Its full preparation must reproduce the source-only operations and
target inventory. The kernel patch only reports existing ICC values under
the existing lock; it does not change a request, aggregation, synchronized
state, provider result, or MMIO.

The consumer also requires the source-only preflight declaration to contain
exactly `bytes`, `sha256`, and `mode`: a positive integer size at most 16 MiB,
a lowercase 64-digit SHA-256, and a four-digit octal mode. The associated
source inventory digest must be a lowercase SHA-256. Their actual values come
from the authenticated manifest and are included in the finite input summary;
there is no invented receipt size or digest.

## What the public bundle does and does not prove

The public package still has 28 modules, six other public payloads, and
`bundle.json`: 35 leaves. It does not contain the producer's full
`source-only-preflight.json`, its operations list, or prepared kernel source.
Accordingly the consumer:

- checks the known marker and fixed producer source declarations;
- rereads and retains the actual public Image, config, certificate, and all
  module bytes through the existing bundle checks;
- keeps the producer's CMS and modinfo/depmod qualification as authenticated
  producer assertions;
- does not independently replay 44 operations, read the preflight receipt,
  rehash the prepared kernel tree, run CMS, or run modinfo/depmod.

The summary names the fixed producer contract's base count 43, total count 44,
and appended sequence 44. Those are source-contract constants, not a newly
observed operations list. The summary explicitly leaves
`consumer_producer_source_bytes_read`,
`consumer_preflight_receipt_read`,
`consumer_operation_receipts_reverified`,
`consumer_kernel_source_reverified`,
`native_l3_diagnostic_observed`, and
`physical_or_guest_qualification` false.

The actual producer run, artifact, checkout/tree and ZIP pins remain the
responsibility of the wrapper or data reader. This source change supplies no
future artifact pin and does not qualify a not-yet-read diagnostic bundle.

## Build, launch and retention

A selected read adds `l3_icc_diagnostic_inputs` only to its existing
`icc_kernel_bundle` summary. Default summaries and receipts for existing
non-diagnostic inputs retain their old fields.

Both the final build payload check and the runtime payload check reread the
same bundle with the explicit selection and compare the complete summary
with `build.json`. Enabling the option for an ordinary bundle, omitting it
for a diagnostic bundle, or replacing the build's summary is rejected.
The launch and final run records carry the same nested bundle summary.

The original named-file retention checks compare the complete manifest and
all public payload bytes and modes. Existing input captures and compiled
module-plan headers remain in force, including on the strict CPU/L3 failure
path. No child result can turn that whole-profile failure into success.

The 600-second deadline, 64 MiB observation limit, original full device tree,
seven-descriptor native flow, exact module loading plans and derived L3
request predicates remain unchanged. Presence of the new input selection
does not prove that kernel diagnostic records are present, paired, or within
their own finite budget.

## Ordinary host verification

The accompanying test file uses authored public-format bundle fixtures.
Its ELF/signature-looking bytes and source declarations are synthetic, and
are never represented as genuine CMS, compiled kernels, or guest results.
It exercises the real admission, declared-DAG, payload/header, CLI, and
retention code. The build control-flow fixture replaces the compiler, DT decoding and source
qualification boundaries. The run control-flow fixture replaces QEMU,
guard/source qualification, DT decoding and the strict runtime verdict. It
still calls the real public-input revalidation, generated-header checks,
seven-descriptor bookkeeping and final named-input retention, and preserves
the injected strict failure. Its authored module/probe records are not runtime
evidence.

The eleven new methods in `test_l3_icc_diagnostic_inputs.py` can be run under
normal and optimized host Python by the existing source workflow after review.
All 304 existing methods and their files remain unchanged. This source
candidate itself has not run tests, a build, a guest, or a device.

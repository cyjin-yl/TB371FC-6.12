# Native Venus compile headers from one admitted module graph

This slice adds the pure `native_venus_compile_headers` generator. It produces
the four existing C header names from the same admitted Venus module selection
and native root plan. It preserves the full selected module count and the
`usb-qce-hash-bwmon-msm-venus-core-v1` profile.

The production PID1 source, the original header generators and the existing
build/run rejection of Venus input-only bundles remain unchanged. This is a
compile preparation interface. It does not connect a new runtime selector,
change the initramfs, load modules, supply firmware or qualify a device probe.
The normal CI workflow includes ordinary and optimized host fixtures and a
separate full-PID1 compilation step after the existing compiler installation. A successful compilation is
a source/build result; it is not a guest run or a firmware/HFI result.

## Inputs and admission

The interface in `mm8013_ktz_consumer.py` is:

```python
plan = consumer.native_venus_root_plan(record, manifest_sha)
generated = consumer.native_venus_compile_headers(
    record, plan, manifest_sha, probe_identity)
```

The caller must first authenticate the manifest and admit the public bundle
bytes through the existing Venus input-only reader. The generator rebuilds
`native_venus_root_plan`, which revalidates the producer declarations, and
requires strict JSON equality with the supplied plan. A caller cannot make a
changed row acceptable merely by recomputing that row's enclosing plan hash.

This function does not read a bundle directory, payload, ELF or source file.
Its `probe_identity` argument is exactly `{"bytes": int, "sha256": str}`, with
64 through 1,048,576 bytes and a lowercase 64-digit SHA-256. Boolean byte counts,
extra keys and malformed identities are rejected. This is a caller identity
input, not evidence that an ELF was inspected or compiled. The separate
compilation gate must obtain it from the actual compiled probe, validate that
ELF, and retain its bytes and identity through the final source/build checks.

The manifest remains an N-module manifest. The generator does not rename it to
the old MSM28 profile, omit unselected-for-loading payloads from that manifest,
or infer a module count from a historical bundle. Full-bundle admission and
final payload retention remain caller responsibilities.

## One order and explicit views

The existing root-plan builder validates both declared dependency graphs and
their union order. This generator uses that already checked order. It
propagates each predecessor's transitive bit mask forward through the direct
edges; it does not introduce a second graph traversal or alternate sorting
rule.

All row slots are global slots from the native root plan. Direct dependency
masks refer to those same slots. The USB, QCE/BWMON and MDSS segments contain
only their newly introduced rows; their required masks can also refer to
earlier segments. A shared MDT loader therefore retains its predecessor slot,
identity and direct mask rather than acquiring a second identity or load slot.

The three `base_plans` entries are named `usb`, `qbw` and `mdss`. Each
uses schema `tb371fc-native-venus-base-segment-v1` and contains:

- The unchanged module profile and full selected count, manifest SHA,
  selection SHA and native Venus root-plan SHA.
- Its segment name, requested root filenames and ordered module rows.
- Each row's name, filename, identity, installed path, direct dependencies,
  global slot and direct dependency mask.
- A transitive required mask for each requested root.
- The earlier segments' view SHAs in `preceding_plan_sha256`.

The MDSS view additionally binds `msm_root_plan_sha256`. That separate object
uses schema `tb371fc-native-venus-msm-root-view-v1`: it records the MSM requested
root, its transitive required mask and the ordered subset of predecessor rows
reachable from that root. Its `load_order` is the corresponding installed-path
sequence.

Every view carries its own `sha256`. The hash covers ASCII JSON with sorted
keys, compact comma/colon separators and no trailing newline, before adding
the object's own `sha256` field. Three segment views, the MSM root view and
the native Venus root plan have separate purposes and separate identities.
The function does not fill all plan macros with the native Venus plan hash.

## Header mapping

| Header | Plan and row binding |
| --- | --- |
| `usb-module-plan.h` | `CONSUMER_USB_PLAN_SHA` is the USB view SHA; profile/manifest/count and three-column rows remain the existing C interface. |
| `native-qce-bwmon-plan.h` | `CONSUMER_NATIVE_PLAN_SHA` is the QBW view SHA; probe SHA is the supplied identity; QCE/BWMON required masks and each four-column row use global slots. |
| `native-mdss-plan.h` | `CONSUMER_MDSS_PLAN_SHA` is the MDSS view SHA; `CONSUMER_MDSS_ROOT_PLAN_SHA` is the MSM root view SHA; required/direct masks use the same predecessor order. |
| `native-venus-plan.h` | The unchanged `native_venus_root_header` emits this header after independently rebuilding and comparing the native root plan. |

The return object uses schema `tb371fc-native-venus-compile-headers-v1`. It
contains the five common binding fields, the copied probe identity,
`base_plans`, `msm_root_plan`, four byte strings under `headers`, and four
`{bytes, sha256}` identities under `header_identities`. Returned row identities
and dependency lists are separate copies; modifying a returned view does not
modify the supplied record or plan.

The following ten fields are always false in this pure result:
`consumer_payload_bytes_read`, `probe_bytes_read`, `compiler_executed`,
`modules_loaded`, `runtime_wired`, `native_probe_qualified`,
`firmware_loading_qualified`, `pas9_qualified`,
`hfi_initialization_qualified`, and `physical_or_guest_qualification`.
A downstream compilation report must describe its own observations separately.

## Authored host checks

`test_native_venus_compile_headers.py` has seven independent test methods. It
reuses the existing Venus bundle fixture and calls the real public reader,
including configuration, Image IKCONFIG, module byte/ABI admission and final
payload retention. The fixture's signature-shaped trailers and producer
tool/source/retention declarations are authored; no CMS, modinfo or depmod
execution is claimed.

The cases cover four actual header byte strings and macro/row parsing;
independent view hashes and the predecessor SHA chain; a valid redundant
depmod-only edge absent from modinfo; global direct and transitive masks;
self-rehashed stale plans and typed mutations; strict probe identity bounds;
N=30, N=32 and a finite-depth N=64 graph; the bounded serialized views;
input-copy isolation and absence of I/O; and continued rejection by the old
profile generators and runtime entry points. The probe bytes in this host test
are explicitly authored ELF-shaped bytes, not compiler output.

N=32 in this fixture is just a chosen test size. Its authored helper names and
Venus dependency closure do not assert the installed paths or five-node root
closure of any real producer bundle. The maximum-size case uses a shallow
graph and retains the existing depth limit.

Both ordinary Python and `python -O` run these methods through `unittest`;
the production checks use `require`, not removable assertions. The host
suite does not compile or execute PID1. The separate normal CI step consumes
the same API and actual compiled probe to compile the complete unchanged
AArch64 PID1 with `CONSUMER_NATIVE_VENUS=1` and the existing extraction mode.
That step retains and rechecks all generated headers, source files, probe
and resulting ELF, validates both complete ELF program-header tables and executable
entry points, and requires the Venus marker plus the current plan and manifest
identities in the PID1 bytes. Execution results remain pending for this candidate.

## Boundaries retained

The existing complete-DT, original 184-observation, strict L3, seven-FD,
600-second and 64-MiB gates are unchanged. The integrated workflow appends
three compile-only check/retention steps while preserving its earlier 598 lines
exactly. The three source paths add no model, kernel source, device tree,
module-loading implementation or firmware input. The runtime pipeline still needs
an explicit,
complete integration; these headers alone do not admit an N-module Venus
bundle to an old 28-module child or label a driver link as a successful probe.

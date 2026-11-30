# Independent fresh SSD Kbuild contract — static proposal

Status: source review only. No seed/archive payload, private key, old output
cache, or guest media was read. No container, source reconstruction, compiler
query, or build was started. This proposal does not qualify a storage device
or promise an I/O improvement.

## Recommendation

A new source reconstruction and a genuinely fresh Kbuild output can form an
independent candidate generation. Its qualification must come from the new
source receipt, current tool/environment evidence, actual build phases, new
public certificate, and all 84 installed module payloads. The old 738331b7
certificate and failed continuation output are excluded from this input set.

Use a new schema/profile, for example
`tb371fc-rpmh-hwen-fresh-ssd-candidate-v1` /
`r7-native-display-hwen-fresh-ssd-v1`.
These are proposed names, not implemented interfaces. Do not add this generation
to the old candidate-v1, continuation-v1/v2/v3, media, or export allowlists.

The source builder and kernel builder should have separate receipts. The
source builder must establish the actual ordered public transformation chain,
e53 before the HWEN delta, and 7a6 after the exact three-file delta. The public
chain is not a numeric apply-all sequence: the Linux reviewer found that
0020/0021 are absent from this frozen generation and that two differently
located 0017 patches exist. The final ordered manifest, not patch numbering,
must determine the source.

## Actual public source review

The fixed host bare repository at ref
`1f685a74fea765530b23dd7af86d9e39d93fad41`
supplied the following exact objects. Full copies are beside this report.

| Role | SHA256 prefix | Bytes | Use in this proposal |
| --- | --- | ---: | --- |
| Initial fresh HWEN candidate | 66db3cca4bd8b48f | 27,036 | Existing fresh output and public qualification logic |
| Legacy source helpers | de6d56c3db0c8b2c | 33,925 | Inventory serialization and public module metadata relationships |
| Baseline build receipt | 69d5bc9250a498c0 | 36,127 | Historical source/config/cohort identities |
| Signature verifier | 8e7fb179b500bf13 | 13,706 | Detached CMS verification with the provided public certificate |
| ABI verifier | 3006bbbe427c512c | 8,756 | AArch64/vermagic/import CRC/BTF checks |

The read receipt is `read-result.json`, 5,036 bytes,
`bf52ca39fddac858ae7ef01995d9805cc744d31e0501b7a80c99350aea9d9941`.

The initial 66db recipe is useful source material, but its entrypoint is not
a new-generation launcher: it requires the deleted old /work baseline and
actually reads the unavailable old 8415 public certificate. It also uses the
older support Runner lifecycle. Its old 18 successful-phase criterion must
stay unchanged; a new plan must enumerate its own actual phases.

The new bounded producer/outer should reuse the already reviewed cancellation,
single terminal publication and retiring-pidfd mechanisms, with current pins.
Do not bring the old Runner's unbounded final wait into the new route. A normal
outer qualification must include no remaining owned processes, real waits,
opened==closed, open_owned=0 and empty FD/scan error lists. Full history remains
available; a readiness event is not a wait/reap result.

## Inputs and namespace admission

Before launching anything, bind one new container and one new canonical
SSD work root. Record the actual container ID, image ID, instance start, mount
source/destination and storage metadata before and after. Require the new
source and output paths to be ordinary, canonical, exclusive paths on the
intended mount. An image tag or directory name is insufficient. Do not change
the C1 or D1 instance, restart them, alter their mounts, or recreate old /work.

The anticipated approximately 72.8 GiB free on rpool/hot is a prior root
observation, not this review's measurement. Admission must obtain fresh
available-space evidence and reserve a finite floor. The proposed build
still needs a separately accepted finite total/phase budget; an SSD label
does not prove that the previous 7,200-second kernel phase will now finish.
Keep the admitted -j2/nice/ionice policy unless root explicitly changes it.

The new candidate should admit:

- Completed source-reconstruction producer and bounded-outer receipts, with
  exact source recipes, public seed/patch/copy manifest and actual phase rows.
- The new source's exact 17,407,395-byte
  `7a6c83e1e86291a0377a0cf6d5d9725a97fa0221d4c96c957bb4d6c8a50a6105`
  inventory, tied to the current canonical source root.
- The exact 223,595-byte db7c3c96 configuration from a public copied artifact.
- The 4,104-byte 475a7e0e exact 84-module relative path list.
- Current immutable public recipe/verifier files and current tool admission
  for this new namespace. C1's d954 closure and old tool inode/stat tuples
  cannot serve as the new container's live tool evidence.

The old 69d5 receipt can remain an explicitly historical public source for
expected identities. It need not masquerade as a current /work directory.
The old 8415 certificate is only a historical digest, not a current
cryptographic input. The old 7383 certificate is likewise a non-reuse
reference. The old failed producer/outer/log receipts remain preserved history
outside the new success ledger. Continuation02 was never built and must not
be invented as another failed attempt.

## Fresh output and private-key boundary

Require the entire new O= directory to be absent and create it exclusively.
Do not copy or mount any old out directory, object, .cmd file, module tree,
vmlinux, Module.symvers, certificate/key pair, or private key. Do not use
hard links to an old output cache. The source inventory must reject generated
source artifacts and certs/signing_key.pem or certs/signing_key.x509 inside
the source tree, as the legacy inventory already does.

Only the public pinned configuration is copied into the new O= directory.
Run olddefconfig and require its bytes to remain db7c3c96. The new environment
must be an explicit allowlist; do not inherit KBUILD/KCONFIG/INSTALL variables,
external signing arguments, KBUILD_SIGN_PIN, or external signing paths.
The source and out remain distinct, with generated files confined to the
new out.

The actual db7 configuration was verified from the preserved public config
capture, not inferred from a filename:

```text
CONFIG_LOCALVERSION="-tb371fc-research7-rpmh-clock"
# CONFIG_LOCALVERSION_AUTO is not set
CONFIG_IKHEADERS=y
CONFIG_MODVERSIONS=y
CONFIG_MODULE_SIG=y
# CONFIG_MODULE_SIG_FORCE is not set
CONFIG_MODULE_SIG_ALL=y
CONFIG_MODULE_SIG_SHA512=y
CONFIG_MODULE_SIG_KEY="certs/signing_key.pem"
CONFIG_MODULE_SIG_KEY_TYPE_RSA=y
CONFIG_SYSTEM_TRUSTED_KEYS=""
```


Linux's documented default-key path causes Kbuild to generate a keypair when
that key does not already exist. CONFIG_MODULE_SIG_ALL signs at modules_install.
The new recipe should let Kbuild perform those operations. Assistant-side
logic must not open, copy, hash, export or print the private PEM. A fresh
output, an explicit environment, and the actual Kbuild phase evidence support
the origin statement; they are not hardware attestation of randomness.

After Image/modules completes, capture only the ordinary public x509/DER
certificate. Its digest must differ from both historical reference digests
8415f582... and 738331b7.... That comparison uses public recorded hashes; it
does not need either old certificate payload. Record the new public identity
after build, after installation/verification, and at final qualification, and
require it to remain identical.

The release may remain exactly
`6.12.114-tb371fc-research7-rpmh-clock`
to preserve db7 and the ABI profile. A release string is not a generation ID.
The build receipt identity, public certificate and all module payload identities
must prevent mixing same-release generations.

## Actual public qualification, with no secret input

Reuse the fixed verifiers' public interfaces, with the new installed root and
new public certificate:

1. Build Image/modules and the diagnostic DTB through explicit real commands.
   The diagnostic DTB remains diagnostic-only; it is not the runtime board-model
   DTB and does not silently replace that input.
2. Install modules into a fresh staging root with INSTALL_MOD_STRIP=1. Verify
   after installation, since the installed stripped payload is what is signed.
   No subsequent stripping or rewriting is permitted after verification.
3. Require exactly the 84 expected relative .ko paths, no duplicates or extra
   compressed replacements. Bind each payload's bytes/SHA, the Kbuild
   modules.order mapping, modules.builtin and modules.builtin.modinfo.
4. Run the unchanged 8e7 verifier with the current public certificate. Require
   each detached CMS verification to pass against the supplied signer, verified
   content to equal the module's original unsigned bytes, and all signer DER
   hashes to equal the new public certificate hash. Retain input stability
   and every module's result. This is offline signature verification, not
   certificate-chain validation or runtime keyring trust.
5. Run 3006 against this build's own Module.symvers and release. Bind all
   84 same module payloads to the ABI result; verify imported CRCs, required
   AArch64/vermagic structure and bounded retained BTF checks. This is not
   semantic BTF proof or a runtime module-load test.
6. Verify the KTZ optional-regulator import and the corresponding vmlinux
   Module.symvers export. Extract BTF without modifying vmlinux.
7. Require the exact new DER bytes to occur in the new Image, and record both
   public artifacts. This static relationship does not replace a future
   running-kernel keyring/enforcement observation.
8. Reverify the source inventory and pinned public control inputs at the
   defined final boundary. All actual phase rows must have exit0 and real
   wait/reap; both producer and bounded outer must be complete/passed.

All 11 public artifact names from the existing candidate can be retained:
Image, board.dtb, kernel.config, kernel.release, Module.symvers, System.map,
signing-cert.der, kernel.btf, modules.builtin, modules.builtin.modinfo and
modules.order. New output paths and identities must be explicit. Never export
the entire out directory.

## Proposed success-record distinctions

The new schema should explicitly contain:

```json
{
  "schema": "tb371fc-rpmh-hwen-fresh-ssd-candidate-v1",
  "construction_profile": "r7-native-display-hwen-fresh-ssd-v1",
  "fresh_output": true,
  "output_cache_reused": false,
  "old_objects_copied": false,
  "old_private_key_copied": false,
  "private_key_read": false,
  "signing_certificate_origin": "Kbuild-generated-in-new-exclusive-output",
  "historical_certificates_are_inputs": false,
  "historical_receipts_relabelled_success": false,
  "runtime_signature_enforcement_verified": false,
  "runtime_module_loading_verified": false,
  "runtime_board_model_dtb_replaced": false
}
```


This is a field proposal, not an actual result. Dynamic new source/environment
receipts, actual command rows, paired outer identity, new certificate,
Image, 84-module map, signature/ABI receipts and final inventory identities
must all be required. Missing/null values cannot qualify a build. No fake
old 18-phase record should be synthesized to feed an old validator.

## Media and next native boundary

db7 does not enable CONFIG_MODULE_SIG_FORCE. The next native plan must retain
the explicit module.sig_enforce=1 policy and then observe its real result.
No current offline result establishes runtime enforcement.

A new certificate requires a new matching initramfs module subset and a
new rootfs module closure for the same release; old media cannot be reused
merely because uname/release paths match. New media/export/native entrypoints
must admit the new candidate schema explicitly and bind the new public
certificate, modules, Image and actual userspace/rootfs ancestry. The missing
old 2332 rootfs input and any new Fedora ancestor route remain separate media
qualification questions. This kernel proposal does not excuse them.

## Minimum discriminating checks before any new build

The later implementation needs a small metadata suite, not another broad
lifecycle framework:

- Reject a pre-existing output, an aliased/mis-mounted path, an old-output
  mount, and an inherited external-signing/environment override.
- Reject an incomplete source/outer receipt, wrong 7a/db7/475a identity, or
  the old candidate/continuation schema passed as this generation.
- Reject either old certificate digest and a module/signature result whose
  signer differs from the new certificate, even when release and count match.
- Reject missing/extra/duplicate module paths, mismatched module payload IDs,
  or ABI/Symvers references from a different artifact set.
- Reject any failed/unreaped phase, unfinished outer cleanup, or claimed
  success without the final current source/public-input checks.
- Keep metadata fixtures explicitly synthetic. Actual Kbuild/public artifact
  qualification must remain a later separate observation.

## Primary references

- Public repository recipe and verifiers are pinned in read-result.json at
  commit 1f685a74fea765530b23dd7af86d9e39d93fad41.
- Linux 6.12 module signing documentation:
  https://www.kernel.org/doc/html/v6.12/admin-guide/module-signing.html
  Default-key generation, automatic install-time signing, signature/stripping
  ordering and explicit module.sig_enforce semantics were read directly.
- Public db7 configuration is embedded in the already preserved
  hwen-userprogs-closure-read01/kernel-userprogs-public-inputs.json
  (2,822,526 bytes/b56b7901...), captured configuration bytes223595/db7c3c96.
  No new C1 config or private payload access occurred for this review.

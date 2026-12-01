# Exact recovery of the cf805 SELinux policy payload

The missing policy payload has been reconstructed in a new CT102 development
container. Its bytes match the existing media input pin exactly:

| Payload | Bytes | SHA-256 |
| --- | ---: | --- |
| `policy.35` | 3,835,480 | `250a1e13c712ac62ec60638fd208062cb1164a809a5e12b3cb6f85206b698f75` |

A compressed copy is retained in
[`policy.35.gz`](../../../../docs/research/2026-12-01/evidence/policy-payload-recovery-1c9330/policy.35.gz).
Decompression must reproduce the size and digest above before the payload is
admitted. The new file is an exact-byte recovery; the original missing path and
historical receipt remain separate. The old receipt was not recreated or edited.

## Actual construction

The run used the existing pinned six-rule socket-probe recipe and its reviewed
oomd-journal derivation from commit
`d46c87844519738eea80080169de460f3eface18`. The derived builder and seven-rule
CIL module retain SHA-256 `0030fdd977f94349f19b032e02346bc5c332941a5be6a24d05e5b817ee0bd8f8`
and `a3a384175644ae32a514c5b84fb81585a5b6d1417968886fe32dcdba522d1f08`.
No historical recipe was loosened.

The retained Fedora source was mounted read-only. Only its two policy/store
prefixes were copied into the fresh candidate. The source inventory covered
1,766 nodes and 19,728,456 regular-file bytes. Before and after inventories
match byte for byte, including recorded ownership, permissions, mtime and ctime.
Their common raw JSON hash is
`b3d487c18731cbe32bdd0815dd5e6807113aa2891294f467a954b61420e4bc30`.
The content/owner/mode projection matches the original canonical inventory:
`c0070c6fb7f209ed7e391d4707a1058caedbaf1ad96c076a17624661e5558b50`.

The original QEMU user binary was recovered as an independent ordinary copy.
It is 16,661,520 bytes, SHA-256
`73cc2584f119f9e74c85c0a8549dbb6fd104ae3897a06a7500797f9e5b4d0943`.
Its actual ELF headers have no interpreter and no DT_NEEDED entries. The
container executed it as QEMU 10.0.13 (Debian 1:10.0.13+ds-0+deb13u1).
All 18 ARM tool, loader, library and configuration items in the generated
closure match the historical builder's complete closure.

The independent container used the same pinned development image
`sha256:1634de814c5ab5dbcc333384cec85c94632bcf17878f77a45cdfb427a7dfaf20`,
with a read-only root, no network, one CPU, 2 GiB memory and no additional swap.
The existing kernel container was not modified. The job ran in a persistent
owned tmux session through CT102's original five-slot `agent-heavy` admission,
with nice 10 and ionice class 2 / priority 7.

The actual semodule process exited 0. Its three external calls were the
expected setfiles verification and two sefcontext_compile calls. The wrapper
rejects every load_policy invocation. The original 283-byte semodule log is
retained, including its initial file-context-handle diagnostic; it is not
presented as an error-free log. Completion and payload identity were checked
separately.

The inner job completed in 477.347 seconds; the outer admission/exec wrapper
completed in 479.325 seconds at 2026-12-01 09:17:21 UTC. Both returned 0.
The actual child was reaped, no process-group members remained, and the
subreaper reached ECHILD. No forced signal or container stop was required.
The coordinating readback independently rehashed the recovered payload,
compared both full inventory records and checked all 18 closure entries.

After the later PVE/CT102 restart, the existing container was resumed by its
unchanged ID at 2026-12-01 10:05:33 UTC. Its original mounts and image were
rechecked. Both the recovered policy and copied QEMU retained their complete
size/hash identities. The completed policy construction was not replayed.
The separate container restart receipt records this recovery of the development
environment; it does not alter the original build receipts.

## Evidence

All files below are in
`docs/research/2026-12-01/evidence/policy-payload-recovery-1c9330/`.

| Record | Purpose |
| --- | --- |
| `recovery-result.json` | Actual child lifecycle, input rechecks and exact payload identity |
| `outer-result.json` | Original admission command, foreground execution and outer reaping |
| `builder-result.json` | Unmodified original builder output, complete target tool closure and candidate differences |
| `independent-readback.json` | Separate final artifact and inventory verification |
| `prepared-inputs.json` | Exact source derivation, compiler-independent preparation and static QEMU ELF checks |
| `qemu-copy.json` | Unchanged original source and independent copied QEMU inode |
| `source-inventory.json.gz` | The identical raw before/after inventory bytes |
| `policy.35.gz` | The exact recovered policy payload |
| `semodule.log` | Complete original build output, including its diagnostic |
| `derivation.json` | Original seven-rule derivation identities |
| `expected-tool-closure.json` | Historical closure used for the exact comparison |
| `run-recovery001.py` | Exact inner driver executed in the development container |
| `outer-driver.py` | Exact orchestration source passed to the CT102 Python process |
| `container-projection.json` | Container identity, fixed resources and explicit mount roles |
| `container-restart.json` | Existing container resumed after PVE/CT102 restart; payloads rehashed and completed construction not replayed |
| `manifest.json` | Byte size, SHA-256 and Git blob identity for each published member |

The drivers name their original new generation and use exclusive creation.
They are retained as the actual reproduction source; rerunning against the
already populated output is intentionally rejected. A future reproduction
must use a separately reviewed fresh namespace and keep the same input pins.

## Scope and next use

This closes the missing `policy` payload at the exact-byte recovery boundary.
A mapped consumer must record the actual recovered source location and retain
the original historical origin path and pin. The mapping helper's original
availability snapshot remains an observation at its recorded time.

No policy was loaded into a kernel, no guest or physical device was started,
and no old C1/C2 kernel or runtime qualification was inherited. The old 4 GiB
cf805 root and bootstrap artifacts retain their independent recovery gates.
This result does not establish a complete Fedora image, SELinux runtime
behavior or native-display acceptance.

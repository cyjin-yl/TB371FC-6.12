# Bounded ICC trace observations around the existing CPUFreq requests

The optional `--l3-icc-trace-window` selector records one tracefs instance around the existing three low-state preparations and six CPUFreq transitions. It retains the two upstream interconnect events and eighteen markers in the normal post-exit serial snapshot. The existing CPUFreq operations, three-second per-request deadlines, strict L3 validator, selected module cohort, and outer six-hundred-second runtime deadline stay in place.

This is a Linux consumer observation feature. It does not change the kernel configuration, ICC aggregation, the L3 LUT, device links, the QEMU model, or any firmware/PAS/HFI/probe behavior. Selecting this consumer feature alone does not establish that the retained kernel provides usable tracefs events. Missing tracefs, missing events, incomplete capture, nonzero returns, and ambiguous windows remain explicit diagnostic failures. A plausible unsynchronized initial ICC floor is a hypothesis to investigate, not a conclusion produced by this decoder.

## Selection and unchanged inputs

The build and run commands both accept the strict boolean `l3_icc_trace_window` option through the CLI spelling above. Selection requires the existing complete native Venus CPUFreq configuration and the admitted N32 module cohort. The public payload verifier and the existing Venus/firmware verifiers receive the same keyword. No expected source, event schema, filename, policy, or budget override is exposed.

A selected build adds exactly `-DCONSUMER_L3_ICC_TRACE_WINDOW=1` to the existing complete PID1 compile. The C macro defaults to zero and rejects other values or missing CPUFreq/native-Venus prerequisites. `--cc-arg` cannot define or revoke it. The ordinary off build does not add `=0`, read the new decoder source, mount tracefs, add runtime fields, or open new capture files. Orphan trace metadata is rejected when selection is off.

The full N32/four-header construction, complete initramfs newc verification, selected init ELF identity, kernel/DT checks, original four launch roles, seven owned inherited descriptors, and existing normal serial/trace snapshots retain their existing checks. The actual selected archive remains `inputs/initramfs.cpio.gz`. With firmware selection on, that file is the extended gzip archive and the existing baseline archive remains independent. The new capture binds the selected gzip identity, not the newc identity and not a substitute baseline.

The independent firmware build bridge passes this selector through its real baseline builder/checker. It keeps its separate layout and public fixed firmware admission. The new tests use only the already explicit private continuation with authored synthetic bytes; they do not change the public fixed eleven-file table or introduce firmware acquisition.

## Guest capture lifecycle

The only new mount point is `/tb371fc-l3-icc-trace`. The only instance is `instances/tb371fc-l3-icc-v1`. Both directories must be newly created; an existing path is not adopted. The new mount uses nosuid/nodev/noexec. All control and event operations belong to that owned instance.

Setup occurs immediately before the original three-iteration preparation loop. It creates the instance, requests the global trace clock, requests sixteen KiB per CPU and CPU mask ff, enables only the two ICC events, checks the format and control readbacks, clears the regular trace file, obtains eight initial CPU stats, opens trace_marker, and enables tracing. A marker write is one complete write, with bounded EINTR retries. A short write is an incomplete capture; no tail is appended.

Each preparation has a begin marker immediately before the original started timestamp and an end marker after the original clamp returns. Each transition has the same pair. Preparation sequence numbers and transition sequence numbers occupy different kinds. Finish occurs after the sixth transition and its final three peer-feedback reads. Thus the capture covers nine windows and eighteen markers without moving any old CPUFreq write, frequency poll, peer check, or timeout calculation.

Finish first stops tracing, disables both events, and closes the marker FD. It then reads eight stopped stats, reads the non-consuming regular trace file twice and requires exact equality, rereads both format files and the controls, and reads eight final stats. Cleanup removes only the instance/mount/directory whose ownership was established. Setup, marker, read, stop, cleanup, and transport failures remain bounded observations; they do not terminate the old CPU operation loop.

The event paths, each read before and after capture, are:

- `events/interconnect/icc_set_bw/format`
- `events/interconnect/icc_set_bw_end/format`

There are four retained format blobs, two control packets, twenty-four stats blobs, and one trace blob: thirty-one fixed roles. Controls cover current_tracer, trace_clock, buffer_size_kb, tracing_cpumask, tracing_on, the required normal-text formatting options, marker/overwrite/stack options, the empty PID filters, enabled event list, event filters, individual event enables, pause-on-trace, and buffer_subbuf_size_kb. The appended subbuffer control has id 27; ids 0 through 26 keep their original order. current_tracer must already be nop. record-tgid is read and interpreted; RECORD_CMD, RECORD_TGID, TRACE_PRINTK, and printk-msg-only are not written. The parser requires context-info and the exact normal text layout, with optional TGID according to the readback.

## Buffer-capacity readback correction

This correction has sole source parent [9925fb51b5155d7a00b8244fdb2d3a698d850ebf](https://github.com/cyjin-yl/TB371FC-6.12/commit/9925fb51b5155d7a00b8244fdb2d3a698d850ebf). It keeps the existing `buffer_size_kb` write exactly `16\n`. It adds only an `O_RDONLY` read of `buffer_subbuf_size_kb` in the same owned instance to each control packet. The kernel exposes a write operation for that file; the consumer does not use it.

Both packets must contain exactly `4\n` for subbuffer id 27 and `19\n` for buffer-size id 2. In the fixed AArch64 kernel, the ring-buffer page header is 16 bytes. A four-KiB subbuffer therefore has 4,080 usable bytes; the 16,384-byte request requires five subbuffers. Linux reports `(5 * 4080) >> 10`, which is 19, rather than echoing the request or reporting twenty KiB of physical pages. The reader accepts neither an arbitrary capacity range nor a different subbuffer geometry. The new control participates in the existing before/after equality check.

The reported pre-correction capture stopped at `control-value`, control id 2, with `rc=3` and no markers. That positive return is a byte count and does not identify the actual readback string. This source correction follows the fixed kernel ABI; it does not claim that the earlier capture contained `19\n`, or that the revised guest has run successfully.

The two files are separate reads at each of two observation points. Agreement does not prove an atomic combined snapshot or exclude a change and restoration between those points. Each control packet gains one 21-byte row; all thirty-one roles, the 4,096-byte control limit, 44-KiB raw limit, 128-KiB wire limit, 16-KiB trace limit, original frequency operations, marker windows, and timeouts remain unchanged.

## Fixed budgets

| Item | Limit |
| --- | ---: |
| Existing normal serial snapshot | 64 MiB |
| Trace text | 16 KiB, 512 lines, 1,024 bytes per line |
| Each event format | 2,048 bytes |
| Each control packet | 4,096 bytes |
| Each per-CPU stats read | 512 bytes |
| All thirty-one raw blobs | 44 KiB |
| Hex chunk payload | 384 bytes |
| Transport record | 960 bytes |
| Complete wire transport | 128 KiB, 224 records |
| Final report field, pretty ASCII JSON plus final LF | 128 KiB |
| Source/init/build-record capture | 1 MiB per file |
| Selected gzip input capture | Existing 128 MiB bundle-input limit |

The wire framing is independent of the old protocol records. It declares its version, manifest identity, nine windows, eighteen expected markers and fixed role count; records the actual producer status and per-role read returns; and emits ordered chunks with exact byte offsets and a final byte/record count. The normal serial parser still receives the same complete serial byte string. Raw format/control/stats/trace bytes are kept in the wire artifact, not expanded into unbounded JSON arrays.

The two new output names are `l3-icc-trace-window.wire` and `l3-icc-trace-window.txt`. Both use exclusive, no-follow creation. The text artifact is the first recovered trace snapshot; the second guest read only rejects a change. Even a complete unavailable transport can be retained, with an empty trace artifact and a failed observation result.

## What the fields can establish

The decoder validates the actual event layouts: common_type/common_flags/common_preempt_count/common_pid, the dynamic path/device/node strings, four unsigned bandwidth fields for icc_set_bw, and a signed ret for icc_set_bw_end. Event IDs are retained and must be unchanged within the capture; they are not treated as permanent kernel IDs. The target path is the source-node name plus destination-node name, specifically `epss_l3_master-epss_l3_slave`, not the DT interconnect-name string l3.

common_pid is the Linux TID. The CPU field identifies the CPU that emitted the event. The marker belongs to PID1/TID1; ICC events from workers are not filtered out. No CPU device token is used as a task ID.

For this target path, one candidate group is the observed master-node event, the observed slave-node event, and a matching end event, with the same TID, path, and device. Node order and request avg/peak values must match. Groups are paired over the whole instance stream before considering markers. The end tracepoint is after unlock, so a different TID's events may appear between a group's nodes and end. Same-key reentry, wrong nodes, orphan ends and missing ends stay ambiguous or pending. Their missing fields are never filled from a neighboring group.

A marker window may contain zero, one, or multiple groups. A successful complete capture does not require one ICC group per sysfs operation: the two QoS writes may schedule, merge, or finish asynchronous work. A frequency getter reaching the requested value does not wait for ICC end.

Complete target groups are classified as contained, cross-window, between-windows, or ambiguous-order. A common rounded timestamp on different CPUs is not a proof of order on either side of a boundary. The tie check includes groups just before begin and just after end, as well as nominally contained groups. Same-CPU ordering is retained when displayed timestamps tie. Ambiguous pairing takes precedence over a pending label.

General paths have no declared two-node shape or trace call identifier. Their event count, raw events, and observed end returns are retained as competition evidence. The decoder does not invent complete other-path calls or a final aggregate for them.

All displayed timestamps are **rounded microseconds from the selected global trace clock**. The fixed kernel prints `(nanoseconds + 500) / 1000`. There is no reconstructed nanosecond precision, no alignment with QEMU's clock or the old CLOCK_MONOTONIC started/completed fields, and no claim that merge-line order provides a total cross-CPU causal order.

For each of eight CPUs the decoder checks entries, bytes, read events, overrun, commit overrun and dropped events. Initial counters must be zero. Stopped and final semantic counters must match, all loss counters and read-events must be zero, and final entries must agree with parsed trace entries and the header total. Stats are separately read files. now ts changes even after stop and is not compared for byte equality; the report explicitly does not claim an atomic snapshot.

## Original snapshot and final retention

The on path captures the normal serial at the original post-successful-QEMU-exit snapshot point. One bounded read supplies both the original tuple used by every old validator and the receipt from the FD that produced those bytes. Its dev/inode/mode/nlink/size/mtime/ctime are recorded before a later named-file check. A later reopen can only reject a changed file; it cannot replace that initial FD identity.

The old regular-file, size and read-stability conditions still determine whether a normal serial tuple exists. Extra named/nlink failures become a bounded capture_error until the final new retainer. This lets the original strict validator retain error priority. Timeout, nonzero QEMU exit, and pre-tuple failures leave the new observation absent even if the existing finally diagnostics can read a complete-looking wire record.

Initial and final input capture covers exactly the fixed C source, decoder source, compiled init, original build.json, and actual selected initramfs.cpio.gz. The report binds the original build object, not a reread used as a replacement. Source/init/build captures use the one-MiB bound; the selected archive uses the existing large input bound. Every new source/input/serial/output capture requires a direct regular file with st_nlink equal to one and compares initial named/FD identity with read-end and final named identity.

The new retainer runs after all existing final retainers. It verifies the original normal serial receipt, executes the pinned decoder on those immutable bytes, writes only the two fixed outputs, rechecks the bundle, all five captured inputs including the selected gzip, the original serial, and both output identities. Budget checks use the complete pretty report field plus final LF, before installing a completed result.

A complete finite capture can be diagnostic_available while observation_complete remains false. Nonzero returns, missing target activity, pending/ambiguous/cross-window groups, missing events, loss, or failed retention never become qualification. If the old pipeline had already failed, its original error remains unchanged. A new selected diagnostic failure changes guest_checks_completed only when the old pipeline had succeeded, using the existing post-finally failure-flag pattern.

qualified, runtime/physical qualification, ICC causality, global synchronization, provider sync callback, QEMU-time association, strict L3 qualification, native probe, firmware loading, and path-pointer identity are not granted by this observation.

## Owned verification and pin closure

The new independent test file exercises the public decoder, the actual new C helper and actual CPUFreq observer/clamp/wait functions against owned syscall/sysfs answers, the real consumer build/payload/retention interfaces, and the existing private synthetic firmware continuation. No host tracefs instance, device, guest, or real firmware is used by those fixtures.

The C fixture requires the original eighteen sysfs writes, three preparations, six transitions and eighteen feedback records even when new observation operations fail. It tests setup/event/clock/format failures, EINTR bounds, short marker/console writes, trace overflow/change, late stats loss and cleanup. The capacity correction adds five methods while preserving the original twenty-eight method bodies and order. The actual-C syscall fixture verifies the unchanged `16\n` write and read-only subbuffer access, rejects the pairs 8/19, 4/16, and 4/20, exercises a subbuffer read failure before any marker, and retains both packets when subbuffer or capacity changes after capture. The pure decoder also rejects a missing appended control. These additions are authored checks awaiting normal CI; no test or guest execution is claimed by this source revision.

Decoder fixtures cover all TIDs, interleaved end returns, zero/multiple groups per window, both outside-edge microsecond ties, same-CPU ties, incomplete/reentrant groups, format/control failures, loss accounting and finite report budgets.

Production-flow fixtures execute the unchanged strict CPUFreq validator on its existing authored MMIO fixture. They check exact preservation of that exception, success-only diagnostic gating, absence of normal tuples after timeout/nonzero exit, original-FD identity after same-byte inode replacement, hardlinks before and during retention, selected archive bytes/inode changes, and earlier output mutation after the later output has been written. Firmware on/off use the same actual selected archive role.

The compile fixture builds the entire N32 PID1 with all four real generated headers, using the exact parent C projection, default off, explicit zero, and selected one. Default-off preprocessed C and ELF bytes must be identical to the parent. The selected ELF must be a bounded static AArch64 executable with a file-backed executable entry; it is never run. Failed compiler diagnostics are bounded to their stderr tail.

The original trace-window feature introduced the following eleven-leaf source/pin closure:

| Leaf | Change |
| --- | --- |
| mm8013_ktz_consumer_init.c | Eight bounded opt-in insertions |
| mm8013_ktz_consumer.py | Selector, bindings, original snapshot receipt and final retention |
| l3_icc_trace_window.py | Pure finite decoder |
| test_l3_icc_trace_window.py | Independent owned fixtures and import-safe exact C projection |
| README-l3-icc-trace-window.md | This contract |
| native_venus_firmware_inputs.py | Current consumer source identity |
| native_venus_firmware_build.py | Current consumer/helper identities and selector pass-through |
| test_l3_icc_memory_snapshot_extract.py | Current C identity constant only |
| test_native_venus_consumer.py | Exact new-C-to-3c65 projection before unchanged historical gates |
| test_native_venus_firmware_build.py | Current bridge identity constant only |
| .github/workflows/mm8013-ktz-consumer.yml | Trigger, fixed source pins, normal/-O fixtures and compile receipts |

The present capacity correction changes ten leaves: the C helper, decoder, consumer source pins, trace fixture, this README, firmware-input source pin, firmware-build source pins, memory-extract test C pin, firmware-build test bridge pin, and the existing workflow's source pins. The native-Venus test file is unchanged; its existing import uses the updated exact projection. No firmware selection, acquisition, input content, runtime gate, or workflow command changes. The original memory-extract fourteen methods, native-Venus twelve methods, and bridge eight methods retain their bodies and order. Only the standalone memory C pin and bridge identity pin change in those tests.

The projection first authenticates the whole current C and each of eight removed slices, then requires exact restoration of the 170003-byte parent C with SHA256 35e8cecb2fe88e12d5fc0e3b258ea2366fa96e7c4648008ff47b1c17f4d713c3. The existing b102 and ff50-era historical projections and rejection gates remain in force. The historical replacement-mutation fixture first uses that authenticated 3c65 projection and checks that each old slice occurs exactly once and that replacing it changes the input before requiring rejection. This avoids a no-op when a new guarded slice interrupts an old source fragment; the other old test methods remain unchanged. The helper is used only by tests and has no compiler or file-read side effects when imported.

The workflow performs normal and optimized Python runs of the new tests with the existing mandatory host/AArch64 compilers. These are owned fixture and compile checks. This correction leaves guest workflow selection unchanged. The owned fixtures do not launch a guest, and compilation alone does not establish a usable capture from the retained kernel.

## Fixed source basis

The original feature's parent and retained C-projection baseline is [Linux consumer 3c65dfb296c87941dc4604150ae04cfe2e211923](https://github.com/cyjin-yl/TB371FC-6.12/commit/3c65dfb296c87941dc4604150ae04cfe2e211923). The upstream API/format interpretation is fixed to [Linux 85d82e0d7c2dfd3e75d34f35b7ebbf41f45c9c4e](https://github.com/gregkh/linux/tree/85d82e0d7c2dfd3e75d34f35b7ebbf41f45c9c4e), specifically:

- [ICC event declarations](https://github.com/gregkh/linux/blob/85d82e0d7c2dfd3e75d34f35b7ebbf41f45c9c4e/drivers/interconnect/trace.h) and [core aggregation/end placement](https://github.com/gregkh/linux/blob/85d82e0d7c2dfd3e75d34f35b7ebbf41f45c9c4e/drivers/interconnect/core.c).
- [OSM/EPSS L3 node names and bandwidth conversion](https://github.com/gregkh/linux/blob/85d82e0d7c2dfd3e75d34f35b7ebbf41f45c9c4e/drivers/interconnect/qcom/osm-l3.c), [CPUFreq QoS worker scheduling](https://github.com/gregkh/linux/blob/85d82e0d7c2dfd3e75d34f35b7ebbf41f45c9c4e/drivers/cpufreq/cpufreq.c), and [QCOM CPUFreq performance-write/ICC ordering](https://github.com/gregkh/linux/blob/85d82e0d7c2dfd3e75d34f35b7ebbf41f45c9c4e/drivers/cpufreq/qcom-cpufreq-hw.c).
- [Instance controls, marker writes, formatted timestamp conversion and per-CPU stats](https://github.com/gregkh/linux/blob/85d82e0d7c2dfd3e75d34f35b7ebbf41f45c9c4e/kernel/trace/trace.c), [common-PID text context](https://github.com/gregkh/linux/blob/85d82e0d7c2dfd3e75d34f35b7ebbf41f45c9c4e/kernel/trace/trace_output.c), and [ring-buffer accounting](https://github.com/gregkh/linux/blob/85d82e0d7c2dfd3e75d34f35b7ebbf41f45c9c4e/kernel/trace/ring_buffer.c).

The capacity interpretation additionally uses the same fixed revision's [generic local type](https://github.com/gregkh/linux/blob/85d82e0d7c2dfd3e75d34f35b7ebbf41f45c9c4e/include/asm-generic/local.h), [mandatory generic-header selection](https://github.com/gregkh/linux/blob/85d82e0d7c2dfd3e75d34f35b7ebbf41f45c9c4e/include/asm-generic/Kbuild), [64-bit atomic-long mapping](https://github.com/gregkh/linux/blob/85d82e0d7c2dfd3e75d34f35b7ebbf41f45c9c4e/include/linux/atomic/atomic-long.h), and [atomic64 type](https://github.com/gregkh/linux/blob/85d82e0d7c2dfd3e75d34f35b7ebbf41f45c9c4e/include/linux/types.h). Together with the ring-buffer page layout, these establish the AArch64 sixteen-byte header used by the strict 4/19 check.

These sources define the diagnostic decoder and its limits. They do not prove the runtime bundle's configuration, a particular provider's pending state, the cause of the observed strict mismatch, or a successful native Venus probe.

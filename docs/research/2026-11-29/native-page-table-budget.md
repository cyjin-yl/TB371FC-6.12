# Native TB371FC early page-table budget

## Failure and correction

The R7 simulator workaround selected memblock explicitly, but the native
`lenovo,tb371fc` path still inherited a 256-page pool. The retained 4 KiB,
48-bit configuration enables full read-only-data protection. Its linear map
therefore needs page-sized mappings and can exhaust that pool on the owner's
physical RAM layout as well as on the board model.

Patch 0023 now derives a permanent BSS pool for the observed RAM address span
`[0x80000000, 0x280000000)`: 8 GiB including holes. The original banks are
`(0x80000000, 0x3bb00000)` and `(0xc0000000, 0x1c0000000)`. The budget allows
an extra table at each level for an unaligned linear-map base:

| Table | Address coverage per table | Budget |
| --- | --- | --- |
| PTE | 2 MiB | 4097 pages |
| PMD | 1 GiB | 9 pages |
| PUD | 512 GiB | 2 pages |
| P4D, folded in this configuration | 512 GiB | 2 pages |
| Total | 8 GiB interval at any alignment | 4110 pages |

The total is 16,834,560 bytes, an increase of 15,785,984 bytes over the old
256-page pool. Folded levels make the bound conservative. This budgets the
observed address span; it is not a promise for arbitrary larger topologies.
The existing checked exhaustion path remains in force.

All `early_pgtable_alloc()` callers use the same `swapper_pg_dir` through
`__map_memblock()`: RAM mappings, the kernel linear alias and an optional
KFENCE mapping. They share existing intermediate tables. Other page-table
roots use `pgd_pgtable_alloc()` or `__pgd_pgtable_alloc()`, not this pool.
`create_kpti_ng_temp_pgd` is an alias of the mapping routine accepting an
allocator supplied by its caller; its symbol in a backtrace does not mean
another complete tree consumes the embedded pool.

The pool stays in permanent kernel BSS, not freed init memory. No memblock
fallback, DMA ownership assumption, RAM addition, device-tree edit, or
`rodata_full` relaxation is introduced for the native path. The explicit
`tb371fc.early_pgtable=memblock` simulator option and generic-machine
behavior are retained. A candidate's larger Image memory footprint must
pass the existing load-layout validation before any runtime handoff.

## Validation

The existing allocator regression compiles the actual patched allocator
and option parser. Its added map-counting cases enumerate distinct live
tables at every non-folded level, while exercising that extracted allocator:

- The observed owner banks allocate 4071 pages with full page granularity.
- An unaligned full 8 GiB interval crosses 1 GiB and 512 GiB boundaries and
  allocates 4108 pages, within the derived 4110-page pool.
- Restoring only the old 256-page capacity reproduces exhaustion on the same
  owner-bank case. This negative mutation leaves the allocator logic intact.

All 11 test methods and 19 compiled-C cases passed with Python optimization
and clang 19. The counting harness models table occupancy; it is not an
execution of the kernel mapper or a physical boot. The subsequent actual build and board-model observations are recorded below.
Physical boot, DMA quiescence and native peripheral acceptance remain
unverified by these tests.


## Actual build and default-path execution

A fresh ARM64 Image and all 84 modules completed on 2026-11-28 UTC. Offline
module signatures, ABI checks and retained source verification passed. The
Image stores 41,103,368 bytes and declares a 58,589,184-byte memory footprint;
the actual 16,834,560-byte pool is wholly inside permanent BSS. Its enlarged
footprint passed the existing paused load-layout check.

The actual board-model runs retained full rodata protection, 8 GiB model RAM,
eight CPUs, the same DT/initrd/root inputs and the explicit synthetic Linux
firmware handoff. Neither run used the memblock allocator option.

| Default allocator | Capacity | Actual pages used | Result |
| --- | ---: | ---: | --- |
| Previous Image | 256 | 256 | Exhausted during early memory mapping |
| Corrected Image | 4110 | 3912 | setup_arch completed and eight CPUs started |

The corrected run was stopped after the eight-CPU marker to read the live
allocator counter and rodata_full=1, then exited with QMP quit and a reaped
child. Actual occupancy is below the all-page-granular counting bound, which
conservatively includes the entire observed address span.

Longer default-profile observations also completed cpuidle initialization,
then faulted at about 2.29 guest seconds when qcom_pdc_init read the PDC
version register at offset 0x1000. QEMU deliberately rejects that unknown
version by default; its existing optional reference version is not a measured
physical value. Two longer counter-capture attempts retained their failed
receipts because the guest reset before sampling. They are not converted to
successful counter observations.

The old initrd/root image was retained only for this early-boot diagnostic.
It does not qualify the fresh signing certificate/modules in userspace, and
no native-device boot is claimed. Compact input identities and actual
observations are in [native-page-table-runtime.json](native-page-table-runtime.json).

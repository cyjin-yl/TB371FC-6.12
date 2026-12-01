# Fresh SSD controls: exact source and evidence index

The [result report](../../fresh-ssd-controls.md) separates prepared sources, synthetic consumer validation, the actual tool-image failure and later read-only observations. The final [manifest.json](manifest.json) maps every source/evidence file to its published path, byte count, SHA-256 and Git blob.

| Directory | Contents and limit |
| --- | --- |
| kernel-builder/ | Unbound source04, retained source03, focused diffs, fixture03, both actual test attempts and original receipts. Seven groups / 29 rejects pass only for the disclosed consumer fixtures. |
| tool-image04/ | Original public Dockerfile and runner, failed build, four read-only observations, exact stdout/stderr extractions and byte association. The image remains unqualified; its BuildKit record is canceled. |
| tool-image05/ | Separately reviewed bootstrap-layer Dockerfile, fixed-budget runner and stable launch receipt. No completed image result is included. |
| tools-qualification03/ | Reviewed current-instance and host-envelope consumers plus the unbound host launcher. No successful new-instance qualification is supplied. |
| provision-source/ | Reviewed source-only provision snapshot, still requiring the original successful image contract. The failed image04 receipt cannot satisfy it. |
| source-factory03/ | Reviewed public archive reconstruction producer/outer and descriptor contracts. No download, inventory or reconstruction was executed. |
| source-deployment02/ | Reviewed source installer and launcher, including the datetime and stable-stat corrections. Not executed against a new instance. |

There are 101 exact prepared inputs (1,192,427 bytes), plus the result report, this index and the final manifest. File identities and original nanosecond metadata remain unchanged. Empty log artifacts and raw carriage returns are intentional evidence, not formatting defects.

The original builder publication-list.json retains its suggested paths. Use the combined final manifest for actual published paths. The packet contains no kernel output, private signing key, Apple payload or userspace archive. None of its passing metadata or collection flags is a successful source, kernel, image or guest result.

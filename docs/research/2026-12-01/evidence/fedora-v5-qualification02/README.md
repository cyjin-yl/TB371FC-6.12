# Fedora v5 qualification attempt 02 evidence

See the [result and scope report](../../fedora-v5-qualification02.md).

This directory preserves the exact source and small raw records for the second bounded canonical-stream qualification attempt. Content qualification failed at the unchanged 1,800-second working deadline. The owned tar process was actually terminated with SIGTERM, waited and reaped, and its pidfd closed. The first attempt's historical cleanup remains unknown.

The [manifest](manifest.json) pins 11 original files (223,328 bytes), their source paths and metadata, and fixed references to already published historical evidence. The manifest describes the preparation step; the Git commit records publication.

- `source/`: the exact worker and host used.
- `actual/`: unchanged host result, terminal event and JSONL stream.
- `prerequisites/`: five actual C1 fixture/current-observation records.
- `review.json`: separate offline interpretation, preserving all original failure flags.

`actual/qualification-result.json` is a terminal event wrapper. Its `data` member contains the worker record. An accepted offline review does not make the failed content qualification pass.

No tar archive, rootfs, initramfs payload, private key, new kernel or guest result is included.

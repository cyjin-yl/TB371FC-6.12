# Direct-ABL QCA6390 early firmware (2026-12-17 UTC)

**Local, opt-in packaging candidate, not a boot-tested fix.** Reference:
TB371FC-6.12 #161, c50dc99a782bf9ca291b56a5f6f67f6f07ac544c.
That signed module artifact is not a recovery image. The attended r38b
packer lives outside this checkout; do not patch the V56 kexec loader.

At 10.67 seconds the UART requested qca/htbtfw20.tlv (-2 / ENOENT)
from the initramfs. Its /wifi-load.paths inserts hci_uart at position
15 of 28 before rootboot mounts Debian and switches root. Both files
are on the Debian root but absent from this early archive. The prior
attended r37 post-root test completed UART setup with this pair.

## Inputs and use

Use a local, authenticated extraction of Debian firmware-atheros 20250410-2.
Check the package digest against Debian's signed repository metadata; the
helper pins both individual files by size and SHA-256 but does not verify
the package or download anything. No blobs belong in Git.

- [Debian source inventory](https://sources.debian.org/data/non-free-firmware/f/firmware-nonfree/20250410-2/WHENCE) lines 4679–4685: QCA6390.
- [LICENSE.qcom](https://sources.debian.org/data/non-free-firmware/f/firmware-nonfree/20250410-2/LICENSE.qcom)
  and qca/NOTICE.txt in that distribution govern these files. This change
  distributes no firmware. Do not publish an image under the source
  project's license. Redistribution requires independent review, including
  binary-only use on Qualcomm chipsets, the agreement as a .txt file,
  preservation of notices, and the other restrictions in sections 1.1–1.3.

With this directory on the host's Python import path, explicitly call the
following after the local r38b packer has assembled its canonical entry map
and before enc() adds the trailer. Omit the call for the original image.

```python
from pathlib import Path
from qca6390_early import add_qca6390
add_qca6390(new, header, Path(extracted_debian_package) / "usr/lib/firmware/qca")
```

Require real directory entries lib and lib/firmware (not symlinks), and
canonical keys without ./ as in the inspected r38b map. Existing qca
entries or a missing or altered input are errors, not partial updates.
Leave all signed modules, insertion order, display prime, DTB, kernel,
root, boot slot and radio identity unchanged. Verify the newc round-trip
before use: exactly three extra entries, the parent directory followed
by the two unmodified files. Check the final boot image size and digest.

## Checks and remaining gate

Run python3 -B scripts/research/r34/test_qca6390_early.py and repeat
with -BO. Fixtures test packaging logic only. No device access or CI.

After a separately approved boot, require both firmware requests to
succeed and the UART setup to complete. Check configured and unconfigured
controller counts and missing options separately. The prior r37 result was
0 configured, 1 unconfigured, missing 0x02 (public address). A registered
hci0 is not acceptance. Never invent or copy another unit's address,
write controller NVM, or record a unit identifier here. Scanning and
pairing remain unverified until tested on the intended tablet.

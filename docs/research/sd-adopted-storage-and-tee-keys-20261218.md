# SD card adopted storage, FBE keys and the TEE (2026-12-18)

This note explains why a Linux boot cannot read the Android data on the SD card's
adopted partition. It also says how to get the data off safely and what a TEE-backed keyring on Linux would really need.
Facts were read on the running stock Android (root, unlocked) unless marked otherwise.
Nothing here contains keys, serials or user data.

## Layout of the card

| Part | Type | Use |
|---|---|---|
| p1 | exFAT, Android "public" volume | Linux images (`tb371fc-linux/`), logs, plain exports |
| p2 | Android metadata for p3 (vold) | |
| p3 | Android "adopted" (private) volume | `app/` (APKs moved to SD), `user/0`, `user_de/0` (their data), `media/0` |

On this tablet the adopted volume is not the primary shared storage. `/data/media/0` on the UFS is still the primary storage, and DCIM and Pictures live there. The adopted `media/0` only holds files that were copied there by hand.

## Two encryption layers

1. **Outer:** dm-crypt over the whole adopted partition. The key is `/data/misc/vold/expand_<uuid>.key`, a raw 64-byte key readable by root. Linux can open this layer with `cryptsetup` using the same cipher vold uses.
2. **Inner:** file-based encryption (fscrypt v2) on `user/0` (CE), `user_de/0` (DE) and `media/0`. The stock fstab says:

   ```
   fileencryption=aes-256-xts:aes-256-cts:v2+inlinecrypt_optimized+wrappedkey_v0
   metadata_encryption=aes-256-xts:wrappedkey_v0
   ```

   `wrappedkey_v0` means **hardware-wrapped keys**. The CE key on disk
   (`/data/misc/vold/user_keys/ce/0/current/{encrypted_key,secdiscardable,stretching,version}`) is encrypted by a Keymaster key that never leaves QSEE. That encryption is also bound to the lock-screen credential through the synthetic password (Gatekeeper).
   After unlock, the kernel only receives a key wrapped for the UFS inline crypto engine (ICE). The raw file key never exists in kernel or user memory.

**Consequence:** reading the CE key files from Linux gives nothing usable.
No Linux tool can decrypt `user/0` or `media/0` offline. "Take the key from Android and use it in Fedora" does not work on this device.
The only way to read that data is through the running, unlocked Android, which owns the keys.

## Getting data off the card (the method used)

1. Boot Android and unlock it. Use root (Magisk) in Termux.
2. Copy the plaintext out to p1 (exFAT), which any OS can read:
   ```sh
   su -c 'D=/mnt/media_rw/<p1-uuid>/android-export-YYYYMMDD; mkdir -p $D; cp -r /data/media/0/DCIM $D/'
   ```
   Do the same for adopted `media/0` folders under `/mnt/expand/<uuid>/media/0`.
3. Upload from there, either from Linux later (rclone to cloud storage) or from Termux (`pkg install rclone`).
4. Move apps whose data must survive to internal storage, or uninstall them, before repartitioning the card.
   Wiping the card destroys `app/`, `user/` and `media/` on p3 for good.

Apps on adopted storage are listed with `pm list packages -f | grep /mnt/expand/`.
Their size is the sum of `du` over `/mnt/expand/<uuid>/app/<pkg>-*` and `/mnt/expand/<uuid>/user/0/<pkg>`.
`dumpsys diskstats` did not give usable per-package numbers here.

## What a TEE-backed keyring on Linux would need

Android's protections come from QSEE (Qualcomm's TrustZone OS) trusted apps: Keymaster/KeyMint, Gatekeeper and the ICE key manager. Linux can use the same hardware in three ways, from least to most work:

| Goal | Mechanism | Status for SM8250 on 6.12 |
|---|---|---|
| fscrypt/dm with hardware-wrapped keys | blk-crypto hardware-wrapped keys + qcom ICE SCM calls (`qcom_ice` derive/import/prepare) | Upstream support landed after 6.12 (merged in later mainline releases). It covers SoCs whose TZ exposes the wrapped-key SCM calls. kona's TZ is to be probed: try the SCM `is_available` call for the ICE wrapped-key services. |
| Kernel `trusted` keys sealed by the TEE | `trusted-keys` needs a backend: TPM, OP-TEE (`tee` subsystem) or CAAM | None applies: QSEE is not OP-TEE, and there is no TPM. A QSEE backend would need a QSEECOM client and a trusted app that seals and unseals. |
| Use Android's Keymaster TA from Linux | `qcom_qseecom` (upstream only for uefisecapp on sc8280x-class) plus loading `keymaster64` from the firmware partition | Not upstream for kona. It would need a downstream-style qseecom driver and a reimplementation of the HAL's message protocol. |

A Linux session cannot reuse the Android keys: they are bound to Android's credential and synthetic password. A Linux keyring would make its own keys and seal them with the same hardware.
Until one of the rows above works, Linux on this tablet uses software keys: LUKS2 with a passphrase, or systemd-cryptenroll with FIDO2 or a PIN.
No TPM exists on this platform. The boot menu therefore makes no "measured boot" claim.

Next probe: an SCM availability check for the ICE wrapped-key services from a 6.12 kernel, read-only.
That decides whether the first row is reachable on kona.

## Lessons from clearing the card (2026-12-18)

- **One package operation at a time, and nothing else on the card.** Several things ran together:
  - a `pm uninstall` of an app with about 5 GB of data on the adopted volume
  - a 21 GB SD-to-SD copy
  - a `sha256sum` of that file
  - `pm move-package` calls

  The microSD card was saturated. installd sat in D state in `f2fs_write_checkpoint`, and system_server blocked on installd. The watchdog then restarted the framework. Every queued `pm` call failed with `Can't find service: package`.
- **After such a framework restart the adopted volume shows `unmountable`.** vold logs `DM_DEV_REMOVE failed … Device or resource busy` because the old dm-crypt mapping is still held. This is not corruption. Once installd is idle (state `S`), a normal `adb reboot` clears it: the volume goes through `checking` and comes back `mounted`, with every app.
- **`pm move-package` fails with `-6` and `Move only supported for modern cluster style installs` for some apps.** `MovePackageHelper` requires an `oat/` directory inside the app's code directory, and some installs have none. Creating an empty one fixes the move:
  ```sh
  mkdir $d/oat; chown system:install $d/oat; chmod 771 $d/oat; chcon u:object_r:apk_data_file:s0 $d/oat
  ```
  Here `$d` is `/mnt/expand/<uuid>/app/~~…/<pkg>-…`. Back up the app's `user/0` and `user_de/0` data with root first when it holds secrets, such as a TOTP app.
- **Run the queue from a host over adb, not from Termux.** Termux and its relay die when system_server restarts. Use `adb wait-for-device` and `service check package` between steps. On the workstation, adb lacked USB permission for this device, so a root adb server on another port was used:
  ```sh
  sudo env ANDROID_ADB_SERVER_PORT=5038 HOME=/root adb …
  ```

# QCA6390 public address: read-only preflight

This is not an address setter, temporary-address workaround, or systemd
service. The policy module never opens Bluetooth, reads an OEM backup,
accepts an address on a command line, or prints one. Its caller must
supply a fresh same-boot observation from the actual TB371FC UART6
controller and privately pass the explicitly configured address in
memory. No test fixture is a real public Bluetooth address.

## Fresh evidence, after the firmware-pair boot

1. Match the serdev's sysfs parent to the existing UART6 device and the
   exact QCA6390 probe. Require both firmware requests to succeed and QCA
   UART setup to complete. Enumeration or a stale log is insufficient.
2. For the matching index, query BlueZ management Read Controller Index
   List (0x0003) and Read Unconfigured Controller Index List (0x0036).
   Absence from both, presence in both, disappearance, or more than one
   matching controller is ambiguous. Do not assume hci0.
3. A configured index uses Read Controller Information (0x0004); keep
   its existing valid address. Do not override even if the configuration
   file requests a different address. Unclear/invalid readback on a
   configured index is a blocker, not an invitation to write.
4. For an unconfigured index, use Read Controller Configuration
   Information (0x0037). Supply the numeric supported/missing masks to
   the policy; it accepts exactly 0x02 in each for the reviewed board.
   Unknown flags or other missing options are not handled. Do not include
   the observed or requested address in logs, chat, process arguments,
   the initramfs, or Git. A public address must be the one assigned to
   this device or another explicitly authorized, valid assigned public
   address. The helper checks format, not ownership.

The supported and missing option bits, not the presence of an hci
sysfs node, determine whether userspace public-address configuration is
available. No fake, multicast, all-zero, broadcast, or locally
administered public address is allowed. Locally administered values are
for synthetic tests only. A random static LE address is not the public
address required here and is not a general BR/EDR replacement.

## Why no write yet (Linux v6.12.114)

- [btqca.c](https://github.com/gregkh/linux/blob/v6.12.114/drivers/bluetooth/btqca.c#L677-L706)
  compares the controller's reported address with the QCA firmware
  config default to decide whether a platform property is necessary.
- [hci_qca.c](https://github.com/gregkh/linux/blob/v6.12.114/drivers/bluetooth/hci_qca.c#L1897-L1901)
  makes QCA6390 use qca_set_bdaddr rather than the Rome NVM-tag setter.
- [hci_sync.c setup](https://github.com/gregkh/linux/blob/v6.12.114/net/bluetooth/hci_sync.c#L4827-L4866)
  applies local-bd-address from the firmware node when the quirk is set,
  before exposing the controller. It invokes the same driver callback as
  [MGMT Set Public Address](https://github.com/gregkh/linux/blob/v6.12.114/net/bluetooth/mgmt.c#L7851-L7897)
  does via [HCI config startup](https://github.com/gregkh/linux/blob/v6.12.114/net/bluetooth/hci_sync.c#L4880-L4904).
  MGMT requires the controller off; a successful MGMT command is not an
  address readback, because it queues bring-up afterward.
- [QCA callback](https://github.com/gregkh/linux/blob/v6.12.114/drivers/bluetooth/btqca.c#L936-L956)
  emits EDL_WRITE_BD_ADDR, not the Rome NVM tag opcode. This proves the
  two routes' shared behavior in host code, but it does not establish
  volatility in the controller firmware. Keep both routes disabled
  here until that property is established from reliable evidence.

If a separately approved write ever becomes appropriate, choose the
guarded MGMT route over embedding an address in DT. Recheck index,
firmware and masks immediately before the operation. After asynchronous
initialization, require configured membership and privately compare
reported address with the requested value before declaring success.
Check after another approved boot before claiming persistence, and test
scan/pairing separately. No persistent NVM write, firmware-blob change,
invented address, or automatic retry.

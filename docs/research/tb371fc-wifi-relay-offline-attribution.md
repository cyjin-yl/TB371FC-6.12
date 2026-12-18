# GENI51/Mic52: offline attribution of Wi-Fi and Relay interruptions

This is a host-only reducer for an already saved, private journal export. It does not touch the tablet, change journald retention, restart a unit, make requests, or read service definitions, credentials or networking configuration. The current boot's charging/network reliability is not established.

- Relay #17 introduced distinct registration and receive deadlines/reconnect logging in `packages/device/src/connection.ts`. The reducer attributes those messages only to an independently confirmed system/user-unit name. Actual running Relay version, service identity, and restart policy on GENI51/Mic52 remain to be read back once a verified boot is available; image naming does not establish any of them.
- The earlier R34 Wi-Fi recovery is separate: #157 verified passive scan and defined a signed module/firmware repair. Its boot/init evidence cannot certify the GENI51/Mic52 rootfs, Wi-Fi userspace, or service wiring.
- Run `python3 -B scripts/research/r34/summarize_wifi_relay_journal.py --self-test` on a host. For an already captured JSON-lines export, pass `--relay-unit <verified.service>` and redirect the private file to stdin. The reducer prints only allowlisted event names, boot ordinal and monotonic milliseconds. Never publish the raw journal (it may contain network identities or URLs). No logs or filenames are uploaded by the reducer.

## Next authorized boot acceptance

Save the exact boot image hash and identify the actual running systemd Relay unit/version. Keep one private journal segment before/during/after normal charger attachment, with same-boot monotonic markers for attachment and read-only power/data observations. Record only external-power present/absent and whether it changed; do not infer a specific PD or charging mode from attachment. Record link-state and Relay event chronology without triggering network tests or changing the connection. Existing traffic alone supplies observations; don't label an idle interval a fault.

If the reducer reports a Wi-Fi/PCIe event before a Relay receive deadline in the same boot, that is temporal correlation, not causality. A registration timeout without link evidence instead keeps name resolution, route and Relay server causes open. A register event is recovery of the Relay connection only: establish that the existing Relay session handles a normal authorized request before calling recovery verified. Separate boot ordinals cannot be ordered by monotonic timestamp. Missing logs or inaccessible service leave the result unverified; extend no retention or recovery settings silently.

### Supervisor versus transport, and independent recovery

The reducer assigns anonymous service ordinals per system unit or user/unit combination. A changed trusted journal invocation ID within the same boot is labeled `relay_new_service_invocation`; it proves a new invocation was observed, not whether a crash, operator, or watchdog started it. Reconnect messages alone are transport events. Missing invocation metadata does not prove continuity.

Optional `--health <private.jsonl>` accepts exactly `boot_id`, integer `monotonic_us`, and `event` (one of power_present, power_absent, carrier_up, carrier_down, relay_request_ok or relay_request_failed). The observation clock must be the journal boot's microsecond monotonic clock, within its observed time range; do not supply realtime, wall-clock converted, or other-clock samples. Unknown boot, out-of-range times and conflicting same-clock observations are omitted and counted. Output observations follow the journal rows; compare only within the same boot ordinal by boot_ms, with same-millisecond ordering unspecified.

Observed on the owner system: both Relay units use Restart=always and reported zero restarts while receive deadlines, socket disconnects and reconnects recurred, often together. NetworkManager and SSH were active; wlp1s0 showed carrier=1 and zero RX/TX errors in the spot snapshot, without recent selected WPA/ath11k fault messages. This supports transport reconnect over a supervisor restart in the observed window. It does not rule out transient Wi-Fi, routing, name resolution, or upstream failure, nor prove charging caused anything.

Two agents on the same WLAN, IP route, and upstream Relay service are not independent access. A backup path needs a separately verified transport/failure domain (for example local USB serial or independent wired/OOB access through an owner-managed route), plus evidence that a normal authorized diagnostic succeeds over that route while the primary path is unavailable. No failover or disruption is performed by this tool.


## Bounded same-boot GENI51 readback, 2026-12-17 06:54 UTC

Read-only test of the exact reducer at `390155ad` on one boot after
06:15 UTC. The bounded `journalctl` selection with a grep returned
newest-first: 115 strictly decreasing clock steps and no increasing
steps. The first run correctly refused 170 of 171 rows as out of order.
For the second run we verified the single boot, proved the sequence
nonincreasing, and reversed it once; we did not sort or conceal a mixed
clock. With chronological order the reducer accepted 171/171 rows, all
with trusted service invocation metadata.

- Anonymous lane A/B each showed 27 disconnects and 27 reconnect waits.
  There were 6/3 registrations, 6/3 receive deadlines, 1/1 registration
  deadlines and 20/23 socket errors. No new invocation IDs were reported.
- Pairing disconnects one-to-one in chronological order gave **one**
  matched pair within 500 ms and also one within 2 s. This window does not
  present two services dropping in lockstep despite equal totals.
  No wpa/ath11k/PCIe outage marker matched the selected patterns. Neither
  fact rules out a shared upstream transport issue, an RF problem not
  logged by these markers, or an earlier outage.
- Same boot and existing RAM update SHA still matched. No restart, flash,
  interface reset or active recovery test. No raw messages, service names,
  unit IDs, network addresses, or per-event times exported.

For a future readback, use chronological input or a bounded same-boot
monotonicity precheck like this one. A pair of related sessions on one
network is still not a verified alternate recovery path.

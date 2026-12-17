# TB371FC Tianma: observe DRM mode provenance without changing modes

2026-12-17 UTC. [Source-only debug candidate](../../mainline-port/patches/followup/0004-drm-tb371fc-observe-mode-provenance.patch).
Not in a producer, signed image, or CI workflow. No new panel or bridge
API. No DSI commands, prepare ordering, B3 value, PPS, clock, advertised
mode, or host error behavior is changed.

## Why three receipts are needed

1. **Mode word arrives at the MSM bridge.** Linux 6.12.114
   [atomic mode set](https://github.com/gregkh/linux/blob/v6.12.114/drivers/gpu/drm/drm_atomic_helper.c#L1367-L1426)
   passes the requested and adjusted modes through the bridge chain.
   [The bonded MSM master](https://github.com/gregkh/linux/blob/v6.12.114/drivers/gpu/drm/msm/dsi/dsi_manager.c#L385-L403)
   calls `msm_dsi_host_set_display_mode()` for the adjusted mode on
   both hosts when the peer exists. Each
   [host copy](https://github.com/gregkh/linux/blob/v6.12.114/drivers/gpu/drm/msm/dsi/dsi_host.c#L2507-L2524)
   destroys its old mode before duplicating; failure can leave NULL on
   that side, not a supported stale-mode fallback. The manager's
   callback is void and does not act on those results. Our debug site
   records both, without skipping either or changing that behavior.
2. **New CRTC state is still available immediately before prepare.**
   [Panel bridge `atomic_pre_enable`](https://github.com/gregkh/linux/blob/v6.12.114/drivers/gpu/drm/bridge/panel.c#L111-L129)
   uses the atomic state to find the new CRTC, then calls
   `drm_panel_prepare(panel)`. The observation reads only the **new**
   CRTC state on this board and panel at that existing callsite. It
   does not read the global active state or substitute the old one. The
   old self-refresh guard and the panel-call ABI are untouched.
3. **Tianma still consumes the probe cache.** The exact reconstructed
   panel file `fcc049d64947c73526d85f6637fda158fd2f7e8312b03f4a8f659432fe8a48bf`
   matches the preserved Mic54 file. It sets `pinfo->vrefresh` only at
   probe, from the preferred mode or initial DT opt-in, and later
   passes that value to the Tianma selector. The
   [6.12.114 prepare API](https://github.com/gregkh/linux/blob/v6.12.114/include/drm/drm_panel.h#L84-L94)
   has no mode parameter. Logging the cached value at prepare entry
   does not prove prepare completes or any command reaches the panel.

Use the verified local tree if preparing a future candidate. The
manager and generic panel-bridge preimages in this patch are the
**upstream v6.12.114 tag files**, not a claim to have read them back
from a compiled Mic54 image. The panel preimage is reconstructed from
ICC operations 2, 22 and 25; operation 39 changes only Kconfig. All
three full before/after hashes are in the checker. The fixed-mode
GENI51 2944×1840@120 readback (858540 kHz for both reported state values)
is a baseline, not a mode transition or one of these receipts.

The known Tianma 60 and 120 modes have the same 858540 kHz clock and
the same B3 class, but different vertical porch/total. Neither a clock
match, a rounded rate, a B3 class match, nor active scanout is evidence
that the new mode selected a panel setting. This observer only checks
class equivalence; it neither reads back B3 nor qualifies a new rate.

## Evidence contract

For a future separately approved diagnostic image with dynamic debug
available, scope debug capture to these three board-filtered sites
only. Normal logging is disabled by default, and none of the patch
should be placed in the default producer. Preserve just one ordered
capture window, from one boot and one deliberate atomic commit, with no
known logging drops or overlapping display work:

1. `TB371FC_MODE_SET`: requested/adjusted timing and both link copy statuses.
2. `TB371FC_MODE_PRE`: the matching new, active CRTC state before prepare.
3. `TB371FC_MODE_PANEL`: Tianma prepare entry and its probe-origin value.

The receipt is not an authenticity check on arbitrary text. It must
come from the exact diagnostic image and a controlled window. A missing
or repeated marker, wrong order, absent peer, nonzero copy status,
wrong timing, inactive or old state, nonbonded prepare, or log loss
cannot fill a missing stage. An optional separate active-mode readback
is reported independently. With all three valid markers the result is
`host-and-bridge-proven-panel-probe-only`, **not** runtime panel mode
consumption, B3 programming, 60/144 acceptance, or a touch root cause.

```sh
python3 -B scripts/research/display/tb371fc_mode_provenance.py --source-tree /path/to/reference --tree-kind reference
python3 -B scripts/research/display/test_tb371fc_mode_provenance.py --diagnostic-tree /path/to/patched-source
python3 -B scripts/research/display/tb371fc_mode_provenance.py admitted-window.log
```

The second command compiles only the three extracted callback functions
against host mocks after all three after-image hashes match. Both
normal and optimized Python passed 12 evidence tests and 10 compiled
mock cases. Cases include both asymmetric copy failures, no peer, no
new CRTC state, an unchanged self-refresh skip, another board with no
logging, and preserved regulator/init failure behavior. Patch apply and
reverse yielded the exact file sets. No kernel was built or booted and
no live mode change was performed. A future functional mode consumer
would need an explicit board-owned, commit-scoped mode handoff, separate
from this diagnostic and with its own return/ordering and hardware proof.

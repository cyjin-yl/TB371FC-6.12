# r36: Debian/GNOME on the SD root image — display findings (2026-12-16)

Status: **open, to be fixed**. Everything below was observed on the real
TB371FC with `recovery_a` = r36 (kernel `6.12.114-tb371fc-icc1`, cohort run
49903067663 attempt 2) and the Debian 13 / GNOME 48 (mutter 48.7) root image
loop-mounted from the microSD. Inferences are marked as such.

## What works

- initramfs -> `switch_root` -> systemd; `systemctl is-system-running` = `running`.
- `gdm3`, `NetworkManager`, `mcp-relay` active; `gnome-shell` runs as the
  autologin user on tty2; `rtc0` and `hci0` exist; root shell on `ttyGS0`.

## Observed display problems, in order

1. **Atomic `E2BIG` flood** (`Page flip failed: drmModeAtomicCommit: E2BIG`).
   Gone after `MUTTER_DEBUG_USE_KMS_MODIFIERS=0` in `/etc/environment` and a
   GDM restart. Same class of failure as Weston, which needed
   `WESTON_DISABLE_GBM_MODIFIERS=1` (see the r34 Weston smoke notes).
2. **Shell visible but the panel flashes black** at 1840x2944@120, with
   `dsi_err_worker: status=5` / `status=25` roughly every 10 s.
3. **Switching to the 60 Hz mode** (`ApplyMonitorsConfig`, vtotal 4100) made
   the panel fully black: `dpu ... vblank timeout`,
   `wait for commit done returned -110`. Do not use the 60 Hz mode for now.
4. Back to 120 Hz, `MUTTER_DEBUG_DISABLE_HW_CURSORS=1`, GDM restart: still
   black, and the kernel oopsed:

   ```
   msm_dsi_phy ae94400.phy: Runtime PM usage count underflow!
   Internal error: synchronous external abort: 0000000096000010 [#1] PREEMPT SMP
   CPU: 2 UID: 1000 PID: 2109 Comm: KMS thread Tainted: G   M    W
   pc : dpu_reg_read+0x8/0x10 [msm]
   lr : dpu_hw_intf_get_line_count+0x18/0x34 [msm]
   Call trace:
    dpu_reg_read
    dpu_encoder_phys_vid_get_line_count
    dpu_encoder_get_linecount
    dpu_crtc_get_scanout_position
    drm_crtc_vblank_helper_get_vblank_timestamp_internal
    drm_update_vblank_count
    drm_vblank_disable_and_save
    drm_crtc_vblank_off
    dpu_crtc_disable
    disable_outputs
    drm_atomic_helper_commit_modeset_disables
   ```

   The KMS thread then exited with IRQs disabled / `preempt_count 3`; a later
   `PowerSaveMode` DBus call hung. Full dmesg of that boot is kept inside the
   root image at `/var/log/tb371fc-r36-oops-dmesg.txt`.

## Reading (inference, not yet verified)

- The abort is an MMIO read of the INTF line counter while the DPU/INTF
  register clocks are off: `dpu_crtc_disable -> drm_crtc_vblank_off` asks for
  a scanout position after the encoder has already been powered down. The DSI
  PHY runtime-PM underflow just before it says the enable/disable accounting
  was already unbalanced by the earlier failed commits (item 3).
- `clk_ignore_unused pd_ignore_unused` do not protect clocks that a driver
  explicitly gates through runtime PM.
- Weston survived because it drove one primary plane with steady flips and
  was never asked to do a full modeset-disable on this panel.

## To fix (kernel side, via source patch + CI cohort, not on-device hacks)

1. Guard `dpu_encoder_phys_vid_get_line_count` / `dpu_crtc_get_scanout_position`
   against a powered-down INTF (check enable state / runtime-PM active before
   `dpu_reg_read`); compare with newer mainline for an existing fix.
2. Find the DSI PHY runtime-PM imbalance on the failed-commit path.
3. Decode `dsi_err_worker` status 5 / 25 (FIFO underflow vs. PLL unlock bits)
   and check the 120 Hz video-mode timing and the 60 Hz mode in the panel
   driver; the 60 Hz mode currently never produces a vblank.
4. Until then: keep GNOME on 120 Hz, modifiers off, HW cursors off, and avoid
   anything that disables the CRTC (DPMS off, mode switches, GDM restarts
   after a failed commit) — reboot instead.

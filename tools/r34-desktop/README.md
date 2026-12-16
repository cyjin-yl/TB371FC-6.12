# R34 desktop smoke test

The physical R34 diagnostic session registered DSI-1 at 2944×1840, a DRM render node, and Novatek touchscreen and pen input devices. This is not evidence of a working desktop or touch events. Keep that diagnostic image unchanged.

Prepare a separate aarch64 Linux rootfs (for example an existing Debian or Alpine rootfs with DRM-enabled Weston, libinput, a working libseat/logind session, and the `weston-simple-touch` example). For GL, add the board-compatible Mesa DRM/GBM/EGL drivers. The test intentionally does not install packages, enable services, mount storage, reboot, or alter a partition. Use a local unprivileged VT that owns the seat and a second console under the same user for the client.

1. Run `sh weston-smoke.sh preflight pixman`. This checks prerequisites; it does not start a compositor or prove touch.
2. Run `sh weston-smoke.sh launch pixman` from the local VT. Keep the Weston process in the foreground; stop it normally when done. Verify a stable 2944×1840 desktop, and start the example in the second session with `WAYLAND_DISPLAY=wayland-tb371fc-smoke weston-simple-touch`. Check taps in all four quadrants and a continuous drag visually. Do not record raw input events.
3. Stop the pixman session and try `launch gl` using the same procedure. Record the EGL renderer name and whether it actually used the Adreno GPU; llvmpipe is not GPU evidence. If GL fails, retain the pixman result and report EGL/GBM separately. Pen presence does not by itself establish pressure, hover, or orientation.

Record the rootfs/package versions, exact kernel/DTB, renderer, output mode, and the above visual checks. Do not expose a Wayland socket on the network. The host-side `sh -n` passed; neither renderer nor input behavior has yet been run on the board from this candidate.

Reference: [Weston standalone DRM/evdev and renderer configuration](https://wayland.pages.freedesktop.org/weston/toc/running-weston.html).

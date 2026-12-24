// SPDX-License-Identifier: AGPL-3.0-only
// TB371FC: hardware video decode through the Venus V4L2 decoder.
// Firefox probes /dev/video* with v4l2test; Venus passes (H264, HEVC, VP9).
// Without force-enabled, Firefox keeps V4L2 decode off on unknown GPUs and
// decodes in software in the RDD process (one core at ~95% for 4K).
pref("media.hardware-video-decoding.force-enabled", true);
// HEVC on Linux is hardware-only in Firefox; Venus decodes it, so sites
// that offer HEVC 4K (Bilibili) can use it.
pref("media.hevc.enabled", true);
// Venus has no AV1 decoder. With AV1 off, sites fall back to HEVC/H.264/VP9,
// which decode in hardware instead of dav1d on the CPU.
pref("media.av1.enabled", false);

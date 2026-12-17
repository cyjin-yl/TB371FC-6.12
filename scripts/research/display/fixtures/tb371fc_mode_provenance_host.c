// SPDX-License-Identifier: GPL-2.0-only
/* Fixed-source callback harness. No DRM/ioctl, driver load, or hardware I/O. */
#include <assert.h>
#include <errno.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#ifdef NDEBUG
#error Fixture assertions must be enabled
#endif

struct drm_display_mode {
	const char *name;
	int hz, clock, hdisplay, hsync_start, hsync_end, htotal;
	int vdisplay, vsync_start, vsync_end, vtotal;
	unsigned int type, flags;
	int hskew, vscan;
};
#define DRM_MODE_FMT "\"%s\": %d %d %d %d %d %d %d %d %d %d 0x%x 0x%x"
#define DRM_MODE_ARG(m)                                                       \
	(m)->name, (m)->hz, (m)->clock,                                          \
	(m)->hdisplay, (m)->hsync_start, (m)->hsync_end, (m)->htotal,             \
	(m)->vdisplay, (m)->vsync_start, (m)->vsync_end, (m)->vtotal,             \
	(m)->type, (m)->flags

struct of_node { bool tianma; };
struct device { struct of_node *of_node; };
struct platform_device { struct device dev; };
struct mipi_dsi_host { int id; };
struct msm_dsi { struct platform_device *pdev; struct mipi_dsi_host *host; };
struct drm_panel { struct device *dev; };
struct drm_encoder { int dummy; };
struct drm_crtc { int dummy; };
struct drm_bridge { struct drm_encoder *encoder; };
struct panel_bridge { struct drm_panel *panel; };
struct drm_crtc_state {
	bool self_refresh_active, active, enable;
	struct drm_display_mode mode, adjusted_mode;
};
struct drm_atomic_state { int dummy; };
struct drm_bridge_state { struct { struct drm_atomic_state *state; } base; };
struct panel_info;
struct panel_desc { int (*init_sequence)(struct panel_info *pinfo); };
struct panel_info {
	struct drm_panel panel;
	void *dsi[2];
	const struct panel_desc *desc;
	unsigned int vrefresh;
	void *vddio;
};

static struct drm_atomic_state atomic_state;
static struct drm_crtc_state old_state, new_state;
static struct drm_crtc crtc;
static struct drm_encoder encoder;
static struct of_node node = { true };
static struct device panel_dev = { &node };
static struct platform_device dsi_pdev = { { &node } };
static struct mipi_dsi_host host[] = {{0}, {1}};
static struct msm_dsi dsi[] = {{&dsi_pdev, &host[0]}, {&dsi_pdev, &host[1]}};
static struct panel_info pinfo;
static struct panel_bridge wrapper = { &pinfo.panel };

static bool machine_matches = true, bonded = true, peer_present = true, missing_state;
static int host_rc, peer_rc, power_rc, init_rc, actual_panel_rc, calls[2], life_order;

#define DSI_MAX 2
#define IS_BONDED_DSI() bonded
#define IS_MASTER_DSI_LINK(id) ((id) == 1)
#define DBG(...) ((void)0)
#define dev_dbg(dev, ...) do { assert(dev); printf(__VA_ARGS__); } while (0)
#define dev_err(dev, ...) do { assert(dev); } while (0)

static int dsi_mgr_bridge_get_id(struct drm_bridge *bridge) { assert(bridge); return 1; }
static struct msm_dsi *dsi_mgr_get_dsi(int id) { return &dsi[id]; }
static struct msm_dsi *dsi_mgr_get_other_dsi(int id)
{
	return peer_present ? &dsi[(id + 1) % DSI_MAX] : NULL;
}
static int msm_dsi_host_set_display_mode(struct mipi_dsi_host *link,
					const struct drm_display_mode *mode)
{
	assert(mode == &new_state.adjusted_mode);
	/* Even a failed primary copy must not change the peer call policy. */
	if (link->id == 0)
		assert(calls[1] == 1);
	calls[link->id]++;
	return link->id == 1 ? host_rc : peer_rc;
}
static bool of_machine_is_compatible(const char *name)
{
	assert(!strcmp(name, "lenovo,tb371fc"));
	return machine_matches;
}
static bool of_device_is_compatible(const struct of_node *of, const char *name)
{
	assert(!strcmp(name, "lenovo,tb371fc-tianma-nt36532"));
	return of->tianma;
}
static struct panel_bridge *drm_bridge_to_panel_bridge(struct drm_bridge *bridge)
{
	assert(bridge->encoder == &encoder);
	return &wrapper;
}
static struct drm_crtc *drm_atomic_get_new_crtc_for_encoder(struct drm_atomic_state *state,
							   struct drm_encoder *enc)
{
	assert(state == &atomic_state && enc == &encoder);
	return &crtc;
}
static struct drm_crtc_state *drm_atomic_get_old_crtc_state(struct drm_atomic_state *state,
							   struct drm_crtc *c)
{
	assert(state == &atomic_state && c == &crtc);
	return &old_state;
}
static struct drm_crtc_state *drm_atomic_get_new_crtc_state(struct drm_atomic_state *state,
							   struct drm_crtc *c)
{
	assert(state == &atomic_state && c == &crtc);
	return missing_state ? NULL : &new_state;
}
static struct panel_info *to_panel_info(struct drm_panel *panel)
{
	assert(panel == &pinfo.panel);
	return &pinfo;
}
static int regulator_enable(void *reg)
{
	assert(reg == &pinfo && life_order == 0);
	life_order = 1;
	return power_rc;
}
static void nt36523_reset(struct panel_info *info)
{
	assert(info == &pinfo && life_order == 1);
	life_order = 12;
}
static int init(struct panel_info *info)
{
	assert(info == &pinfo && life_order == 12);
	life_order = 123;
	return init_rc;
}
static void regulator_disable(void *reg)
{
	assert(reg == &pinfo && life_order == 123);
	life_order = 1234;
}
static const struct panel_desc tb371fc_tianma_desc = { init };
static const struct panel_desc other_desc = { init };
static int nt36523_prepare(struct drm_panel *panel);
static void drm_panel_prepare(struct drm_panel *panel) { actual_panel_rc = nt36523_prepare(panel); }

#include "drm-mode-provenance.inc"

static struct drm_display_mode synthetic_mode(int hz)
{
	int vfp = hz == 60 ? 2076 : 26;
	int vtotal = 1840 + vfp + 2 + 182;
	struct drm_display_mode v = {
		"2944x1840", hz, 3490 * vtotal * hz / 1000,
		2944, 3346, 3370, 3490, 1840, 1840 + vfp,
		1842 + vfp, vtotal, 0x40, 0, 0, 0,
	};
	return v;
}

int main(int argc, char **argv)
{
	assert(argc == 2);
	const char *test = argv[1];
	struct drm_bridge bridge = { &encoder };
	struct drm_bridge_state state = { { &atomic_state } };
	new_state.active = new_state.enable = true;
	new_state.mode = synthetic_mode(!strcmp(test, "60") ? 60 : 144);
	new_state.adjusted_mode = new_state.mode;
	if (!strcmp(test, "host-fail"))
		host_rc = -ENOMEM;
	if (!strcmp(test, "peer-fail"))
		peer_rc = -ENOMEM;
	if (!strcmp(test, "no-peer"))
		peer_present = false;
	if (!strcmp(test, "no-new-crtc"))
		missing_state = true;
	if (!strcmp(test, "self-refresh"))
		old_state.self_refresh_active = true;
	if (!strcmp(test, "init-fail"))
		init_rc = -EIO;
	if (!strcmp(test, "power-fail"))
		power_rc = -EPERM;
	if (!strcmp(test, "other-board"))
		machine_matches = false;
	pinfo = (struct panel_info){
		.panel = { &panel_dev },
		.dsi = { &host[0], &host[1] },
		.desc = machine_matches ? &tb371fc_tianma_desc : &other_desc,
		.vrefresh = 120, .vddio = &pinfo,
	};

	dsi_mgr_bridge_mode_set(&bridge, &new_state.mode, &new_state.adjusted_mode);
	panel_bridge_atomic_pre_enable(&bridge, &state);
	assert(calls[1] == 1 && calls[0] == peer_present);
	assert(life_order == (old_state.self_refresh_active ? 0 :
			      (power_rc ? 1 : init_rc ? 1234 : 123)));
	assert(actual_panel_rc == (power_rc ? power_rc : init_rc));
	return 0;
}

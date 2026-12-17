// SPDX-License-Identifier: GPL-2.0-only
/* All packets below are synthetic, not captured on this tablet. */
#include "tb371fc-ctn730-telemetry.h"

#ifdef CTN730_LINKLESS_CHECK
/* Exercise the real reducer without libc, syscalls, or device callbacks. */
int review_frame(struct ctn730_telemetry *s, const u8 *frame, size_t length)
{
	ctn730_telemetry_init(s);
	return ctn730_telemetry_feed(s, frame, length);
}
#else
#include <assert.h>
#include <stdio.h>

#define feed(s, ...) \
	ctn730_telemetry_feed(s, (const u8[]){__VA_ARGS__}, sizeof((const u8[]){__VA_ARGS__}))

static void detect(struct ctn730_telemetry *s)
{
	assert(!feed(s, 0x92, 8, 0, 0, 0, 0, 0, 0, 0, 0));
	assert(s->presence == CTN730_PRESENCE_DETECTED);
	assert(s->percent == -1 && s->charge == CTN730_CHARGE_UNKNOWN);
}

static void init(struct ctn730_telemetry *s)
{
	ctn730_telemetry_init(s);
	assert(s->presence == CTN730_PRESENCE_UNKNOWN && s->percent == -1);
	assert(s->charge == CTN730_CHARGE_UNKNOWN && !s->normal_session);
	assert(!feed(s, 0x80, 3, 0, 0x10, 0x41));
	assert(s->normal_session);
}

static void mapping(void)
{
	struct ctn730_telemetry s;

	init(&s);
	/* Negotiated detection, charging, and cached level are separate events. */
	assert(!feed(&s, 0x50, 1, 0));
	assert(!feed(&s, 0x94, 1, 0));
	assert(s.presence == CTN730_PRESENCE_UNKNOWN && s.charge == CTN730_CHARGE_UNKNOWN);
	detect(&s);
	assert(!feed(&s, 0x94, 1, 0));
	assert(!feed(&s, 0x95, 1, 90));
	assert(s.charge == CTN730_CHARGE_REPORTED_CHARGING && s.percent == 90);
	assert(!feed(&s, 0x94, 1, 1));
	assert(s.charge == CTN730_CHARGE_REPORTED_FULL);
	assert(!feed(&s, 0x94, 1, 2));
	assert(s.charge == CTN730_CHARGE_REPORTED_STOPPED);
	assert(!feed(&s, 0x92, 1, 2));
	assert(s.presence == CTN730_PRESENCE_DETACHED);
	assert(s.percent == -1 && s.charge == CTN730_CHARGE_UNKNOWN);
	assert(!feed(&s, 0x95, 1, 90));
	assert(s.percent == -1);
}

static void reject(void)
{
	struct ctn730_telemetry s;

	init(&s);
	assert(feed(&s, 0x92, 1, 0) == -EPROTO);
	assert(feed(&s, 0x95, 2, 90) == -EMSGSIZE);
	assert(feed(&s, 0x95, 0) == -EPROTO);
	assert(feed(&s, 0x95, 1, 90, 0) == -EMSGSIZE);
	for (u8 code = 1; code <= 5; ++code) {
		if (code == 2)
			continue;
		assert(!feed(&s, 0x92, 1, code));
		assert(!feed(&s, 0x94, 1, 0));
		assert(s.presence == CTN730_PRESENCE_UNKNOWN);
		assert(s.percent == -1 && s.charge == CTN730_CHARGE_UNKNOWN);
	}
	detect(&s);
	assert(!feed(&s, 0x95, 1, 100) && s.percent == 100);
	assert(!feed(&s, 0x95, 1, 101) && s.percent == -1);
	assert(!feed(&s, 0x95, 1, 0xff) && s.percent == -1);
	assert(!feed(&s, 0x94, 1, 0xff) && s.charge == CTN730_CHARGE_UNKNOWN);
}

static void fault_boundary(void)
{
	struct ctn730_telemetry s;

	init(&s);
	detect(&s);
	assert(!feed(&s, 0x94, 1, 0));
	assert(!feed(&s, 0x91, 1, 1));
	assert(s.overtemp_reported && s.charge == CTN730_CHARGE_REPORTED_STOPPED);
	assert(!feed(&s, 0x94, 1, 0));
	assert(s.charge == CTN730_CHARGE_REPORTED_STOPPED);
	assert(!feed(&s, 0x80, 2, 1, 0));
	assert(!s.normal_session && s.overtemp_reported && s.percent == -1);
	assert(s.presence == CTN730_PRESENCE_UNKNOWN && s.charge == CTN730_CHARGE_UNKNOWN);
	assert(!feed(&s, 0x92, 8, 0, 0, 0, 0, 0, 0, 0, 0));
	assert(s.presence == CTN730_PRESENCE_UNKNOWN);
	assert(!feed(&s, 0x80, 3, 0, 0x10, 0x41));
	assert(s.normal_session && !s.overtemp_reported);
	detect(&s);
	assert(!feed(&s, 0x94, 1, 0) && s.charge == CTN730_CHARGE_REPORTED_CHARGING);
}

int main(void)
{
	mapping();
	reject();
	fault_boundary();
	puts("PASS: CTN730 frame review (synthetic; no hardware/power control)");
	return 0;
}
#endif

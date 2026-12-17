/* SPDX-License-Identifier: GPL-2.0-only */
/*
 * Offline interpretation of framed TB371FC CTN730 reports. Not a transport,
 * charging policy, or a replacement for the firmware's electrical protection.
 * An absent or unqualified report can never energize anything through this API.
 */
#ifndef _TB371FC_CTN730_TELEMETRY_H
#define _TB371FC_CTN730_TELEMETRY_H

#include "tb371fc-ctn730-proto.h"

enum ctn730_presence {
	CTN730_PRESENCE_UNKNOWN,
	CTN730_PRESENCE_DETACHED,
	CTN730_PRESENCE_DETECTED,
};

enum ctn730_charge {
	CTN730_CHARGE_UNKNOWN,
	CTN730_CHARGE_REPORTED_CHARGING,
	CTN730_CHARGE_REPORTED_FULL,
	CTN730_CHARGE_REPORTED_STOPPED,
};

struct ctn730_telemetry {
	enum ctn730_presence presence;
	enum ctn730_charge charge;
	int percent;	/* -1: not reported for this detected pen */
	bool normal_session;
	bool overtemp_reported;
};

static inline void ctn730_forget_pen(struct ctn730_telemetry *s,
				    enum ctn730_presence presence)
{
	s->presence = presence;
	s->charge = CTN730_CHARGE_UNKNOWN;
	s->percent = -1;
}

static inline void ctn730_telemetry_init(struct ctn730_telemetry *s)
{
	ctn730_forget_pen(s, CTN730_PRESENCE_UNKNOWN);
	s->normal_session = false;
	s->overtemp_reported = false;
}

/* Input is a complete existing frame, not a request to poll or send. */
static inline int ctn730_telemetry_feed(struct ctn730_telemetry *s,
				       const u8 *frame, size_t size)
{
	struct ctn730_decoded_msg m;
	int err;

	if (!s || !frame)
		return -EINVAL;
	if (size < CTN730_HDR_LEN || size != CTN730_HDR_LEN + (size_t)frame[1])
		return -EMSGSIZE;

	err = ctn730_decode_frame(frame, frame + CTN730_HDR_LEN,
				  size - CTN730_HDR_LEN, &m);
	if (err)
		return err;
	if (m.kind == CTN730_KIND_EVT_RESET) {
		ctn730_forget_pen(s, CTN730_PRESENCE_UNKNOWN);
		/* Normal reset carries mode plus the two version bytes. */
		s->normal_session = m.len >= 3 &&
				    m.status_or_code == CTN730_RESET_MODE_NORMAL;
		if (s->normal_session)
			s->overtemp_reported = false;
		return 0;
	}
	if (!s->normal_session)
		return 0;

	switch (m.kind) {
	case CTN730_KIND_EVT_DEVICE_STATE:
		if (m.status_or_code == 0) {
			/* Stock considers 0 detected and then consumes a 7-byte UID.
			 * Check the length, but do not retain or expose its bytes.
			 */
			if (m.len < 8)
				return -EPROTO;
			ctn730_forget_pen(s, CTN730_PRESENCE_DETECTED);
		} else if (m.status_or_code == 2) {
			ctn730_forget_pen(s, CTN730_PRESENCE_DETACHED);
		} else {
			/* Deactivation/mismatch/transient dock are not charge proof. */
			ctn730_forget_pen(s, CTN730_PRESENCE_UNKNOWN);
		}
		return 0;
	case CTN730_KIND_EVT_CHG_STOPPED:
		s->overtemp_reported |= m.overtemp;
		/* Stop is not a GPIO operation here. */
		s->charge = s->presence == CTN730_PRESENCE_DETECTED ?
			CTN730_CHARGE_REPORTED_STOPPED : CTN730_CHARGE_UNKNOWN;
		return 0;
	case CTN730_KIND_EVT_CHARGE_STATE:
		if (s->presence != CTN730_PRESENCE_DETECTED)
			return 0;
		if (s->overtemp_reported || m.status_or_code == 2)
			s->charge = CTN730_CHARGE_REPORTED_STOPPED;
		else if (m.status_or_code == 0)
			s->charge = CTN730_CHARGE_REPORTED_CHARGING;
		else if (m.status_or_code == 1)
			s->charge = CTN730_CHARGE_REPORTED_FULL;
		else
			s->charge = CTN730_CHARGE_UNKNOWN;
		return 0;
	case CTN730_KIND_EVT_BATTERY_LEVEL:
		if (s->presence == CTN730_PRESENCE_DETECTED)
			s->percent = m.battery_level >= 0 && m.battery_level <= 100 ?
				     m.battery_level : -1;
		return 0;
	default:
		/* Command acknowledgements, including ENABLE OK, are not telemetry. */
		return 0;
	}
}

#endif

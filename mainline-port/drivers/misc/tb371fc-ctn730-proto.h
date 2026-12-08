/* SPDX-License-Identifier: GPL-2.0-only */
/*
 * NXP CTN730 WLC-HCI (Wireless Charging Host Control Interface) wire framing
 * and AP500U stylus charging state constants for Lenovo TB371FC (SE1 @ 0x28).
 *
 * Extracted via read-only disassembly of stock boot_a ctn730 driver functions
 * (`ctn730_dev_irq_handler`, `ctn730_parse_message`, `ctn730_i2c_send`,
 * `ctn730_dev_hard_reset`) and cross-checked against live safe sysfs attributes
 * (`version=1041`, `attached`, `charge_state`, `status`, `enable`, `level`).
 *
 * Dual-use header: builds identically inside Linux 6.12 kernel modules and
 * freestanding ISO C11 host unit tests (`-std=c11 -Wall -Wextra -Werror`).
 * Intentionally omits firmware-flash write and factory BIST/`cn_test` builders.
 */

#ifndef _TB371FC_CTN730_PROTO_H
#define _TB371FC_CTN730_PROTO_H

#ifdef __KERNEL__
#include <linux/errno.h>
#include <linux/types.h>
#else
#include <errno.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
typedef uint8_t u8;
typedef uint16_t u16;
typedef uint32_t u32;
typedef uint64_t u64;
#endif

#define CTN730_I2C_ADDR			0x28
#define CTN730_HDR_LEN			2
#define CTN730_MAX_PAYLOAD_LEN		255
#define CTN730_MAX_FRAME_LEN		(CTN730_HDR_LEN + CTN730_MAX_PAYLOAD_LEN)

/* Message type field in header byte 0 bits [7:6]. */
#define CTN730_MT_MASK			0xc0u
#define CTN730_INS_MASK			0x3fu
#define CTN730_MT_CMD			0x00u	/* Host -> CTN730 command */
#define CTN730_MT_RSP			0x40u	/* CTN730 -> Host response */
#define CTN730_MT_EVT			0x80u	/* CTN730 -> Host unsolicited event */

#define CTN730_MAKE_HDR(mt, ins)	((u8)(((mt) & CTN730_MT_MASK) | ((ins) & CTN730_INS_MASK)))
#define CTN730_GET_MT(hdr)		((u8)((hdr) & CTN730_MT_MASK))
#define CTN730_GET_INS(hdr)		((u8)((hdr) & CTN730_INS_MASK))

/* Verified 6-bit instruction opcodes from stock RSP/EVT switch tables. */
#define CTN730_INS_HOST_CTRL_RESET			0x00u
#define CTN730_INS_HOST_CTRL_DL_OPEN_SESSION		0x03u
#define CTN730_INS_HOST_CTRL_DL_COMMIT_SESSION		0x04u
#define CTN730_INS_HOST_CTRL_DL_WRITE_FLASH		0x05u
#define CTN730_INS_HOST_CTRL_BIST			0x06u
#define CTN730_INS_HOST_CTRL_WRITE_SESSION_PARAM	0x07u
#define CTN730_INS_CHG_ENABLE				0x10u
#define CTN730_INS_CHG_DISABLE				0x11u
#define CTN730_INS_CHG_DEVICE_STATE			0x12u
#define CTN730_INS_CHG_CHARGE_STATE			0x14u
#define CTN730_INS_CHG_BATTERY_LEVEL			0x15u
#define CTN730_INS_APP_CTRL_CHN_ENABLE			0x20u
#define CTN730_INS_APP_CTRL_CHN_DISABLE			0x21u
#define CTN730_INS_APP_CTRL_CHN_STATE			0x22u
#define CTN730_INS_APP_CTRL_CHN_SEND_DATA		0x23u
#define CTN730_INS_APP_CTRL_CHN_RECEIVE_DATA		0x24u

/* Verified host driver timings (milliseconds). */
#define CTN730_CHG_ENABLE_DEFAULT_PERIOD_MS	500u	/* 0x01f4 LE16 */
#define CTN730_HARD_RESET_LOW_MS		2000u	/* ven_gpio LOW hold */
#define CTN730_WAKEUP_HOLD_MS			10000u	/* pm_wakeup_ws_event */
#define CTN730_RESUME_SETTLE_MS			50u	/* post-suspend IRQ delay */
#define CTN730_ENOTCONN_RETRY_MS		1u	/* single retry on -107 */
#define CTN730_STUCK_STATE4_TIMEOUT_MS		300u	/* EVT 0x92 {0x04} guard */

/* Decoded event payloads. */
#define CTN730_RESET_MODE_NORMAL		0x00u
#define CTN730_RESET_MODE_DOWNLOAD		0x01u
#define CTN730_RESET_MODE_FAULT			0x02u

#define CTN730_CHG_STOP_NORMAL			0x00u
#define CTN730_CHG_STOP_OVERTEMP		0x01u

#define CTN730_DEV_STATE_STUCK_RESET_CODE	0x04u
#define CTN730_BATTERY_LEVEL_UNKNOWN_RAW	0xffu

enum ctn730_decoded_kind {
	CTN730_KIND_UNKNOWN = 0,
	CTN730_KIND_RSP_STATUS,
	CTN730_KIND_EVT_RESET,
	CTN730_KIND_EVT_CHG_STOPPED,
	CTN730_KIND_EVT_DEVICE_STATE,
	CTN730_KIND_EVT_CHARGE_STATE,
	CTN730_KIND_EVT_BATTERY_LEVEL,
	CTN730_KIND_EVT_APP_CHN_STATE,
	CTN730_KIND_EVT_APP_CHN_TX_DONE,
	CTN730_KIND_EVT_APP_CHN_RX_DATA,
};

struct ctn730_decoded_msg {
	u8 mt;
	u8 ins;
	u8 len;
	enum ctn730_decoded_kind kind;
	u8 status_or_code;
	int battery_level;	/* 0..100, or -1 if raw == 0xff */
	bool overtemp;
	bool app_chn_more_data;
	bool is_stuck_state4_candidate;
};

/* Safe non-destructive TX command builders (return frame byte count or < 0). */
static inline int ctn730_build_soft_reset(u8 out[3])
{
	if (!out)
		return -EINVAL;
	out[0] = CTN730_MAKE_HDR(CTN730_MT_CMD, CTN730_INS_HOST_CTRL_RESET);
	out[1] = 0x01;
	out[2] = 0x00;
	return 3;
}

static inline int ctn730_build_chg_enable(u8 out[4], u16 period_ms)
{
	if (!out || period_ms == 0)
		return -EINVAL;
	out[0] = CTN730_MAKE_HDR(CTN730_MT_CMD, CTN730_INS_CHG_ENABLE);
	out[1] = 0x02;
	out[2] = (u8)(period_ms & 0xffu);
	out[3] = (u8)((period_ms >> 8) & 0xffu);
	return 4;
}

static inline int ctn730_build_chg_disable(u8 out[2])
{
	if (!out)
		return -EINVAL;
	out[0] = CTN730_MAKE_HDR(CTN730_MT_CMD, CTN730_INS_CHG_DISABLE);
	out[1] = 0x00;
	return 2;
}

static inline int ctn730_build_charging_info_cfg(u8 out[4], bool enable)
{
	if (!out)
		return -EINVAL;
	out[0] = CTN730_MAKE_HDR(CTN730_MT_CMD, CTN730_INS_HOST_CTRL_WRITE_SESSION_PARAM);
	out[1] = 0x02;
	out[2] = 0x00;
	out[3] = enable ? 0x01 : 0x00;
	return 4;
}

static inline int ctn730_build_app_chn_enable(u8 out[2])
{
	if (!out)
		return -EINVAL;
	out[0] = CTN730_MAKE_HDR(CTN730_MT_CMD, CTN730_INS_APP_CTRL_CHN_ENABLE);
	out[1] = 0x00;
	return 2;
}

/*
 * Decode a 2-byte WLC-HCI header + optional payload into a structured message.
 * Mirrors `ctn730_dev_irq_handler` + `ctn730_parse_message` switch tables.
 */
static inline int ctn730_decode_frame(const u8 hdr[CTN730_HDR_LEN],
				      const u8 *payload, size_t payload_buf_len,
				      struct ctn730_decoded_msg *msg)
{
	u8 mt, ins, len;

	if (!hdr || !msg)
		return -EINVAL;

	mt = CTN730_GET_MT(hdr[0]);
	ins = CTN730_GET_INS(hdr[0]);
	len = hdr[1];

	if (len > 0 && (!payload || payload_buf_len < len))
		return -EMSGSIZE;

	msg->mt = mt;
	msg->ins = ins;
	msg->len = len;
	msg->kind = CTN730_KIND_UNKNOWN;
	msg->status_or_code = 0;
	msg->battery_level = -1;
	msg->overtemp = false;
	msg->app_chn_more_data = false;
	msg->is_stuck_state4_candidate = false;

	if (mt == CTN730_MT_RSP) {
		switch (ins) {
		case CTN730_INS_HOST_CTRL_DL_OPEN_SESSION:
		case CTN730_INS_HOST_CTRL_DL_COMMIT_SESSION:
		case CTN730_INS_HOST_CTRL_DL_WRITE_FLASH:
		case CTN730_INS_HOST_CTRL_BIST:
		case CTN730_INS_HOST_CTRL_WRITE_SESSION_PARAM:
		case CTN730_INS_CHG_ENABLE:
		case CTN730_INS_CHG_DISABLE:
		case CTN730_INS_APP_CTRL_CHN_ENABLE:
		case CTN730_INS_APP_CTRL_CHN_DISABLE:
		case CTN730_INS_APP_CTRL_CHN_SEND_DATA:
			if (len < 1)
				return -EPROTO;
			msg->kind = CTN730_KIND_RSP_STATUS;
			msg->status_or_code = payload[0];
			return 0;
		default:
			return 0;
		}
	}

	if (mt == CTN730_MT_EVT) {
		switch (ins) {
		case CTN730_INS_HOST_CTRL_RESET:
			if (len < 1)
				return -EPROTO;
			msg->kind = CTN730_KIND_EVT_RESET;
			msg->status_or_code = payload[0];
			return 0;
		case CTN730_INS_CHG_DISABLE:
			if (len < 1)
				return -EPROTO;
			msg->kind = CTN730_KIND_EVT_CHG_STOPPED;
			msg->status_or_code = payload[0];
			msg->overtemp = (payload[0] == CTN730_CHG_STOP_OVERTEMP);
			return 0;
		case CTN730_INS_CHG_DEVICE_STATE:
			if (len < 1)
				return -EPROTO;
			msg->kind = CTN730_KIND_EVT_DEVICE_STATE;
			msg->status_or_code = payload[0];
			msg->is_stuck_state4_candidate =
				(len == 1 && payload[0] == CTN730_DEV_STATE_STUCK_RESET_CODE);
			return 0;
		case CTN730_INS_CHG_CHARGE_STATE:
			if (len < 1)
				return -EPROTO;
			msg->kind = CTN730_KIND_EVT_CHARGE_STATE;
			msg->status_or_code = payload[0];
			return 0;
		case CTN730_INS_CHG_BATTERY_LEVEL:
			if (len < 1)
				return -EPROTO;
			msg->kind = CTN730_KIND_EVT_BATTERY_LEVEL;
			msg->status_or_code = payload[0];
			/* Stock ARM64: cmp w8, #0xff; csinv w2, w8, wzr, ne */
			msg->battery_level = (payload[0] == CTN730_BATTERY_LEVEL_UNKNOWN_RAW)
					     ? -1 : (int)payload[0];
			return 0;
		case CTN730_INS_APP_CTRL_CHN_STATE:
			if (len < 1)
				return -EPROTO;
			msg->kind = CTN730_KIND_EVT_APP_CHN_STATE;
			msg->status_or_code = payload[0];
			return 0;
		case CTN730_INS_APP_CTRL_CHN_SEND_DATA:
			msg->kind = CTN730_KIND_EVT_APP_CHN_TX_DONE;
			return 0;
		case CTN730_INS_APP_CTRL_CHN_RECEIVE_DATA:
			if (len < 1)
				return -EPROTO;
			msg->kind = CTN730_KIND_EVT_APP_CHN_RX_DATA;
			msg->status_or_code = payload[0];
			/* Stock @ 0x804a54: payload[0] == 1 -> last data, else more data. */
			msg->app_chn_more_data = (payload[0] != 0x01u);
			return 0;
		default:
			return 0;
		}
	}

	return -EPROTO;
}

/*
 * Check whether repeated EVT 0x92 {0x04} requires a 2000 ms ven_gpio hard reset
 * (stock `ctn730_dev_irq_handler` triggers reset once elapsed > 300 ms).
 */
static inline bool ctn730_watchdog_should_reset(const struct ctn730_decoded_msg *msg,
						u64 now_ms, u64 *first_seen_ms)
{
	if (!msg || !first_seen_ms)
		return false;
	if (!msg->is_stuck_state4_candidate) {
		*first_seen_ms = 0;
		return false;
	}
	if (*first_seen_ms == 0) {
		*first_seen_ms = now_ms ? now_ms : 1;
		return false;
	}
	if (now_ms > *first_seen_ms &&
	    (now_ms - *first_seen_ms) > CTN730_STUCK_STATE4_TIMEOUT_MS) {
		*first_seen_ms = 0;
		return true;
	}
	return false;
}

#endif /* _TB371FC_CTN730_PROTO_H */

// SPDX-License-Identifier: GPL-2.0-only
/* Host harness only. No input devices, kernel APIs or real SPI transport. */
#include <assert.h>
#include <errno.h>
#include <linux/input-event-codes.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

#ifdef NDEBUG
#error This host check needs assertions
#endif

typedef uint8_t u8;
typedef int irqreturn_t;
struct work_struct;
enum { IRQ_HANDLED = 1, EVENT_MAP_HOST_CMD = 0x50, RESET_STATE_REK = 0xa1 };
static struct {
	bool tb371fc_pen, pen_support, pen_input_dev_enable, pen_is_charge;
	bool dev_pm_suspend, wgp_stylus;
	uint32_t super_resolution, abs_x_max, abs_y_max;
	int max_touch_num, lock, input_dev, pen_input_dev, client;
	struct map { unsigned int EVENT_BUF_ADDR; } *mmap;
} device, *ts = &device;
static struct map map = { 0x24000 };
static u8 report[109], last[4];
static int writes, reads, pages, waits, cmd_len, busy, error;
enum { FINGER = 1, PEN = 2 };
static int controls, bad_controls, bad_pressure, ack_timeouts, acks, touches, locked;
static int keys[3][KEY_MAX + 1], axes[3][ABS_MAX + 1], syncs[3], battery;
static int reloads, resets, fw_error, reset_error;
static bool bTouchIsAwake, watchdog, esd_check;
static unsigned int irq_timer, jiffies, esd_retry;

#define NVT_ERR(...) ((void)0)
#define NVT_LOG(...) ((void)0)
#define dev_warn_ratelimited(dev, fmt, ...) do {	\
	if (strstr(fmt, "pressure"))		\
		bad_pressure++;			\
	else if (strstr(fmt, "ACK timeout"))	\
		ack_timeouts++;			\
	else					\
		bad_controls++;			\
} while (0)
#define dev_info(dev, fmt, support, version) do {	\
	assert((support) == last[2]);			\
	assert((version) == last[3]);			\
	acks++;						\
} while (0)
#define dev_info_ratelimited(...) (++controls)
#define mutex_lock(p) do { assert(!locked); locked = 1; } while (0)
#define mutex_unlock(p) do { assert(locked); locked = 0; } while (0)
#define wait_for_completion_timeout(...) 1
#define jiffies_to_msecs(t) (t)
#define queue_delayed_work(...) ((void)0)
#define nvt_wdt_fw_recovery(buf) watchdog
#define nvt_dump_fw_history() 0
#define nvt_esd_check_enable(b) (esd_check = (b))
#define nvt_pen_update_battery(dev, val) (battery = (val))
#define nvt_update_firmware(name) (assert(locked), ++reloads, fw_error)
#define nvt_check_fw_reset_state(s) (assert((s) == RESET_STATE_REK), ++resets, reset_error)
#define input_mt_slot(...) ((void)0)
#define input_mt_report_slot_state(dev, tool, active) (touches += !!(active))
#define input_report_key(dev, code, val) (keys[dev][code] = !!(val))
#define input_report_abs(dev, code, val) (axes[dev][code] = (val))
#define input_sync(dev) (++syncs[dev])

static int nvt_set_page(unsigned int address)
{
	assert(address == (map.EVENT_BUF_ADDR | EVENT_MAP_HOST_CMD));
	pages++;
	return error == 1 ? -EIO : 0;
}

static void msleep(int ms)
{
	assert(ms == 35 || ms == 20);
	if (ms == 20) {
		assert(writes == waits + 1);
		waits++;
	}
}

static int CTP_SPI_WRITE(int dev, u8 *buf, unsigned int size)
{
	assert(pages && (size == 3 || size == 4));
	assert(buf[0] == EVENT_MAP_HOST_CMD && buf[1] == 0x7b);
	memcpy(last, buf, size);
	buf[0] |= 0x80; /* The real SPI wrapper mutates the address in place. */
	cmd_len = size;
	writes++;
	return error == 2 ? -EIO : 0;
}

static int CTP_SPI_READ(int dev, u8 *buf, unsigned int size)
{
	if (size == sizeof(report)) {
		assert(locked);
		memcpy(buf, report, size);
		return 0;
	}
	assert(size == 4 && buf[0] == EVENT_MAP_HOST_CMD);
	assert(buf[1] == 0xff && buf[2] == 0xff && buf[3] == 0xff);
	reads++;
	assert(waits == reads);
	buf[1] = reads <= busy ? 0x7b : 0;
	return error == 3 ? -EIO : 0;
}

#include "pen-driver.inc"

static void reset_bus(void)
{
	writes = reads = pages = waits = cmd_len = busy = error = 0;
}

static void commands(void)
{
	assert(tb371fc_pen_version == -1);
	assert(!disable_pen_input_device(false) && !pages && !writes);
	assert(!disable_pen_input_device(true) && !pages && !writes && !acks);
	for (int version = 0; version <= 1; version++) {
		reset_bus();
		tb371fc_pen_version = version;
		busy = 4;
		assert(!disable_pen_input_device(false));
		assert(reads == 5 && writes == 5 && cmd_len == 4);
		assert(last[2] == 1 && last[3] == version);
		reset_bus();
		assert(!disable_pen_input_device(true) && reads == 1);
		assert(last[2] == 0 && last[3] == 0);
	}
	reset_bus();
	ts->pen_is_charge = true;
	assert(!disable_pen_input_device(false) && last[2] == 0 && last[3] == 0);
	ts->pen_is_charge = false;
	reset_bus();
	busy = 5;
	assert(disable_pen_input_device(false) == -ETIMEDOUT);
	assert(writes == 5 && reads == 5 && ack_timeouts == 1 && acks == 5);
	for (int i = 1; i <= 3; i++) {
		reset_bus();
		error = i;
		assert(disable_pen_input_device(false) == -EIO);
		assert(writes == (i >= 2) && reads == (i == 3));
	}
	reset_bus();
	ts->tb371fc_pen = false;
	assert(!disable_pen_input_device(false) && cmd_len == 3 && !last[2] && !reads);
	ts->tb371fc_pen = true;
}

static void frames(void)
{
	reset_bus();
	report[1] = 30 << 3;
	report[2] = 5;
	report[66] = 1; /* Even a plausible trailing sample must be ignored. */
	report[72] = 42;
	report[73] = (u8)-23;
	report[74] = 17;
	report[77] = 3;
	report[78] = 88;
	for (int i = 0; i < 4; ++i) {
		report[3] = i;
		report[65] = -(report[1] + report[2] + report[3]);
		nvt_ts_work_func(0, NULL);
	}
	report[3] = 1; /* wrong checksum */
	nvt_ts_work_func(0, NULL);
	assert(controls == 3 && bad_controls == 2 && !axes[PEN][ABS_PRESSURE]);
	assert(!syncs[FINGER] && !syncs[PEN]);
	assert(!locked && !writes);
	/* Other function pages must not enter the DPR path. */
	report[2] = 4;
	assert(!nvt_tb371fc_pen_control(report));
	report[2] = 5;
	report[1] = 9; /* normal finger plus pen */
	nvt_ts_work_func(0, NULL);
	assert(touches == 1 && syncs[FINGER] == 1 && syncs[PEN] == 1);
	assert(axes[PEN][ABS_PRESSURE] == 42);
	assert(keys[PEN][BTN_STYLUS] && keys[PEN][BTN_STYLUS2] && keys[PEN][BTN_TOOL_PEN]);
	assert(axes[PEN][ABS_TILT_X] == -23 && axes[PEN][ABS_TILT_Y] == 17 && battery == 88);
	report[1] = 0;
	report[66] = 0xff;
	nvt_ts_work_func(0, NULL);
	assert(syncs[PEN] == 2 && !axes[PEN][ABS_PRESSURE]);
}

static void pen_sample(unsigned int pressure, u8 distance, u8 buttons)
{
	report[66] = 1;
	report[71] = pressure >> 8;
	report[72] = pressure & 0xff;
	report[73] = (u8)-60;
	report[74] = 60;
	report[75] = 0;
	report[76] = distance;
	report[77] = buttons;
	nvt_ts_work_func(0, NULL);
	assert(!locked);
}

static void expect_released(void)
{
	assert(!keys[PEN][BTN_TOUCH] && !keys[PEN][BTN_TOOL_PEN]);
	assert(!keys[PEN][BTN_STYLUS] && !keys[PEN][BTN_STYLUS2]);
	assert(!axes[PEN][ABS_PRESSURE] && !axes[PEN][ABS_DISTANCE]);
	assert(!axes[PEN][ABS_TILT_X] && !axes[PEN][ABS_TILT_Y]);
}

static void proximity_and_pressure(void)
{
	static const unsigned int valid[] = {1, 0x0123, PEN_PRESSURE_MAX};
	int pen_syncs = syncs[PEN];

	reset_bus();
	memset(report, 0, sizeof(report));
	for (u8 buttons = 0; buttons < 4; buttons++) {
		pen_sample(0, 1, buttons);
		assert(!keys[PEN][BTN_TOUCH] && !keys[FINGER][BTN_TOUCH]);
		assert(keys[PEN][BTN_TOOL_PEN] && axes[PEN][ABS_DISTANCE] == 1);
		assert(!axes[PEN][ABS_PRESSURE]);
		assert(keys[PEN][BTN_STYLUS] == !!(buttons & 1));
		assert(keys[PEN][BTN_STYLUS2] == !!(buttons & 2));
		assert(axes[PEN][ABS_TILT_X] == -60 && axes[PEN][ABS_TILT_Y] == 60);
	}
	for (unsigned int i = 0; i < sizeof(valid) / sizeof(valid[0]); i++) {
		pen_sample(valid[i], 0, 3);
		assert(keys[PEN][BTN_TOUCH] && keys[PEN][BTN_TOOL_PEN]);
		assert(!axes[PEN][ABS_DISTANCE] && axes[PEN][ABS_PRESSURE] == valid[i]);
	}
	pen_sample(0, 1, 3);
	assert(!keys[PEN][BTN_TOUCH] && axes[PEN][ABS_PRESSURE] == 0);
	assert(keys[PEN][BTN_TOOL_PEN] && keys[PEN][BTN_STYLUS] && keys[PEN][BTN_STYLUS2]);

	/* A no-pen frame must ignore old button, tilt and contact bytes. */
	report[66] = 0xff;
	nvt_ts_work_func(0, NULL);
	expect_released();
	assert(syncs[PEN] == pen_syncs + 9);

	pen_sample(42, 0, 3);
	pen_sample(PEN_PRESSURE_MAX + 1, 0, 3);
	expect_released();
	pen_sample(0xffff, 0, 3);
	expect_released();
	assert(bad_pressure == 2 && !writes && !reads);

	/* Compatibility lane: never assume the donor's bound is TB371FC's. */
	ts->tb371fc_pen = false;
	pen_sample(PEN_PRESSURE_MAX + 1, 0, 1);
	assert(keys[PEN][BTN_TOUCH] && axes[PEN][ABS_PRESSURE] == PEN_PRESSURE_MAX + 1);
	ts->tb371fc_pen = true;
}

static void faults(void)
{
	reset_bus();
	watchdog = true;
	nvt_ts_work_func(0, NULL);
	assert(reloads == 1 && resets == 1 && reads == 1 && !locked);
	watchdog = false;
	esd_check = true;
	jiffies = irq_timer + NVT_TOUCH_ESD_CHECK_PERIOD + 1;
	nvt_esd_check_func(NULL);
	assert(reloads == 2 && resets == 2 && reads == 2 && !locked);
	reset_bus();
	watchdog = true;
	fw_error = -EIO;
	nvt_ts_work_func(0, NULL);
	assert(reloads == 3 && resets == 2 && !pages);
	fw_error = 0;
	reset_error = -EIO;
	nvt_ts_work_func(0, NULL);
	assert(reloads == 4 && resets == 3 && !pages);
	reset_error = 0;
	bTouchIsAwake = false;
	nvt_ts_work_func(0, NULL);
	assert(reloads == 5 && resets == 3 && !pages && !locked);
	bTouchIsAwake = true;
	tb371fc_pen_version = -1;
	nvt_ts_work_func(0, NULL);
	assert(reloads == 6 && resets == 3 && !pages && !locked);
}

int main(void)
{
	ts->mmap = &map;
	ts->input_dev = FINGER;
	ts->pen_input_dev = PEN;
	bTouchIsAwake = ts->pen_support = ts->pen_input_dev_enable = ts->tb371fc_pen = true;
	ts->super_resolution = 10;
	ts->abs_x_max = 1840;
	ts->abs_y_max = 2944;
	ts->max_touch_num = 10;
	commands();
	frames();
	proximity_and_pressure();
	faults();
	puts("PASS: command/ACK, pressure, hover, both buttons, release, WDT and ESD (host only)");
	return 0;
}

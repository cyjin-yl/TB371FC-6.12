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
#if !defined(TB371FC_EXPECT_ACK_LOGS) || !defined(TB371FC_EXPECT_PRESSURE_GUARD)
#error Choose a pinned source cohort with test_tb371fc_pen.py
#endif

typedef uint8_t u8;
typedef int irqreturn_t;
#ifdef TB371FC_TEST_PEN_TRIAL
#include <stdarg.h>
#include <stdatomic.h>
struct spi_device { int dev; };
typedef struct spi_device *fixture_client;
typedef atomic_int atomic_t;
#define ATOMIC_INIT(val) ATOMIC_VAR_INIT(val)
#define atomic_xchg(addr, val) atomic_exchange(addr, val)
#define READ_ONCE(val) (val)
typedef enum { NVTREAD, NVTWRITE } NVT_SPI_RW;
struct spi_transfer {
	size_t len;
	const void *tx_buf;
	void *rx_buf;
};
struct spi_message { const struct spi_transfer *transfer; };
#else
typedef int fixture_client;
#endif
struct work_struct;
enum { IRQ_HANDLED = 1, EVENT_MAP_HOST_CMD = 0x50, RESET_STATE_REK = 0xa1 };
static struct {
	bool tb371fc_pen, pen_support, pen_input_dev_enable, pen_is_charge;
	bool dev_pm_suspend, wgp_stylus;
	uint32_t super_resolution, abs_x_max, abs_y_max;
	int max_touch_num, lock, input_dev, pen_input_dev;
	fixture_client client;
#ifdef TB371FC_TEST_PEN_TRIAL
	int xbuf_lock;
	bool irq_enabled;
	const char *fw_name;
	u8 xbuf[4 + 16], rbuf[4 + 16];
	int fw_ver, nvt_pid, x_num, y_num;
#endif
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

#ifdef TB371FC_TEST_FINGER_RESET
static int slot_index, finger_slot_releases, finger_io_error;
static int reload_finger_sync;
static unsigned int committed_slots, reload_slots;
static int slot_pressure[10];
static bool slot_active[10], real_wdt;
static u8 recovery_cnt;

static unsigned int slot_mask(void)
{
	unsigned int mask = 0;

	for (unsigned int i = 0; i < sizeof(slot_active) / sizeof(slot_active[0]); i++)
		if (slot_active[i])
			mask |= 1U << i;
	return mask;
}

static void record_reload(void)
{
	assert(locked);
	reload_finger_sync = syncs[FINGER];
	reload_slots = committed_slots;
}

static void host_slot(int dev, int slot)
{
	assert(dev == FINGER && slot >= 0 && slot < 10);
	slot_index = slot;
}

static void host_slot_state(int dev, bool active)
{
	assert(dev == FINGER);
	finger_slot_releases += slot_active[slot_index] && !active;
	slot_active[slot_index] = active;
	touches += active;
}

static void host_abs(int dev, int code, int value)
{
	axes[dev][code] = value;
	if (dev == FINGER && code == ABS_MT_PRESSURE)
		slot_pressure[slot_index] = value;
}

static void host_sync(int dev)
{
	if (dev == FINGER)
		committed_slots = slot_mask();
	syncs[dev]++;
}
#endif

#ifdef TB371FC_TEST_PEN_TRIAL
static int pilot_acks, pilot_failures, pilot_skips, pilot_error, direct_writes, xbuf_locked;
static struct spi_device mock_spi;

static void report_pilot_warn(const char *msg, ...)
{
	va_list args;

	if (strstr(msg, "skipped")) {
		pilot_skips++;
		return;
	}
	assert(strstr(msg, "no ACK"));
	va_start(args, msg);
	const int generation = va_arg(args, int);
	assert(generation == 0 || generation == 1);
	pilot_error = va_arg(args, int);
	va_end(args);
	pilot_failures++;
}

static void fixture_lock(int *arg)
{
	if (arg == &ts->xbuf_lock) {
		assert(locked && !xbuf_locked);
		xbuf_locked = 1;
	} else {
		assert(arg == &ts->lock && !locked && !xbuf_locked);
		locked = 1;
	}
}

static void fixture_unlock(int *arg)
{
	if (arg == &ts->xbuf_lock) {
		assert(locked && xbuf_locked);
		xbuf_locked = 0;
	} else {
		assert(arg == &ts->lock && locked && !xbuf_locked);
		locked = 0;
	}
}

static void spi_message_init(struct spi_message *msg)
{
	msg->transfer = NULL;
}

static void spi_message_add_tail(const struct spi_transfer *transfer, struct spi_message *msg)
{
	assert(!msg->transfer);
	msg->transfer = transfer;
}

static int spi_sync(struct spi_device *client, const struct spi_message *msg)
{
	assert(client == &mock_spi && locked && xbuf_locked && ts->irq_enabled);
	assert(pages == 1 && msg->transfer && msg->transfer->len == 4 && !msg->transfer->rx_buf);
	const u8 *cmd = msg->transfer->tx_buf;
	assert(cmd[0] == (EVENT_MAP_HOST_CMD | 0x80) && cmd[1] == 0x7b && cmd[2] == 1);
	memcpy(last, cmd, 4);
	direct_writes++;
	writes++;
	return error == 2 ? -EIO : 0;
}
#endif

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
#ifdef TB371FC_TEST_PEN_TRIAL
#define mutex_lock(p) fixture_lock(p)
#define mutex_unlock(p) fixture_unlock(p)
#define dev_warn(dev, ...) report_pilot_warn(__VA_ARGS__)
#define dev_notice(dev, fmt, selector) do { \
	assert(direct_writes == 1 && (selector) == last[3]); \
	pilot_acks++; \
} while (0)
#else
#define mutex_lock(p) do { assert(!locked); locked = 1; } while (0)
#define mutex_unlock(p) do { assert(locked); locked = 0; } while (0)
#endif
#define wait_for_completion_timeout(...) 1
#define jiffies_to_msecs(t) (t)
#define queue_delayed_work(...) ((void)0)
#ifdef TB371FC_TEST_FINGER_RESET
#define nvt_wdt_fw_recovery(buf) (real_wdt ? nvt_wdt_fw_recovery_source(buf) : watchdog)
#else
#define nvt_wdt_fw_recovery(buf) watchdog
#endif
#define nvt_dump_fw_history() 0
#define nvt_esd_check_enable(b) (esd_check = (b))
#define nvt_pen_update_battery(dev, val) (battery = (val))
#ifdef TB371FC_TEST_FINGER_RESET
#define nvt_update_firmware(name) (record_reload(), ++reloads, fw_error)
#else
#define nvt_update_firmware(name) (assert(locked), ++reloads, fw_error)
#endif
#define nvt_check_fw_reset_state(s) (assert((s) == RESET_STATE_REK), ++resets, reset_error)
#define input_report_key(dev, code, val) (keys[dev][code] = !!(val))
#ifdef TB371FC_TEST_FINGER_RESET
#define input_mt_slot(dev, slot) host_slot(dev, slot)
#define input_mt_report_slot_state(dev, tool, active) host_slot_state(dev, active)
#define input_report_abs(dev, code, val) host_abs(dev, code, val)
#define input_sync(dev) host_sync(dev)
#else
#define input_mt_slot(...) ((void)0)
#define input_mt_report_slot_state(dev, tool, active) (touches += !!(active))
#define input_report_abs(dev, code, val) (axes[dev][code] = (val))
#define input_sync(dev) (++syncs[dev])
#endif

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
#ifdef TB371FC_TEST_PEN_TRIAL
		if (direct_writes)
			assert(direct_writes == 1 && writes == 1 && locked && !xbuf_locked);
		else
#endif
			assert(writes == waits + 1);
		waits++;
	}
}

static int CTP_SPI_WRITE(fixture_client dev, u8 *buf, unsigned int size)
{
	assert(pages && (size == 3 || size == 4));
	assert(buf[0] == EVENT_MAP_HOST_CMD && buf[1] == 0x7b);
	memcpy(last, buf, size);
	buf[0] |= 0x80; /* The real SPI wrapper mutates the address in place. */
	cmd_len = size;
	writes++;
	return error == 2 ? -EIO : 0;
}

static int CTP_SPI_READ(fixture_client dev, u8 *buf, unsigned int size)
{
	if (size == sizeof(report)) {
		assert(locked);
#ifdef TB371FC_TEST_FINGER_RESET
		if (finger_io_error)
			return -EIO;
#endif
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
#ifdef TB371FC_TEST_PEN_TRIAL
	direct_writes = 0;
#endif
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
	assert(writes == 5 && reads == 5 && waits == 5 && cmd_len == 4);
	/* Return and bus assertions are unconditional. Logging is a separate observation
	 * of the pressure follow-up, not inferred from the source being tested.
	 */
	assert(ack_timeouts == TB371FC_EXPECT_ACK_LOGS);
	assert(acks == 5 * TB371FC_EXPECT_ACK_LOGS);
	for (int i = 1; i <= 3; i++) {
		reset_bus();
		error = i;
		assert(disable_pen_input_device(false) == -EIO);
		assert(writes == (i >= 2) && reads == (i == 3));
		assert(ack_timeouts == TB371FC_EXPECT_ACK_LOGS);
		assert(acks == 5 * TB371FC_EXPECT_ACK_LOGS);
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
	const unsigned int invalid[] = {PEN_PRESSURE_MAX + 1, 0xffff};
	for (unsigned int i = 0; i < sizeof(invalid) / sizeof(invalid[0]); i++) {
		pen_sample(invalid[i], 0, 3);
		if (TB371FC_EXPECT_PRESSURE_GUARD) {
			expect_released();
		} else {
			/* Preserve the old-parser characterization, not an ABI promise. */
			assert(keys[PEN][BTN_TOUCH] && axes[PEN][ABS_PRESSURE] == invalid[i]);
		}
	}
	assert(bad_pressure == 2 * TB371FC_EXPECT_PRESSURE_GUARD && !writes && !reads);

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

#ifdef TB371FC_TEST_PEN_TRIAL
/* Reset scoped mock state, as a separate test boot would. */
static void cold_fixture(int selector)
{
	reset_bus();
	pilot_acks = pilot_failures = pilot_skips = pilot_error = 0;
	tb371fc_pen_version = -1;
	tb371fc_pen_trial_version = selector;
	atomic_store(&tb371fc_pen_trial_consumed, 0);
	ts->client = &mock_spi;
	ts->irq_enabled = true;
	ts->fw_name = "novatek_ts_tm_fw_6.bin";
	ts->fw_ver = 0x1a;
	ts->nvt_pid = 0x6068;
	ts->x_num = 60;
	ts->y_num = 40;
	watchdog = esd_check = false;
	ts->pen_is_charge = ts->dev_pm_suspend = false;
	bTouchIsAwake = ts->tb371fc_pen = ts->pen_input_dev_enable = true;
}

static void pilot(void)
{
	cold_fixture(-1);
	nvt_tb371fc_run_pen_trial();
	assert(!pages && !writes && !reads && !pilot_acks && !pilot_failures);

	cold_fixture(1);
	ts->tb371fc_pen = false;
	nvt_tb371fc_run_pen_trial();
	assert(!pages && !atomic_load(&tb371fc_pen_trial_consumed));

	cold_fixture(2);
	nvt_tb371fc_run_pen_trial();
	assert(!pages && !writes && pilot_skips == 1);

	cold_fixture(0);
	tb371fc_pen_version = 1;
	nvt_tb371fc_run_pen_trial();
	assert(!pages && pilot_skips == 1);
	assert(!disable_pen_input_device(true) && !disable_pen_input_device(false) && !writes);
	mutex_lock(&ts->lock);
	nvt_recover_after_fault();
	mutex_unlock(&ts->lock);
	assert(!pages && !writes);

	for (int mode = 0; mode < 10; mode++) {
		cold_fixture(0);
		switch (mode) {
		case 0: ts->fw_name = "other-fw.bin"; break;
		case 1: ts->fw_name = NULL; break;
		case 2: ts->fw_ver = 0x18; break;
		case 3: ts->nvt_pid = 0x1111; break;
		case 4: ts->y_num = 0; break;
		case 5: bTouchIsAwake = false; break;
		case 6: ts->dev_pm_suspend = true; break;
		case 7: ts->irq_enabled = false; break;
		case 8: ts->pen_is_charge = true; break;
		case 9: ts->pen_input_dev_enable = false; break;
		}
		nvt_tb371fc_run_pen_trial();
		assert(!pages && !writes && !reads && !pilot_acks && pilot_failures == 1);
		assert(pilot_error == (mode < 5 ? -ENODEV : -EAGAIN));
	}

	for (int selector = 0; selector <= 1; selector++) {
		cold_fixture(selector);
		busy = 4;
		nvt_tb371fc_run_pen_trial();
		assert(pilot_acks == 1 && !pilot_failures && reads == 5 && waits == 5);
		assert(last[2] == 1 && last[3] == selector && writes == 1 && direct_writes == 1);
		nvt_tb371fc_run_pen_trial();
		assert(!disable_pen_input_device(true) && !disable_pen_input_device(false));
		mutex_lock(&ts->lock);
		nvt_recover_after_fault();
		mutex_unlock(&ts->lock);
		assert(writes == 1 && reads == 5 && pages == 1 && pilot_acks == 1);
	}

	for (int mode = 0; mode < 4; mode++) {
		cold_fixture(1);
		busy = 5;
		error = mode;
		nvt_tb371fc_run_pen_trial();
		assert(pilot_failures == 1 && pilot_acks == 0 && ts->irq_enabled);
		assert(pilot_error == (mode ? -EIO : -ETIMEDOUT));
		assert(writes == (mode != 1) && direct_writes == writes);
		assert(reads == (mode == 0 ? 5 : mode == 3 ? 1 : 0));
		nvt_tb371fc_run_pen_trial();
		assert(pilot_failures == 1 && writes <= 1);

		int prev = touches, prev_syncs = syncs[FINGER];
		memset(report, 0, sizeof(report));
		report[1] = 9;
		report[66] = 0xff;
		nvt_ts_work_func(0, NULL);
		assert(touches == prev + 1 && syncs[FINGER] == prev_syncs + 1);
		assert(!locked && !xbuf_locked);
	}
	puts("PASS: isolated trial, one SPI write, both synthetic selectors, ACK/error, retained finger IRQ path");
}
#endif

#ifdef TB371FC_TEST_FINGER_RESET
static void send_contacts(unsigned int contacts)
{
	assert(contacts <= TOUCH_MAX_FINGER_NUM && TOUCH_MAX_FINGER_NUM == 10);
	memset(report, 0, sizeof(report));
	for (unsigned int i = 0; i < contacts; i++) {
		unsigned int index = 1 + 6 * i;
		unsigned int slot = contacts - 1 - i; /* not packet order */
		report[index] = ((slot + 1) << 3) | 1;
		report[index + 2] = 40 + i;
		report[index + 4] = 70 + i;
		report[index + 5] = 5;
		report[99 + i] = 50 + i;
	}
	report[66] = 0xff;
	nvt_ts_work_func(0, NULL);
	assert(!locked);
	assert(committed_slots == (1U << contacts) - 1);
	assert(keys[FINGER][BTN_TOUCH] == !!contacts);
	for (unsigned int i = 0; i < contacts; i++)
		assert(slot_pressure[contacts - 1 - i] == (int)(50 + i));
}

static void check_fault_release(int prev_sync, int prev_releases, int prev_reload, int count)
{
	assert(reloads == prev_reload + 1);
	assert(finger_slot_releases == prev_releases + count);
	assert(syncs[FINGER] == prev_sync + 1);
	assert(!committed_slots && !keys[FINGER][BTN_TOUCH] && !slot_mask());
	assert(reload_slots == 0 && reload_finger_sync == syncs[FINGER]);
	assert(!writes && !pages && !reads && !locked && ts->irq_enabled);
}

static void finger_reset(void)
{
	cold_fixture(-1);
	real_wdt = true;
	recovery_cnt = 0;
	static const unsigned int observed[] = {0, 1, 4, 5, 6, 10};
	for (unsigned int i = 0; i < sizeof(observed) / sizeof(observed[0]); i++)
		send_contacts(observed[i]);
	int prev_releases = finger_slot_releases, prev_sync = syncs[FINGER];
	send_contacts(0);
	assert(finger_slot_releases == prev_releases + 10 && syncs[FINGER] == prev_sync + 1);

	/* A transient SPI frame failure preserves all already published slots. */
	send_contacts(5);
	prev_sync = syncs[FINGER];
	prev_releases = finger_slot_releases;
	int prev_reload = reloads;
	finger_io_error = 1;
	nvt_ts_work_func(0, NULL);
	finger_io_error = 0;
	assert(committed_slots == 0x1f && slot_mask() == 0x1f && keys[FINGER][BTN_TOUCH]);
	assert(finger_slot_releases == prev_releases && syncs[FINGER] == prev_sync && reloads == prev_reload);

	/* Exact WDT predicate: first ten samples aren't recovery. The 11th
	 * enters the real IRQ WDT path. Check that path without an intervening
	 * normal all-up frame hiding the stale slots.
	 */
	memset(report, 0, sizeof(report));
	memset(report + 1, 0xfe, 6);
	for (int i = 0; i < 10; i++)
		assert(!nvt_wdt_fw_recovery_source(report));
	nvt_ts_work_func(0, NULL);
	check_fault_release(prev_sync, prev_releases, prev_reload, 5);

	/* Ten contacts, real 0x77 ESD handshake, then a timed recovery. The
	 * handshake alone must not clear contacts or be reported as a sample.
	 */
	for (int failure = 0; failure <= 1; failure++) {
		send_contacts(10);
		prev_sync = syncs[FINGER];
		prev_releases = finger_slot_releases;
		prev_reload = reloads;
		esd_check = false;
		memset(report, 0, sizeof(report));
		memset(report + 1, 0x77, 6);
		nvt_ts_work_func(0, NULL);
		assert(esd_check && committed_slots == 0x3ff && syncs[FINGER] == prev_sync);
		jiffies = irq_timer + NVT_TOUCH_ESD_CHECK_PERIOD + 1;
		fw_error = failure ? -EIO : 0;
		nvt_esd_check_func(NULL);
		fw_error = 0;
		check_fault_release(prev_sync, prev_releases, prev_reload, 10);
	}
	send_contacts(5);
	prev_releases = finger_slot_releases;
	send_contacts(0);
	assert(finger_slot_releases == prev_releases + 5);
	puts("PASS: slots 0/1/4/5/6/10; SPI error unchanged; WDT 5/ESD 10 release and sync once before reload");
}
#endif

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
#ifdef TB371FC_TEST_PEN_TRIAL
	pilot();
#endif
#ifdef TB371FC_TEST_FINGER_RESET
	finger_reset();
#endif
	printf("PASS: command/ACK logs=%d, pressure guard=%d, hover, buttons, release, WDT/ESD (host only)\n",
	       TB371FC_EXPECT_ACK_LOGS, TB371FC_EXPECT_PRESSURE_GUARD);
	return 0;
}

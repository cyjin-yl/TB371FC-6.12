// SPDX-License-Identifier: GPL-2.0-only
/*
 * Freestanding AArch64 PID1 for the explicit mm8013-ktz-v1 QEMU profile.
 * Reuses the sealed Round 17 kernel and signed KTZ module. No battery
 * samples or battery identity are invented. This is not a tablet init.
 */
typedef unsigned char u8;
typedef unsigned short u16;
typedef unsigned int u32;
typedef unsigned long usize;

#define AT_FDCWD (-100)
#define O_RDONLY 0
#define O_WRONLY 1
#define O_RDWR 2
#define I2C_RDWR 0x0707
#define I2C_M_RD 1
/* Linux 6.12 i2c-qcom-geni maps its NACK IRQ to -ENXIO, unlike vendor 4.19. */
#define ENXIO 6
/* Sealed R17 module and mainline-port driver use 1200; old backport used 128. */
#define KTZ_INITIAL_BRIGHTNESS 1200
#ifndef CONSUMER_PROFILE
#define CONSUMER_PROFILE "mm8013-ktz-v1"
#define CONSUMER_MODEL "Lenovo TB371FC MM8013 KTZ8866 QEMU consumer v1"
#endif
#ifndef CONSUMER_PDC_LEGACY
#define CONSUMER_PDC_LEGACY 0
#endif
#ifndef CONSUMER_LLCC_REFERENCE
#define CONSUMER_LLCC_REFERENCE 0
#endif

struct timespec { long sec, nsec; };
struct utsname { char sysname[65], nodename[65], release[65],
	version[65], machine[65], domainname[65]; };
struct i2c_msg { u16 addr, flags, len, pad; u8 *buf; };
struct i2c_rdwr { struct i2c_msg *msgs; u32 nmsgs, pad; };

static long syscall5(long n, long a, long b, long c, long d, long e)
{
	register long x8 __asm__("x8") = n;
	register long x0 __asm__("x0") = a;
	register long x1 __asm__("x1") = b;
	register long x2 __asm__("x2") = c;
	register long x3 __asm__("x3") = d;
	register long x4 __asm__("x4") = e;
	__asm__ volatile("svc #0" : "+r"(x0) : "r"(x8), "r"(x1), "r"(x2),
			 "r"(x3), "r"(x4) : "memory");
	return x0;
}
#define S1(n, a) syscall5(n, (long)(a), 0, 0, 0, 0)
#define S2(n, a, b) syscall5(n, (long)(a), (long)(b), 0, 0, 0)
#define S3(n, a, b, c) syscall5(n, (long)(a), (long)(b), (long)(c), 0, 0)
#define S4(n, a, b, c, d) syscall5(n, (long)(a), (long)(b), (long)(c), (long)(d), 0)
#define S5(n, a, b, c, d, e) syscall5(n, (long)(a), (long)(b), (long)(c), (long)(d), (long)(e))

static long console_fd = -1;
static char line_buffer[256];
static usize line_length;

static usize length(const char *s)
{
	usize n = 0;
	while (s[n]) n++;
	return n;
}

static int equal(const char *a, const char *b)
{
	while (*a && *a == *b) { a++; b++; }
	return *a == *b;
}

static void output(const char *s)
{
	while (*s) {
		if (line_length >= sizeof(line_buffer)) return;
		line_buffer[line_length++] = *s;
		if (*s++ == '\n') {
			usize at = 0;
			while (at < line_length) {
				long n = S3(64, console_fd, line_buffer + at, line_length - at);
				if (n <= 0) return;
				at += (usize)n;
			}
			line_length = 0;
		}
	}
}

static void number(long value)
{
	char text[24];
	usize n = sizeof(text) - 1;
	unsigned long magnitude = value < 0 ? 0UL - (unsigned long)value : (unsigned long)value;
	text[n] = 0;
	do { text[--n] = '0' + magnitude % 10; magnitude /= 10; } while (magnitude);
	if (value < 0) text[--n] = '-';
	output(text + n);
}

static void delay(void)
{
	struct timespec t = {0, 10000000};
	S2(101, &t, 0);
}

static __attribute__((noreturn)) void poweroff(void)
{
	S4(142, 0xfee1deadU, 672274793U, 0x4321fedcU, 0);
	for (;;) delay();
}

static void check(const char *step, long actual, long expected)
{
	output("TB371FC_MM8013_KTZ_V1 step="); output(step);
	output(" actual="); number(actual);
	output(" expected="); number(expected); output("\n");
	if (actual != expected) {
		output("TB371FC_MM8013_KTZ_V1 FAIL\n");
		poweroff();
	}
}

static long open_path(const char *path, long flags)
{
	return S4(56, AT_FDCWD, path, flags, 0);
}

static long read_file(const char *path, char *buf, usize cap)
{
	long fd = open_path(path, O_RDONLY);
	if (fd < 0) return fd;
	long n = S3(63, fd, buf, cap - 1);
	S1(57, fd);
	if (n >= 0) buf[n] = 0;
	return n;
}

static long write_file(const char *path, const char *text)
{
	long fd = open_path(path, O_WRONLY);
	if (fd < 0) return fd;
	long n = S3(64, fd, text, length(text));
	S1(57, fd);
	return n;
}

static int path_exists(const char *path)
{
	long fd = open_path(path, O_RDONLY);
	if (fd < 0) return 0;
	S1(57, fd);
	return 1;
}

static void wait_path(const char *path)
{
	/* 30 seconds of bounded guest time; host launcher also has a deadline. */
	for (unsigned i = 0; i < 3000; i++) {
		if (path_exists(path)) return;
		delay();
	}
	check("wait-path", 0, 1);
}

static void require_text(const char *step, const char *path, const char *text)
{
	char buf[256];
	long n = read_file(path, buf, sizeof(buf));
	check(step, n >= 0 && equal(buf, text), 1);
}

#if CONSUMER_PDC_LEGACY
static void pdc_check(const char *step, long actual, long expected)
{
	output("TB371FC_PDC_LEGACY_V1 step="); output(step);
	output(" actual="); number(actual);
	output(" expected="); number(expected); output("\n");
	if (actual != expected) {
		output("TB371FC_PDC_LEGACY_V1 FAIL\n");
		poweroff();
	}
}
#endif

#if CONSUMER_PDC_LEGACY || CONSUMER_LLCC_REFERENCE
static int pdc_link_has_suffix(const char *path, const char *suffix)
{
	char target[256];
	usize needed = length(suffix);
	/* AArch64 readlinkat: no device getter, probe or register access. */
	long n = S4(78, AT_FDCWD, path, target, sizeof(target));
	/* readlinkat does not append NUL; a full buffer may be truncated. */
	if (n <= 0 || (usize)n >= sizeof(target) || (usize)n < needed)
		return 0;
	for (usize i = 0; i < needed; i++)
		if (target[(usize)n - needed + i] != suffix[i]) return 0;
	return 1;
}
#endif

#if CONSUMER_PDC_LEGACY
static void observe_pdc_legacy(void)
{
	static const struct {
		const char *step, *path, *suffix;
	} links[] = {
		{"pdc-driver-link",
		 "/sys/bus/platform/devices/b220000.interrupt-controller/driver",
		 "/bus/platform/drivers/qcom_pdc"},
		{"pdc-of-node",
		 "/sys/bus/platform/devices/b220000.interrupt-controller/of_node",
		 "/firmware/devicetree/base/soc@0/interrupt-controller@b220000"},
		{"spmi-driver-link",
		 "/sys/bus/platform/devices/c440000.spmi/driver",
		 "/bus/platform/drivers/spmi_pmic_arb"},
		{"spmi-of-node",
		 "/sys/bus/platform/devices/c440000.spmi/of_node",
		 "/firmware/devicetree/base/soc@0/spmi@c440000"},
	};
	int matches[sizeof(links) / sizeof(links[0])] = {0};
	/* At most three seconds of requested guest sleep, also host-bounded.
	 * Links may appear before probe completion. These observations neither
	 * lock binding state nor establish IRQ delivery; the host must combine
	 * them with this run's PDC MMIO trace and complete consumer sequence.
	 */
	for (unsigned attempt = 0; attempt < 300; attempt++) {
		int all = 1;
		for (usize i = 0; i < sizeof(links) / sizeof(links[0]); i++) {
			matches[i] = pdc_link_has_suffix(links[i].path, links[i].suffix);
			all &= matches[i];
		}
		if (all) break;
		delay();
	}
	for (usize i = 0; i < sizeof(links) / sizeof(links[0]); i++)
		pdc_check(links[i].step, matches[i], 1);
}
#endif

#if CONSUMER_LLCC_REFERENCE
static void llcc_check(const char *step, long actual, long expected)
{
	output("TB371FC_LLCC_REFERENCE_V1 step="); output(step);
	output(" actual="); number(actual);
	output(" expected="); number(expected); output("\n");
	if (actual != expected) {
		output("TB371FC_LLCC_REFERENCE_V1 FAIL\n");
		poweroff();
	}
}

static int llcc_edac_modalias_matches(void)
{
	static const char expected[] = "platform:qcom_llcc_edac\n";
	char buf[64], extra;
	long fd = open_path("/sys/bus/platform/devices/qcom_llcc_edac/modalias", O_RDONLY);
	if (fd < 0) return 0;
	long n = S3(63, fd, buf, sizeof(buf));
	long tail = S3(63, fd, &extra, 1);
	S1(57, fd);
	/* Require the entire attribute and EOF, including its final newline. */
	if (n != (long)(sizeof(expected) - 1) || tail != 0) return 0;
	for (usize i = 0; i < sizeof(expected) - 1; i++)
		if (buf[i] != expected[i]) return 0;
	return 1;
}

static void observe_llcc_reference(void)
{
	static const char *steps[] = {
		"llcc-driver-link", "llcc-of-node",
		"edac-child-parent", "edac-child-modalias",
	};
	int matches[4] = {0};
	/* Re-read all four observations in each round; never accumulate prior
	 * matches. At most three seconds of requested sleep, also host-bounded.
	 * Child metadata follows the parent's configuration loop. It does not
	 * establish EDAC binding, persistent probe state or slice activation;
	 * the host must combine it with this run's LLCC MMIO trace.
	 */
	for (unsigned attempt = 0; attempt < 300; attempt++) {
		matches[0] = pdc_link_has_suffix(
			"/sys/bus/platform/devices/9200000.system-cache-controller/driver",
			"/bus/platform/drivers/qcom-llcc");
		matches[1] = pdc_link_has_suffix(
			"/sys/bus/platform/devices/9200000.system-cache-controller/of_node",
			"/firmware/devicetree/base/soc@0/system-cache-controller@9200000");
		matches[2] = pdc_link_has_suffix(
			"/sys/bus/platform/devices/qcom_llcc_edac",
			"/9200000.system-cache-controller/qcom_llcc_edac");
		matches[3] = llcc_edac_modalias_matches();
		if (matches[0] && matches[1] && matches[2] && matches[3]) break;
		delay();
	}
	for (usize i = 0; i < sizeof(steps) / sizeof(steps[0]); i++)
		llcc_check(steps[i], matches[i], 1);
}
#endif

static long read_number(const char *path)
{
	char buf[32];
	long n = read_file(path, buf, sizeof(buf)), value = 0;
	if (n <= 0) return n < 0 ? n : -1000;
	for (long i = 0; i < n; i++) {
		if (buf[i] == '\n' && i == n - 1) return value;
		if (buf[i] < '0' || buf[i] > '9') return -1001;
		value = value * 10 + buf[i] - '0';
		if (value > 65535) return -1002;
	}
	return value;
}

static long transfer(long fd, struct i2c_msg *msgs, u32 count)
{
	struct i2c_rdwr request = {msgs, count, 0};
	return S3(29, fd, I2C_RDWR, &request);
}

/* A failed transfer is an errno only; unread RX bytes are never evidence. */
static long read_register(long fd, u16 addr, u8 reg, u16 bytes, u16 *value)
{
	u8 rx[2] = {0xa5, 0x5a};
	struct i2c_msg msgs[2] = {
		{addr, 0, 1, 0, &reg}, {addr, I2C_M_RD, bytes, 0, rx},
	};
	long rc = transfer(fd, msgs, 2);
	if (rc == 2) *value = rx[0] | (bytes == 2 ? (u16)rx[1] << 8 : 0);
	return rc;
}

static long write_word(long fd, u8 reg, u16 value)
{
	u8 tx[3] = {reg, value & 0xff, value >> 8};
	struct i2c_msg msg = {0x55, 0, 3, 0, tx};
	return transfer(fd, &msg, 1);
}

static void batid_unknown(long fd)
{
	u16 value = 0xffff;
	check("mm-batid-command", write_word(fd, 0x00, 0x0008), 1);
	check("mm-batid-read", read_register(fd, 0x55, 0x00, 2, &value), 2);
	check("mm-batid-unknown", value, 0);
}

static void probe_mm8013(long fd)
{
	static const u8 unknown[] = {
		0x06, 0x08, 0x0a, 0x0c, 0x0e, 0x12, 0x14, 0x16, 0x18,
		0x1e, 0x2a, 0x2c, 0x30, 0x3c, 0x72, 0x74, 0x76, 0x78,
	};
	check("mm-driver-unbound", path_exists("/sys/bus/i2c/devices/3-0055/driver"), 0);
	check("mm-power-supply-absent", path_exists("/sys/class/power_supply/mm8013"), 0);
	batid_unknown(fd);
	for (usize i = 0; i < sizeof(unknown); i++) {
		u16 unused = 0xffff;
		check("mm-unknown-register", unknown[i], unknown[i]);
		check("mm-unknown-nack", read_register(fd, 0x55, unknown[i], 2, &unused), -ENXIO);
	}
	/* Invalid CONTROL must fail; a following valid command must recover. */
	check("mm-invalid-control", write_word(fd, 0x00, 0x0007), -ENXIO);
	batid_unknown(fd);
	/* This is an explicit writable-latch exercise, not a battery sample. */
	u16 value = 0xffff;
	check("mm-charge-latch-write", write_word(fd, 0x30, 0x1162), 1);
	check("mm-charge-latch-read", read_register(fd, 0x55, 0x30, 2, &value), 2);
	check("mm-charge-latch-value", value, 0x1162);
}

static void ktz_readback(long fd, unsigned brightness)
{
	static const u8 registers[] = {0x04, 0x05, 0x08};
	unsigned expected[] = {brightness & 7, brightness >> 3, brightness ? 0x7f : 0};
	for (usize i = 0; i < sizeof(registers); i++) {
		u16 value = 0xffff;
		check("ktz-register-read", read_register(fd, 0x11, registers[i], 1, &value), 2);
		check("ktz-register-value", value, expected[i]);
	}
}

static int ktz_initial_value(long fd, u8 reg, unsigned expected)
{
	u16 value = 0xffff;
	return read_register(fd, 0x11, reg, 1, &value) == 2 && value == expected;
}

static void wait_ktz_initial(long a, long b)
{
	static const u8 registers[] = {0x04, 0x05, 0x08};
	unsigned expected[] = {KTZ_INITIAL_BRIGHTNESS & 7,
		KTZ_INITIAL_BRIGHTNESS >> 3, 0x7f};
	/* The driver link is created before probe; poll both devices for the
	 * actual programmed state, then collect fresh one-shot evidence below. */
	for (unsigned attempt = 0; attempt < 3000; attempt++) {
		int ready = 1;
		for (usize i = 0; i < sizeof(registers); i++) {
			if (!ktz_initial_value(a, registers[i], expected[i]) ||
			    !ktz_initial_value(b, registers[i], expected[i])) ready = 0;
		}
		if (ready) return;
		delay();
	}
	check("wait-ktz-initial", 0, 1);
}

static void probe_ktz(long a, long b)
{
	static const struct { const char *text; unsigned value; } levels[] = {
		{"0", 0}, {"1", 1}, {"512", 512}, {"1027", 1027},
		{"2047", 2047}, {"128", 128},
	};
	const char *brightness = "/sys/class/backlight/tb371fc-panel-backlight/brightness";
	wait_ktz_initial(a, b);
	check("ktz-max", read_number("/sys/class/backlight/tb371fc-panel-backlight/max_brightness"), 2047);
	/* The bounded poll above is only a readiness barrier, not the receipt. */
	check("ktz-initial-brightness", read_number(brightness), KTZ_INITIAL_BRIGHTNESS);
	ktz_readback(a, KTZ_INITIAL_BRIGHTNESS); ktz_readback(b, KTZ_INITIAL_BRIGHTNESS);
	for (usize i = 0; i < sizeof(levels) / sizeof(levels[0]); i++) {
		check("ktz-request", levels[i].value, levels[i].value);
		check("ktz-sysfs-write", write_file(brightness, levels[i].text), length(levels[i].text));
		check("ktz-sysfs-read", read_number(brightness), levels[i].value);
		ktz_readback(a, levels[i].value); ktz_readback(b, levels[i].value);
	}
	check("ktz-invalid-brightness", write_file(brightness, "2048"), -22);
	check("ktz-invalid-unchanged", read_number(brightness), 128);
	ktz_readback(a, 128); ktz_readback(b, 128);
}

__attribute__((noreturn)) void _start(void)
{
	S5(40, "devtmpfs", "/dev", "devtmpfs", 0, 0);
	S5(40, "proc", "/proc", "proc", 0, 0);
	S5(40, "sysfs", "/sys", "sysfs", 0, 0);
	console_fd = open_path("/dev/ttyMSM0", O_WRONLY);
	if (console_fd < 0) console_fd = open_path("/dev/console", O_WRONLY);
	check("pid1", S1(172, 0), 1);
	struct utsname u;
	check("uname", S1(160, &u), 0);
	check("kernel-release", equal(u.release, "6.12.114-tb371fc-round17"), 1);
	check("aarch64", equal(u.machine, "aarch64"), 1);
	require_text("qemu-profile", "/sys/firmware/devicetree/base/chosen/tb371fc,qemu-consumer-profile", CONSUMER_PROFILE);
	require_text("qemu-model", "/sys/firmware/devicetree/base/model", CONSUMER_MODEL);
#if CONSUMER_PDC_LEGACY
	observe_pdc_legacy();
#endif
#if CONSUMER_LLCC_REFERENCE
	observe_llcc_reference();
#endif
	/* No I2C or brightness writes before the exact QEMU-only DT identity. */
	wait_path("/dev/i2c-3"); wait_path("/dev/i2c-5"); wait_path("/dev/i2c-11");
	require_text("mm-node-name", "/sys/bus/i2c/devices/3-0055/name", "mm8013\n");
	require_text("mm-compatible", "/sys/bus/i2c/devices/3-0055/of_node/compatible", "mitsumi,mm8013");
	long module = open_path("/lib/modules/tb371fc-ktz8866.ko", O_RDONLY);
	check("ktz-module-open", module >= 0, 1);
	check("ktz-module-load", S3(273, module, "", 0), 0);
	S1(57, module);
	wait_path("/sys/bus/i2c/drivers/tb371fc-ktz8866/5-0011");
	wait_path("/sys/bus/i2c/drivers/tb371fc-ktz8866/11-0011");
	check("ktz5-bound", path_exists("/sys/bus/i2c/drivers/tb371fc-ktz8866/5-0011"), 1);
	check("ktz11-bound", path_exists("/sys/bus/i2c/drivers/tb371fc-ktz8866/11-0011"), 1);
	long mm = open_path("/dev/i2c-3", O_RDWR);
	long a = open_path("/dev/i2c-5", O_RDWR), b = open_path("/dev/i2c-11", O_RDWR);
	check("i2c-open", mm >= 0 && a >= 0 && b >= 0, 1);
	probe_mm8013(mm);
	probe_ktz(a, b);
	u16 unused = 0xffff;
	check("mm-still-unknown", read_register(mm, 0x55, 0x06, 2, &unused), -ENXIO);
	batid_unknown(mm);
	S1(57, mm); S1(57, a); S1(57, b);
#if CONSUMER_LLCC_REFERENCE
	llcc_check("complete", 0, 0);
#endif
#if CONSUMER_PDC_LEGACY
	pdc_check("complete", 0, 0);
#endif
	check("complete", 0, 0);
	poweroff();
}

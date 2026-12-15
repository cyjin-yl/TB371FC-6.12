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
#ifndef CONSUMER_ADC5_EVENTS
#define CONSUMER_ADC5_EVENTS 0
#endif
#ifndef CONSUMER_ADC5_MULTI_EVENTS
#define CONSUMER_ADC5_MULTI_EVENTS 0
#endif
#ifndef CONSUMER_ADC5_28_INVENTORY
#define CONSUMER_ADC5_28_INVENTORY 0
#endif
#ifndef CONSUMER_TSENS_REFERENCE
#define CONSUMER_TSENS_REFERENCE 0
#endif
#ifndef CONSUMER_CPUFREQ_REFERENCE
#define CONSUMER_CPUFREQ_REFERENCE 0
#endif
#ifndef CONSUMER_UFS_REFERENCE
#define CONSUMER_UFS_REFERENCE 0
#endif
#ifndef CONSUMER_USB_REFERENCE
#define CONSUMER_USB_REFERENCE 0
#endif
#ifndef CONSUMER_NATIVE_QCE_BWMON
#define CONSUMER_NATIVE_QCE_BWMON 0
#endif
#ifndef CONSUMER_NATIVE_MDSS
#define CONSUMER_NATIVE_MDSS 0
#endif
#ifndef CONSUMER_L3_ICC_MEMORY_EXTRACT
#define CONSUMER_L3_ICC_MEMORY_EXTRACT 0
#endif
#ifndef CONSUMER_NATIVE_VENUS
#define CONSUMER_NATIVE_VENUS 0
#endif
/* TB371FC_L3_ICC_TRACE_WINDOW_MACRO_BEGIN */
#ifndef CONSUMER_L3_ICC_TRACE_WINDOW
#define CONSUMER_L3_ICC_TRACE_WINDOW 0
#endif
#if CONSUMER_L3_ICC_TRACE_WINDOW != 0 && CONSUMER_L3_ICC_TRACE_WINDOW != 1
#error "L3 ICC trace window selection must be zero or one"
#endif
#if CONSUMER_L3_ICC_TRACE_WINDOW && (!CONSUMER_CPUFREQ_REFERENCE || !CONSUMER_NATIVE_VENUS)
#error "L3 ICC trace windows require the complete native Venus CPUFreq input"
#endif
/* TB371FC_L3_ICC_TRACE_WINDOW_MACRO_END */
#if CONSUMER_NATIVE_VENUS != 0 && CONSUMER_NATIVE_VENUS != 1
#error "Native Venus observation selection must be zero or one"
#endif
#if CONSUMER_NATIVE_VENUS && (!CONSUMER_CPUFREQ_REFERENCE || !CONSUMER_NATIVE_MDSS || !CONSUMER_L3_ICC_MEMORY_EXTRACT)
#error "Native Venus observations require CPUFreq, MDSS and the existing read-only primitives"
#endif
#if CONSUMER_L3_ICC_MEMORY_EXTRACT != 0 && CONSUMER_L3_ICC_MEMORY_EXTRACT != 1
#error "L3 memory extraction selection must be zero or one"
#endif
#if CONSUMER_L3_ICC_MEMORY_EXTRACT && (!CONSUMER_CPUFREQ_REFERENCE || !CONSUMER_NATIVE_MDSS || !CONSUMER_ADC5_MULTI_EVENTS)
#error "L3 memory extraction requires native MDSS, CPUFreq and the record writer"
#endif
#if CONSUMER_NATIVE_MDSS && !CONSUMER_NATIVE_QCE_BWMON
#error "Native MDSS requires the combined native QCE/BWMON input"
#endif
#ifndef CONSUMER_USB_MODULE_PROFILE
#define CONSUMER_USB_MODULE_PROFILE "usb21-v1"
#endif
#if CONSUMER_NATIVE_QCE_BWMON && (!CONSUMER_USB_REFERENCE || !CONSUMER_UFS_REFERENCE || !CONSUMER_CPUFREQ_REFERENCE)
#error "Native QCE/BWMON requires the combined USB/UFS/CPUFreq input"
#endif
#if CONSUMER_USB_REFERENCE && !CONSUMER_CPUFREQ_REFERENCE
#error "USB reference requires the retained icc1 CPUFreq profile"
#endif
#if CONSUMER_UFS_REFERENCE && !CONSUMER_CPUFREQ_REFERENCE
#error "UFS reference requires the retained icc1 CPUFreq profile"
#endif
#if CONSUMER_CPUFREQ_REFERENCE && !CONSUMER_TSENS_REFERENCE
#error "CPUFreq reference requires the retained TSENS/ADC28 consumer"
#endif
#if CONSUMER_TSENS_REFERENCE
#if !CONSUMER_ADC5_28_INVENTORY || !CONSUMER_ADC5_MULTI_EVENTS
#error "TSENS reference requires the retained ADC28 six-reference consumer"
#endif
#if !defined(CONSUMER_TSENS_REFERENCE_VERSION) || !defined(CONSUMER_TSENS_REFERENCE_TEMPERATURE) || !defined(CONSUMER_TSENS_REFERENCE_BOOT_MASK)
#error "All synthetic TSENS inputs must be supplied explicitly"
#endif
_Static_assert(CONSUMER_TSENS_REFERENCE_VERSION >= 0 &&
	       CONSUMER_TSENS_REFERENCE_VERSION <= 0xffffffffUL &&
	       (CONSUMER_TSENS_REFERENCE_VERSION >> 28) == 2, "explicit synthetic v2 identity");
_Static_assert(CONSUMER_TSENS_REFERENCE_TEMPERATURE >= 100 &&
	       CONSUMER_TSENS_REFERENCE_TEMPERATURE <= 83900 &&
	       CONSUMER_TSENS_REFERENCE_TEMPERATURE % 100 == 0, "below-trip nonzero reference input");
_Static_assert(CONSUMER_TSENS_REFERENCE_BOOT_MASK == 0xffff, "explicit class-global reference mask");
#endif
#if CONSUMER_ADC5_EVENTS && CONSUMER_ADC5_MULTI_EVENTS
#error "ADC5 single and multi consumers are mutually exclusive"
#endif
#if CONSUMER_ADC5_28_INVENTORY && !CONSUMER_ADC5_MULTI_EVENTS
#error "ADC5 28-channel inventory requires the six-reference multi consumer"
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

#if CONSUMER_ADC5_MULTI_EVENTS
/*
 * /dev/kmsg is a record endpoint: never submit a partial tail as another
 * message. Leave room for the console prefix and printk's terminating NUL.
 */
static __attribute__((noreturn)) void poweroff(void);
static int protocol_record_write(const char *record, usize size)
{
	if (!size || size > 960 || record[size - 1] != '\n') return 0;
	for (usize i = 0; i + 1 < size; i++)
		if ((u8)record[i] < 32 || (u8)record[i] >= 127) return 0;
	for (unsigned calls = 0; calls < 128; calls++) {
		long written = S3(64, console_fd, record, size);
		if (written == -4) continue;
		return written == (long)size;
	}
	return 0;
}
#endif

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
#if CONSUMER_ADC5_MULTI_EVENTS
			if (!protocol_record_write(line_buffer, line_length)) poweroff();
#else
			usize at = 0;
			while (at < line_length) {
				long n = S3(64, console_fd, line_buffer + at, line_length - at);
				if (n <= 0) return;
				at += (usize)n;
			}
#endif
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

#if CONSUMER_ADC5_EVENTS || CONSUMER_ADC5_MULTI_EVENTS
/* The opt-in QEMU consumers perform selected processed-input conversions.
 * Metadata and /proc observations alone do not establish IRQ completion:
 * the host also rejects STATUS1 polling and checks this run's SPMI/GIC trace.
 */
#define ADC5_PATH_CAP 512
#define ADC5_MAX_CPUS 64
#define ADC5_QUIET_SAMPLES 10
#define ADC5_SAMPLE_NS 10000000UL
#define ADC5_EXPECTED_HWIRQ 0x03100012UL
/* Linux v6.12.114 arch/arm64/include/uapi/asm/fcntl.h and asm-generic/fcntl.h.
 * On AArch64, 0x10000 is O_DIRECT; directory opens require 040000 (0x4000).
 */
#define ADC5_ARM64_O_DIRECTORY 040000
#define ADC5_ARM64_O_CLOEXEC 02000000
_Static_assert(sizeof(unsigned long) == 8, "ADC5 receipt requires AArch64 LP64");

struct adc5_dirent {
	unsigned long ino;
	long off;
	u16 reclen;
	u8 type;
	char name[];
};
_Static_assert(__builtin_offsetof(struct adc5_dirent, name) == 19,
	       "Linux getdents64 record layout");
struct adc5_directory {
	long fd;
	usize at, used;
	unsigned reads;
	u8 buf[4096] __attribute__((aligned(8)));
};
struct adc5_identity {
	char entry[64], name[128];
	char path[ADC5_PATH_CAP], parent[ADC5_PATH_CAP];
	char link[ADC5_PATH_CAP], of_node[ADC5_PATH_CAP];
	char driver[ADC5_PATH_CAP], parent_node[ADC5_PATH_CAP];
};
struct adc5_irq_snapshot {
	unsigned long start_ns, end_ns, virq, hwirq, total;
	unsigned cpus;
	unsigned long cpu[ADC5_MAX_CPUS], count[ADC5_MAX_CPUS];
};
#if CONSUMER_ADC5_EVENTS
static const char adc5_node[] =
	"/sys/firmware/devicetree/base/soc@0/spmi@c440000/pmic@0/adc@3100";
#endif
static const char *adc5_attrs[] = {
	"in_voltage_ref_gnd_input", "in_voltage_vref_1p25_input",
	"in_voltage_ref_gnd_label", "in_voltage_vref_1p25_label",
};
static char adc5_line[1024], adc5_proc[128 * 1024];
static usize adc5_line_used;
#if CONSUMER_ADC5_EVENTS
static struct adc5_irq_snapshot adc5_snapshots[23];
#endif

static __attribute__((noreturn)) void adc5_output_failure(void)
{
#if CONSUMER_ADC5_MULTI_EVENTS
	output("TB371FC_ADC5_MULTI_EVENTS_V1 FAIL\n");
#else
	output("TB371FC_ADC5_EVENTS_V1 FAIL\n");
#endif
	poweroff();
}

static void adc5_append(const char *s)
{
	while (*s) {
		if (adc5_line_used == sizeof(adc5_line)) adc5_output_failure();
		adc5_line[adc5_line_used++] = *s++;
	}
}

static void adc5_unsigned(unsigned long value)
{
	char text[24];
	usize n = sizeof(text) - 1;
	text[n] = 0;
	do { text[--n] = '0' + value % 10; value /= 10; } while (value);
	adc5_append(text + n);
}

static void adc5_begin(const char *key, const char *value)
{
	adc5_line_used = 0;
#if CONSUMER_ADC5_MULTI_EVENTS
	adc5_append("TB371FC_ADC5_MULTI_EVENTS_V1 ");
#else
	adc5_append("TB371FC_ADC5_EVENTS_V1 ");
#endif
	adc5_append(key); adc5_append("="); adc5_append(value);
}

static void adc5_field(const char *key, const char *value)
{
	/* Unambiguous one-line tokens; paths are preserved, never truncated. */
	if (!*value) adc5_output_failure();
	for (const char *p = value; *p; p++)
		if ((u8)*p <= 32 || (u8)*p >= 127 || *p == '=')
			adc5_output_failure();
	adc5_append(" "); adc5_append(key); adc5_append("="); adc5_append(value);
}

static void adc5_integer(const char *key, unsigned long value)
{
	adc5_append(" "); adc5_append(key); adc5_append("="); adc5_unsigned(value);
}

static void adc5_signed(const char *key, long value)
{
	adc5_append(" "); adc5_append(key); adc5_append("=");
	if (value < 0) adc5_append("-");
	adc5_unsigned(value < 0 ? 0UL - (unsigned long)value : (unsigned long)value);
}

static void adc5_end(void)
{
	adc5_append("\n");
#if CONSUMER_ADC5_MULTI_EVENTS
	if (!protocol_record_write(adc5_line, adc5_line_used)) adc5_output_failure();
#else
	usize at = 0;
	for (unsigned calls = 0; at < adc5_line_used && calls < 128; calls++) {
		long n = S3(64, console_fd, adc5_line + at, adc5_line_used - at);
		if (n == -4) continue;
		if (n <= 0 || (usize)n > adc5_line_used - at) adc5_output_failure();
		at += (usize)n;
	}
	if (at != adc5_line_used) adc5_output_failure();
#endif
}

static __attribute__((noreturn)) void adc5_abort(const char *step, long code)
{
	adc5_begin("record", "error"); adc5_field("step", step);
	adc5_signed("code", code); adc5_end();
	adc5_output_failure();
}

static void adc5_check(const char *step, long actual, long expected)
{
	adc5_begin("step", step); adc5_signed("actual", actual);
	adc5_signed("expected", expected); adc5_end();
	if (actual != expected) adc5_output_failure();
}

#if CONSUMER_ADC5_EVENTS
static void adc5_metadata(const char *key, const char *value)
{
	adc5_begin("record", "metadata"); adc5_field("key", key);
	adc5_field("value", value); adc5_end();
}
#endif

static int adc5_copy(char *dst, usize cap, const char *src)
{
	usize n = length(src);
	if (n >= cap) return 0;
	for (usize i = 0; i <= n; i++) dst[i] = src[i];
	return 1;
}

static int adc5_path(char *dst, const char *dir, const char *leaf)
{
	usize a = length(dir), b = length(leaf);
	if (a + b + 2 > ADC5_PATH_CAP) return 0;
	for (usize i = 0; i < a; i++) dst[i] = dir[i];
	dst[a++] = '/';
	for (usize i = 0; i <= b; i++) dst[a + i] = leaf[i];
	return 1;
}

static int adc5_prefix(const char *text, const char *prefix)
{
	while (*prefix) if (*text++ != *prefix++) return 0;
	return 1;
}

static int adc5_normalize(const char *dir, const char *target, char *out)
{
	const char *parts[2] = {target[0] == '/' ? "/" : dir, target};
	usize used = 1;
	out[0] = '/'; out[1] = 0;
	for (unsigned part = 0; part < 2; part++) {
		const char *p = parts[part];
		if (part == 0 && *p != '/') return 0;
		while (*p) {
			while (*p == '/') p++;
			const char *first = p;
			while (*p && *p != '/') {
				if ((u8)*p <= 32 || (u8)*p >= 127 || *p == '=') return 0;
				p++;
			}
			usize n = (usize)(p - first);
			if (!n || (n == 1 && first[0] == '.')) continue;
			if (n == 2 && first[0] == '.' && first[1] == '.') {
				if (used == 1) return 0;
				while (used > 1 && out[used - 1] != '/') used--;
				if (used > 1) used--;
			} else {
				if (used + n + 2 > ADC5_PATH_CAP) return 0;
				if (used > 1) out[used++] = '/';
				for (usize i = 0; i < n; i++) out[used++] = first[i];
			}
			out[used] = 0;
		}
	}
	return 1;
}

static long adc5_read_all(const char *path, char *buf, usize cap)
{
	long fd = open_path(path, O_RDONLY);
	if (fd < 0) return fd;
	usize used = 0;
	long result = -7;
	for (unsigned calls = 0; calls < 256; calls++) {
		char extra;
		usize room = cap - 1 - used;
		long n = S3(63, fd, room ? buf + used : &extra, room ? room : 1);
		if (n == -4) continue;
		if (n < 0) { result = n; break; }
		if (!n) { buf[used] = 0; result = (long)used; break; }
		if (!room || (usize)n > room) break;
		used += (usize)n;
	}
	long closed = S1(57, fd);
	return result >= 0 && closed < 0 ? closed : result;
}

static long adc5_read_link(const char *path, char *target)
{
	for (unsigned calls = 0; calls < 64; calls++) {
		long n = S4(78, AT_FDCWD, path, target, ADC5_PATH_CAP);
		if (n == -4) continue;
		if (n <= 0) return n < 0 ? n : -22;
		if ((usize)n >= ADC5_PATH_CAP) return -7;
		for (long i = 0; i < n; i++)
			if ((u8)target[i] <= 32 || (u8)target[i] >= 127 || target[i] == '=') return -22;
		target[n] = 0;
		return n;
	}
	return -4;
}

static long adc5_target(const char *dir, const char *leaf, char *raw, char *canonical)
{
	char path[ADC5_PATH_CAP];
	if (!adc5_path(path, dir, leaf)) return -7;
	long n = adc5_read_link(path, raw);
	if (n < 0) return n;
	return adc5_normalize(dir, raw, canonical) ? 1 : -22;
}

static long adc5_dir_open(struct adc5_directory *dir, const char *path)
{
	dir->at = dir->used = 0; dir->reads = 0;
	dir->fd = open_path(path, O_RDONLY | ADC5_ARM64_O_DIRECTORY | ADC5_ARM64_O_CLOEXEC);
	return dir->fd;
}

static long adc5_dir_next(struct adc5_directory *dir, char *name, usize cap)
{
	while (dir->at == dir->used) {
		if (dir->reads++ == 64) return -7;
		long n = S3(61, dir->fd, dir->buf, sizeof(dir->buf));
		if (n == -4) continue;
		if (n <= 0) return n;
		if ((usize)n > sizeof(dir->buf)) return -7;
		dir->at = 0; dir->used = (usize)n;
	}
	usize remaining = dir->used - dir->at;
	if (remaining < 20) return -22;
	const struct adc5_dirent *entry = (const struct adc5_dirent *)(dir->buf + dir->at);
	if (entry->reclen < 20 || entry->reclen > remaining || (entry->reclen & 7)) return -22;
	usize n = 0, room = entry->reclen - 19;
	while (n < room && entry->name[n]) n++;
	if (!n || n == room || n >= cap) return -7;
	for (usize i = 0; i <= n; i++) name[i] = entry->name[i];
	dir->at += entry->reclen;
	return 1;
}

static int adc5_iio_entry(const char *name)
{
	if (!adc5_prefix(name, "iio:device")) return 0;
	const char *p = name + 10;
	if (!*p) return 0;
	for (; *p; p++) if (*p < '0' || *p > '9') return 0;
	return 1;
}

#if CONSUMER_ADC5_EVENTS
static long adc5_find_iio(struct adc5_identity *id)
{
	const char *root = "/sys/bus/iio/devices";
	struct adc5_directory dir;
	long rc = adc5_dir_open(&dir, root);
	if (rc < 0) return rc == -2 ? 0 : rc;
	char entry[256], link[ADC5_PATH_CAP], path[ADC5_PATH_CAP];
	char raw[ADC5_PATH_CAP], node[ADC5_PATH_CAP];
	unsigned found = 0;
	while ((rc = adc5_dir_next(&dir, entry, sizeof(entry))) > 0) {
		if (!adc5_iio_entry(entry)) continue;
		rc = adc5_target(root, entry, link, path);
		if (rc < 0) break;
		usize a = length(path), b = length(entry);
		if (!adc5_prefix(path, "/sys/devices/") || a <= b ||
		    path[a - b - 1] != '/' || !equal(path + a - b, entry)) { rc = -22; break; }
		rc = adc5_target(path, "of_node", raw, node);
		if (rc == -2) continue;
		if (rc < 0) break;
		if (!equal(node, adc5_node)) continue;
		if (found++) { rc = -17; break; }
		if (!adc5_copy(id->entry, sizeof(id->entry), entry) ||
		    !adc5_copy(id->path, sizeof(id->path), path) ||
		    !adc5_copy(id->link, sizeof(id->link), link) ||
		    !adc5_copy(id->of_node, sizeof(id->of_node), raw) ||
		    !adc5_copy(id->parent, sizeof(id->parent), path)) { rc = -7; break; }
		id->parent[a - b - 1] = 0;
	}
	long closed = S1(57, dir.fd);
	if (rc < 0) return rc;
	if (closed < 0) return closed;
	if (!found) return 0;
	rc = adc5_target(id->parent, "driver", id->driver, node);
	if (rc < 0) return rc == -2 ? 0 : rc;
	if (!equal(node, "/sys/bus/platform/drivers/qcom-spmi-adc5")) return -22;
	rc = adc5_target(id->parent, "of_node", id->parent_node, node);
	if (rc < 0) return rc == -2 ? 0 : rc;
	if (!equal(node, adc5_node)) return -22;
	if (!adc5_path(path, id->path, "name")) return -7;
	rc = adc5_read_all(path, id->name, sizeof(id->name));
	if (rc <= 1 || id->name[rc - 1] != '\n') return rc < 0 ? rc : -22;
	id->name[--rc] = 0;
	for (long i = 0; i < rc; i++)
		if ((u8)id->name[i] <= 32 || (u8)id->name[i] >= 127 || id->name[i] == '=') return -22;
	return 1;
}
#endif

static long adc5_references(const struct adc5_identity *id)
{
	struct adc5_directory dir;
	long rc = adc5_dir_open(&dir, id->path);
	long closed;
	if (rc < 0) return rc;
	char entry[256];
	unsigned seen = 0;
	while ((rc = adc5_dir_next(&dir, entry, sizeof(entry))) > 0) {
		for (unsigned i = 0; i < 4; i++) if (equal(entry, adc5_attrs[i])) {
			if (seen & (1U << i)) { rc = -17; goto done; }
			seen |= 1U << i;
		}
	}
done:
	closed = S1(57, dir.fd);
	if (rc < 0) return rc;
	if (closed < 0) return closed;
	if (seen != 15) return -2;
	const char *labels[] = {"ref_gnd\n", "vref_1p25\n"};
	for (unsigned i = 0; i < 2; i++) {
		char path[ADC5_PATH_CAP], label[64];
		if (!adc5_path(path, id->path, adc5_attrs[i + 2])) return -7;
		rc = adc5_read_all(path, label, sizeof(label));
		if (rc < 0) return rc;
		if ((usize)rc != length(labels[i]) || !equal(label, labels[i])) return -22;
	}
	return 1;
}

static unsigned long adc5_now(void)
{
	struct timespec t;
	long rc = S2(113, 1, &t);
	if (rc != 0) adc5_abort("clock-monotonic", rc);
	if (t.sec < 0 || t.nsec < 0 || t.nsec >= 1000000000L ||
	    (unsigned long)t.sec > (~0UL - (unsigned long)t.nsec) / 1000000000UL)
		adc5_abort("clock-range", -75);
	return (unsigned long)t.sec * 1000000000UL + (unsigned long)t.nsec;
}

static unsigned long adc5_sleep_sample(unsigned long earliest)
{
	unsigned long start = adc5_now();
	if (start < earliest) adc5_abort("clock-regressed", -22);
	if (start > ~0UL - ADC5_SAMPLE_NS) adc5_abort("sleep-overflow", -75);
	unsigned long deadline = start + ADC5_SAMPLE_NS, previous = start;
	for (unsigned calls = 0; calls < 64; calls++) {
		unsigned long now = adc5_now();
		if (now < previous) adc5_abort("clock-regressed", -22);
		if (now >= deadline) return deadline;
		previous = now;
		unsigned long remaining = deadline - now;
		struct timespec t = {(long)(remaining / 1000000000UL),
			(long)(remaining % 1000000000UL)};
		long rc = S2(101, &t, 0);
		if (rc != 0 && rc != -4) adc5_abort("quiet-sleep", rc);
	}
	adc5_abort("quiet-sleep-bounded", -4);
}

static int adc5_space(char c) { return c == ' ' || c == '\t'; }

static int adc5_word(const char **cursor, const char *end, const char **word, usize *size)
{
	const char *p = *cursor;
	while (p < end && adc5_space(*p)) p++;
	*word = p;
	while (p < end && !adc5_space(*p)) p++;
	*size = (usize)(p - *word); *cursor = p;
	return *size != 0;
}

static int adc5_word_is(const char *word, usize size, const char *text)
{
	if (size != length(text)) return 0;
	for (usize i = 0; i < size; i++) if (word[i] != text[i]) return 0;
	return 1;
}

static int adc5_decimal(const char *word, usize size, unsigned long limit, unsigned long *value)
{
	if (!size) return 0;
	unsigned long result = 0;
	for (usize i = 0; i < size; i++) {
		if (word[i] < '0' || word[i] > '9') return 0;
		unsigned long digit = (unsigned long)(word[i] - '0');
		if (digit > limit || result > (limit - digit) / 10) return 0;
		result = result * 10 + digit;
	}
	*value = result; return 1;
}

static int adc5_number_word(const char **cursor, const char *end, unsigned long limit,
			    unsigned long *value)
{
	const char *word; usize size;
	return adc5_word(cursor, end, &word, &size) && adc5_decimal(word, size, limit, value);
}

#if CONSUMER_ADC5_EVENTS
static int adc5_irq_row(const char *p, const char *end, struct adc5_irq_snapshot *snapshot)
{
	const char *word; usize size;
	unsigned long virq, hwirq, counts[ADC5_MAX_CPUS], total = 0;
	if (!adc5_word(&p, end, &word, &size)) return 0;
	/* Architecture summary lines are not numbered IRQ rows. */
	if (word[0] < '0' || word[0] > '9') return 0;
	if (size < 2 || word[size - 1] != ':' ||
	    !adc5_decimal(word, size - 1, 0xffffffffUL, &virq)) return -22;
	for (unsigned i = 0; i < snapshot->cpus; i++) {
		if (!adc5_number_word(&p, end, 0xffffffffUL, &counts[i]) ||
		    total > ~0UL - counts[i]) return -75;
		total += counts[i];
	}
	if (!adc5_word(&p, end, &word, &size)) return -22;
	if (!adc5_word_is(word, size, "pmic_arb")) return 0;
	if (!adc5_number_word(&p, end, 0xffffffffUL, &hwirq) ||
	    !adc5_word(&p, end, &word, &size)) return -22;
	int edge = adc5_word_is(word, size, "Edge");
	if (!adc5_word(&p, end, &word, &size)) return -22;
	if (!adc5_word_is(word, size, "pm-adc5")) return 0;
	if (adc5_word(&p, end, &word, &size)) return -22;
	unsigned long sid = (hwirq >> 28) & 15, periph = (hwirq >> 20) & 255;
	unsigned long bit = (hwirq >> 16) & 7, apid = hwirq & 1023;
	if (sid != 0 || periph != 0x31 || bit != 0) return 0;
	if (!edge || hwirq != ((sid << 28) | (periph << 20) | (bit << 16) | apid)) return -22;
	snapshot->virq = virq; snapshot->hwirq = hwirq; snapshot->total = total;
	for (unsigned i = 0; i < snapshot->cpus; i++) snapshot->count[i] = counts[i];
	return 1;
}

static void adc5_read_irq(struct adc5_irq_snapshot *snapshot)
{
	snapshot->start_ns = adc5_now();
	long n = adc5_read_all("/proc/interrupts", adc5_proc, sizeof(adc5_proc));
	if (n <= 0) adc5_abort("interrupts-read-eof", n < 0 ? n : -22);
	for (long i = 0; i < n; i++)
		if (((u8)adc5_proc[i] < 32 && adc5_proc[i] != '\n' && adc5_proc[i] != '\t') ||
		    (u8)adc5_proc[i] >= 127) adc5_abort("interrupts-text", -22);
	const char *p = adc5_proc, *end = adc5_proc + n, *line = p;
	while (line < end && *line != '\n') line++;
	if (line == end) adc5_abort("interrupts-header", -22);
	snapshot->cpus = 0;
	const char *word; usize size;
	while (adc5_word(&p, line, &word, &size)) {
		unsigned long cpu;
		if (snapshot->cpus == ADC5_MAX_CPUS || size <= 3 ||
		    word[0] != 'C' || word[1] != 'P' || word[2] != 'U' ||
		    !adc5_decimal(word + 3, size - 3, 0xffffffffUL, &cpu) ||
		    (snapshot->cpus && cpu <= snapshot->cpu[snapshot->cpus - 1]))
			adc5_abort("interrupts-cpu-header", -22);
		snapshot->cpu[snapshot->cpus++] = cpu;
	}
	if (!snapshot->cpus) adc5_abort("interrupts-cpu-empty", -22);
	unsigned found = 0;
	p = line + 1;
	while (p < end) {
		line = p;
		while (line < end && *line != '\n') line++;
		if (line == end) adc5_abort("interrupts-line-eof", -22);
		int rc = adc5_irq_row(p, line, snapshot);
		if (rc < 0) adc5_abort("interrupts-row", rc);
		if (rc && found++) adc5_abort("interrupts-row-duplicate", -17);
		p = line + 1;
	}
	if (!found) adc5_abort("interrupts-row-missing", -2);
	snapshot->end_ns = adc5_now();
	if (snapshot->end_ns < snapshot->start_ns) adc5_abort("clock-regressed", -22);
}

static void adc5_emit_irq(const char *phase, unsigned sample, const struct adc5_irq_snapshot *s)
{
	adc5_begin("record", "irq"); adc5_field("phase", phase);
	adc5_integer("sample", sample); adc5_integer("start_ns", s->start_ns);
	adc5_integer("end_ns", s->end_ns); adc5_integer("virq", s->virq);
	adc5_integer("hwirq", s->hwirq); adc5_integer("sid", (s->hwirq >> 28) & 15);
	adc5_integer("periph", (s->hwirq >> 20) & 255);
	adc5_integer("irq", (s->hwirq >> 16) & 7); adc5_integer("apid", s->hwirq & 1023);
	adc5_integer("cpus", s->cpus); adc5_integer("total", s->total); adc5_end();
	for (unsigned i = 0; i < s->cpus; i++) {
		adc5_begin("record", "irq-cpu"); adc5_field("phase", phase);
		adc5_integer("sample", sample); adc5_integer("cpu", s->cpu[i]);
		adc5_integer("count", s->count[i]); adc5_end();
	}
}
#endif

static int adc5_irq_delta(const struct adc5_irq_snapshot *before,
			  const struct adc5_irq_snapshot *after, unsigned long delta)
{
	if (before->virq != after->virq || before->hwirq != after->hwirq ||
	    before->cpus != after->cpus || after->start_ns < before->end_ns ||
	    before->total > ~0UL - delta || after->total != before->total + delta) return 0;
	for (unsigned i = 0; i < before->cpus; i++)
		if (before->cpu[i] != after->cpu[i] || after->count[i] < before->count[i] ||
		    (delta == 0 && after->count[i] != before->count[i])) return 0;
	return 1;
}

#if CONSUMER_ADC5_EVENTS
static int adc5_quiet(const char *phase, unsigned first,
		      const struct adc5_irq_snapshot *anchor)
{
	const struct adc5_irq_snapshot *previous = anchor;
	for (unsigned i = 0; i < ADC5_QUIET_SAMPLES; i++) {
		unsigned long deadline = adc5_sleep_sample(previous->end_ns);
		struct adc5_irq_snapshot *current = &adc5_snapshots[first + i];
		adc5_read_irq(current); adc5_emit_irq(phase, i + 1, current);
		if (current->start_ns < deadline) adc5_abort("clock-regressed", -22);
		if (!adc5_irq_delta(previous, current, 0)) return 0;
		previous = current;
	}
	return previous->end_ns >= anchor->end_ns &&
		previous->end_ns - anchor->end_ns >= ADC5_QUIET_SAMPLES * ADC5_SAMPLE_NS;
}

static void adc5_convert(const struct adc5_identity *id, unsigned seq,
			 const struct adc5_irq_snapshot *before,
			 struct adc5_irq_snapshot *after)
{
	const char *values[] = {"0\n", "1250021\n"};
	const char *value_steps[] = {"ref0-value", "ref1-value"};
	const char *irq_steps[] = {"ref0-irq-delta", "ref1-irq-delta"};
	const char *phases[] = {"ref0-after", "ref1-after"};
	const long expected[] = {0, 1250021};
	char path[ADC5_PATH_CAP], value[64];
	if (seq > 1 || !adc5_path(path, id->path, adc5_attrs[seq])) adc5_abort("input-path", -22);
	unsigned long start = adc5_now();
	if (start < before->end_ns) adc5_abort("clock-regressed", -22);
	adc5_begin("record", "conversion-begin"); adc5_integer("seq", seq);
	adc5_integer("channel", seq); adc5_integer("mono_ns", start); adc5_end();
	/* One open/read-to-EOF only. Reading _input invokes the real ADC driver;
	 * the EOF check on this same descriptor is not a second conversion.
	 */
	long n = adc5_read_all(path, value, sizeof(value));
	if (n < 0) adc5_abort("processed-input-read", n);
	unsigned long finish = adc5_now();
	if (finish < start) adc5_abort("clock-regressed", -22);
	adc5_begin("record", "value"); adc5_integer("seq", seq);
	adc5_integer("channel", seq); adc5_integer("mono_ns", finish);
	adc5_integer("bytes", (unsigned long)n); adc5_append(" text_hex=");
	static const char digits[] = "0123456789abcdef";
	for (long i = 0; i < n; i++) {
		char byte[3] = {digits[(u8)value[i] >> 4], digits[(u8)value[i] & 15], 0};
		adc5_append(byte);
	}
	adc5_end();
	int exact = (usize)n == length(values[seq]) && equal(value, values[seq]);
	adc5_check(value_steps[seq], exact ? expected[seq] : -1000, expected[seq]);
	adc5_read_irq(after); adc5_emit_irq(phases[seq], 0, after);
	if (after->start_ns < finish) adc5_abort("clock-regressed", -22);
	adc5_check(irq_steps[seq], adc5_irq_delta(before, after, 1), 1);
}

static void observe_adc5_events(void)
{
	struct adc5_identity id;
	long rc = 0;
	for (unsigned attempt = 0; attempt < 300; attempt++) {
		rc = adc5_find_iio(&id);
		if (rc < 0) adc5_abort("iio-discovery", rc);
		if (rc == 1) break;
		delay();
	}
	adc5_check("iio-identity", rc, 1);
	adc5_metadata("iio-device", id.entry); adc5_metadata("iio-name", id.name);
	adc5_metadata("iio-link", id.link); adc5_metadata("iio-of-node", id.of_node);
	adc5_metadata("parent-driver", id.driver); adc5_metadata("parent-of-node", id.parent_node);
	rc = adc5_references(&id);
	if (rc < 0) adc5_abort("reference-attributes", rc);
	adc5_check("reference-attributes", rc, 1);
	adc5_metadata("ref0-attribute", adc5_attrs[0]); adc5_metadata("ref1-attribute", adc5_attrs[1]);
	adc5_metadata("ref0-label", "ref_gnd"); adc5_metadata("ref1-label", "vref_1p25");
	adc5_read_irq(&adc5_snapshots[0]); adc5_emit_irq("baseline", 0, &adc5_snapshots[0]);
	/* APID 0x12 is the fixed QEMU profile's map, not a silicon constant. */
	adc5_check("irq-identity", adc5_snapshots[0].hwirq == ADC5_EXPECTED_HWIRQ, 1);
	adc5_check("baseline-quiet", adc5_quiet("baseline-quiet", 1, &adc5_snapshots[0]), 1);
	adc5_convert(&id, 0, &adc5_snapshots[10], &adc5_snapshots[11]);
	adc5_convert(&id, 1, &adc5_snapshots[11], &adc5_snapshots[12]);
	adc5_check("final-quiet", adc5_quiet("final-quiet", 13, &adc5_snapshots[12]), 1);
}
#endif

#if CONSUMER_ADC5_MULTI_EVENTS
/* Six QEMU-only processed conversions. A snapshot is one complete proc read
 * containing all three child rows, not three opens or a hardware-atomic read.
 * Reference APIDs are checked alongside dynamic IIO and Linux IRQ identities.
 */
#define ADC5_MULTI_ENDPOINTS 3
#define ADC5_MULTI_CPUS 8
struct adc5_multi_endpoint {
	unsigned sid, apid;
	unsigned long hwirq;
	const char *node;
};
static const struct adc5_multi_endpoint adc5_multi_endpoints[] = {
	{ 0, 18, 0x03100012UL,
	  "/sys/firmware/devicetree/base/soc@0/spmi@c440000/pmic@0/adc@3100" },
	{ 2, 16, 0x23100010UL,
	  "/sys/firmware/devicetree/base/soc@0/spmi@c440000/pmic@2/adc@3100" },
	{ 4, 19, 0x43100013UL,
	  "/sys/firmware/devicetree/base/soc@0/spmi@c440000/pmic@4/adc@3100" },
};
struct adc5_multi_snapshot {
	struct adc5_irq_snapshot endpoint[ADC5_MULTI_ENDPOINTS];
};
static struct adc5_multi_snapshot adc5_multi_snapshots[27];

static void adc5_multi_metadata(unsigned endpoint, const char *key, const char *value)
{
	adc5_begin("record", "metadata");
	adc5_integer("sid", adc5_multi_endpoints[endpoint].sid);
	adc5_field("key", key); adc5_field("value", value); adc5_end();
}

static long adc5_multi_find_iio(struct adc5_identity ids[ADC5_MULTI_ENDPOINTS])
{
	const char *root = "/sys/bus/iio/devices";
	struct adc5_directory dir;
	long rc = adc5_dir_open(&dir, root);
	if (rc < 0) return rc == -2 ? 0 : rc;
	char entry[256], link[ADC5_PATH_CAP], path[ADC5_PATH_CAP];
	char raw[ADC5_PATH_CAP], node[ADC5_PATH_CAP];
	unsigned found = 0;
	while ((rc = adc5_dir_next(&dir, entry, sizeof(entry))) > 0) {
		if (!adc5_iio_entry(entry)) continue;
		rc = adc5_target(root, entry, link, path);
		if (rc < 0) break;
		usize a = length(path), b = length(entry);
		if (!adc5_prefix(path, "/sys/devices/") || a <= b ||
		    path[a - b - 1] != '/' || !equal(path + a - b, entry)) { rc = -22; break; }
		rc = adc5_target(path, "of_node", raw, node);
		if (rc == -2) continue;
		if (rc < 0) break;
		unsigned endpoint = 0;
		while (endpoint < ADC5_MULTI_ENDPOINTS &&
		       !equal(node, adc5_multi_endpoints[endpoint].node)) endpoint++;
		if (endpoint == ADC5_MULTI_ENDPOINTS) continue;
		if (found & (1U << endpoint)) { rc = -17; break; }
		found |= 1U << endpoint;
		struct adc5_identity *id = &ids[endpoint];
		if (!adc5_copy(id->entry, sizeof(id->entry), entry) ||
		    !adc5_copy(id->path, sizeof(id->path), path) ||
		    !adc5_copy(id->link, sizeof(id->link), link) ||
		    !adc5_copy(id->of_node, sizeof(id->of_node), raw) ||
		    !adc5_copy(id->parent, sizeof(id->parent), path)) { rc = -7; break; }
		id->parent[a - b - 1] = 0;
	}
	long closed = S1(57, dir.fd);
	if (rc < 0) return rc;
	if (closed < 0) return closed;
	if (found != (1U << ADC5_MULTI_ENDPOINTS) - 1) return 0;
	for (unsigned endpoint = 0; endpoint < ADC5_MULTI_ENDPOINTS; endpoint++) {
		struct adc5_identity *id = &ids[endpoint];
		rc = adc5_target(id->parent, "driver", id->driver, node);
		if (rc < 0) return rc == -2 ? 0 : rc;
		if (!equal(node, "/sys/bus/platform/drivers/qcom-spmi-adc5")) return -22;
		rc = adc5_target(id->parent, "of_node", id->parent_node, node);
		if (rc < 0) return rc == -2 ? 0 : rc;
		if (!equal(node, adc5_multi_endpoints[endpoint].node)) return -22;
		if (!adc5_path(path, id->path, "name")) return -7;
		rc = adc5_read_all(path, id->name, sizeof(id->name));
		if (rc <= 1 || id->name[rc - 1] != '\n') return rc < 0 ? rc : -22;
		id->name[--rc] = 0;
		for (long i = 0; i < rc; i++)
			if ((u8)id->name[i] <= 32 || (u8)id->name[i] >= 127 || id->name[i] == '=') return -22;
		for (unsigned peer = 0; peer < endpoint; peer++)
			if (equal(id->entry, ids[peer].entry) || equal(id->path, ids[peer].path) ||
			    equal(id->parent, ids[peer].parent)) return -17;
	}
	return 1;
}

#if CONSUMER_ADC5_28_INVENTORY
/* Linux 6.12.114 ADC5 type plus explicit DT label determines these names.
 * Directory enumeration and the generic IIO label getter do not read_raw.
 * Only adc5_multi_convert() below opens a processed input, for ref0/ref1.
 */
struct adc5_inventory_channel {
	unsigned sid, selector;
	const char *type, *label;
};
static const struct adc5_inventory_channel adc5_inventory_channels[] = {
	{ 0, 0x00, "voltage", "ref_gnd" },
	{ 0, 0x01, "voltage", "vref_1p25" },
	{ 0, 0x06, "temp", "die_temp" },
	{ 0, 0x4c, "temp", "xo_therm" },
	{ 0, 0x4d, "temp", "skin_therm" },
	{ 0, 0x4e, "temp", "pa_therm1" },
	{ 0, 0x83, "voltage", "vph_pwr" },
	{ 0, 0x85, "voltage", "vcoin" },
	{ 2, 0x00, "voltage", "ref_gnd" },
	{ 2, 0x01, "voltage", "vref_1p25" },
	{ 2, 0x06, "temp", "die_temp" },
	{ 2, 0x07, "voltage", "usb_in_i_uv" },
	{ 2, 0x08, "voltage", "usb_in_v_div_16" },
	{ 2, 0x09, "temp", "chg_temp" },
	{ 2, 0x0e, "temp", "smb1390_therm" },
	{ 2, 0x1e, "voltage", "chg_mid" },
	{ 2, 0x4b, "temp", "bat_id" },
	{ 2, 0x4e, "temp", "smb1355_therm" },
	{ 2, 0x4f, "temp", "conn_therm" },
	{ 2, 0x83, "voltage", "vph_pwr" },
	{ 2, 0x99, "voltage", "chg_sbux" },
	{ 4, 0x00, "voltage", "ref_gnd" },
	{ 4, 0x01, "voltage", "vref_1p25" },
	{ 4, 0x06, "temp", "die_temp" },
	{ 4, 0x4d, "temp", "camera_flash_therm" },
	{ 4, 0x4e, "temp", "skin_msm_therm" },
	{ 4, 0x4f, "temp", "pa_therm2" },
	{ 4, 0x83, "voltage", "vph_pwr" },
};
_Static_assert(sizeof(adc5_inventory_channels) / sizeof(adc5_inventory_channels[0]) == 28,
	       "exact ADC5 declaration inventory");

static int adc5_inventory_name(char name[96], const struct adc5_inventory_channel *channel,
			       int label)
{
	const char *parts[] = { "in_", channel->type, "_", channel->label,
			       label ? "_label" : "_input" };
	usize at = 0;
	for (unsigned i = 0; i < 5; i++) {
		usize n = length(parts[i]);
		if (n >= 96 - at) return 0;
		for (usize j = 0; j < n; j++) name[at++] = parts[i][j];
	}
	name[at] = 0;
	return 1;
}

static int adc5_inventory_suffix(const char *name, const char *suffix)
{
	usize n = length(name), s = length(suffix);
	return n >= s && equal(name + n - s, suffix);
}

static void adc5_inventory_begin(const char *record)
{
	adc5_line_used = 0;
	adc5_append("TB371FC_ADC5_28_INVENTORY_V1 record=");
	adc5_append(record);
}

static long adc5_observe_inventory(const struct adc5_identity *id, unsigned sid)
{
	struct adc5_directory dir;
	long rc = adc5_dir_open(&dir, id->path);
	long closed;
	if (rc < 0) return rc;
	char entry[256], attribute[96];
	u32 wanted = 0, input_seen = 0, label_seen = 0;
	unsigned input_count = 0, label_count = 0;
	for (unsigned i = 0; i < 28; i++)
		if (adc5_inventory_channels[i].sid == sid) wanted |= 1U << i;
	while ((rc = adc5_dir_next(&dir, entry, sizeof(entry))) > 0) {
		if (!adc5_prefix(entry, "in_")) continue;
		int is_label = adc5_inventory_suffix(entry, "_label");
		if (!is_label && !adc5_inventory_suffix(entry, "_input")) continue;
		unsigned i = 0;
		for (; i < 28; i++) {
			const struct adc5_inventory_channel *channel = &adc5_inventory_channels[i];
			if (channel->sid != sid) continue;
			if (!adc5_inventory_name(attribute, channel, is_label)) { rc = -7; goto done; }
			if (equal(entry, attribute)) break;
		}
		if (i == 28) { rc = -22; break; }
		u32 *seen = is_label ? &label_seen : &input_seen;
		if (*seen & (1U << i)) { rc = -17; break; }
		*seen |= 1U << i;
		if (is_label) label_count++; else input_count++;
	}
done:
	closed = S1(57, dir.fd);
	if (rc < 0) return rc;
	if (closed < 0) return closed;
	if (!wanted || input_seen != wanted || label_seen != wanted) return -2;
	for (unsigned i = 0; i < 28; i++) {
		const struct adc5_inventory_channel *channel = &adc5_inventory_channels[i];
		if (channel->sid != sid) continue;
		char input[96], path[ADC5_PATH_CAP], value[64];
		if (!adc5_inventory_name(attribute, channel, 1) ||
		    !adc5_inventory_name(input, channel, 0) || !adc5_path(path, id->path, attribute)) return -7;
		/* attribute is always the label name; input is emitted but never opened. */
		rc = adc5_read_all(path, value, sizeof(value));
		if (rc <= 0) return rc < 0 ? rc : -22;
		usize expected = length(channel->label);
		if ((usize)rc != expected + 1 || value[rc - 1] != '\n') return -22;
		value[rc - 1] = 0;
		if (!equal(value, channel->label)) return -22;
		adc5_inventory_begin("channel");
		adc5_integer("sid", sid); adc5_integer("selector", channel->selector);
		adc5_field("iio", id->entry); adc5_field("type", channel->type);
		adc5_field("input", input); adc5_field("label_attribute", attribute);
		adc5_field("label", value); adc5_end();
	}
	adc5_inventory_begin("endpoint"); adc5_integer("sid", sid);
	adc5_field("iio", id->entry); adc5_integer("inputs", input_count);
	adc5_integer("labels", label_count); adc5_end();
	return input_count;
}
#endif

static int adc5_multi_irq_row(const char *p, const char *end,
			     struct adc5_multi_snapshot *snapshot, unsigned *found)
{
	const char *word; usize size;
	unsigned long virq, hwirq, counts[ADC5_MULTI_CPUS], total = 0;
	unsigned cpus = snapshot->endpoint[0].cpus;
	if (!adc5_word(&p, end, &word, &size)) return 0;
	if (word[0] < '0' || word[0] > '9') return 0;
	if (size < 2 || word[size - 1] != ':' ||
	    !adc5_decimal(word, size - 1, 0xffffffffUL, &virq)) return -22;
	for (unsigned i = 0; i < cpus; i++) {
		if (!adc5_number_word(&p, end, 0xffffffffUL, &counts[i]) ||
		    total > ~0UL - counts[i]) return -75;
		total += counts[i];
	}
	if (!adc5_word(&p, end, &word, &size)) return -22;
	if (!adc5_word_is(word, size, "pmic_arb")) return 0;
	if (!adc5_number_word(&p, end, 0xffffffffUL, &hwirq) ||
	    !adc5_word(&p, end, &word, &size)) return -22;
	int edge = adc5_word_is(word, size, "Edge");
	if (!adc5_word(&p, end, &word, &size)) return -22;
	if (!adc5_word_is(word, size, "pm-adc5")) return 0;
	if (adc5_word(&p, end, &word, &size)) return -22;
	unsigned long sid = (hwirq >> 28) & 15, periph = (hwirq >> 20) & 255;
	unsigned long bit = (hwirq >> 16) & 7, apid = hwirq & 1023;
	unsigned endpoint = 0;
	while (endpoint < ADC5_MULTI_ENDPOINTS && adc5_multi_endpoints[endpoint].sid != sid) endpoint++;
	if (endpoint == ADC5_MULTI_ENDPOINTS || periph != 0x31 || bit != 0) return 0;
	if (!virq || virq > 0x7fffffffUL || !edge ||
	    hwirq != ((sid << 28) | (periph << 20) | (bit << 16) | apid)) return -22;
	if (*found & (1U << endpoint)) return -17;
	*found |= 1U << endpoint;
	struct adc5_irq_snapshot *row = &snapshot->endpoint[endpoint];
	row->virq = virq; row->hwirq = hwirq; row->total = total;
	for (unsigned i = 0; i < cpus; i++) row->count[i] = counts[i];
	return 1;
}

static void adc5_multi_read_irq(struct adc5_multi_snapshot *snapshot)
{
	unsigned long start = adc5_now();
	long n = adc5_read_all("/proc/interrupts", adc5_proc, sizeof(adc5_proc));
	if (n <= 0) adc5_abort("interrupts-read-eof", n < 0 ? n : -22);
	for (long i = 0; i < n; i++)
		if (((u8)adc5_proc[i] < 32 && adc5_proc[i] != '\n' && adc5_proc[i] != '\t') ||
		    (u8)adc5_proc[i] >= 127) adc5_abort("interrupts-text", -22);
	const char *p = adc5_proc, *end = adc5_proc + n, *line = p;
	while (line < end && *line != '\n') line++;
	if (line == end) adc5_abort("interrupts-header", -22);
	struct adc5_irq_snapshot *header = &snapshot->endpoint[0];
	header->cpus = 0;
	const char *word; usize size;
	while (adc5_word(&p, line, &word, &size)) {
		unsigned long cpu;
		if (header->cpus == ADC5_MULTI_CPUS || size <= 3 ||
		    word[0] != 'C' || word[1] != 'P' || word[2] != 'U' ||
		    !adc5_decimal(word + 3, size - 3, ADC5_MULTI_CPUS - 1, &cpu) ||
		    (header->cpus && cpu <= header->cpu[header->cpus - 1]))
			adc5_abort("interrupts-cpu-header", -22);
		header->cpu[header->cpus++] = cpu;
	}
	if (!header->cpus) adc5_abort("interrupts-cpu-empty", -22);
	for (unsigned endpoint = 1; endpoint < ADC5_MULTI_ENDPOINTS; endpoint++) {
		snapshot->endpoint[endpoint].cpus = header->cpus;
		for (unsigned i = 0; i < header->cpus; i++)
			snapshot->endpoint[endpoint].cpu[i] = header->cpu[i];
	}
	unsigned found = 0;
	p = line + 1;
	while (p < end) {
		line = p;
		while (line < end && *line != '\n') line++;
		if (line == end) adc5_abort("interrupts-line-eof", -22);
		int rc = adc5_multi_irq_row(p, line, snapshot, &found);
		if (rc < 0) adc5_abort("interrupts-row", rc);
		p = line + 1;
	}
	if (found != (1U << ADC5_MULTI_ENDPOINTS) - 1) adc5_abort("interrupts-row-missing", -2);
	unsigned long finish = adc5_now();
	if (finish < start) adc5_abort("clock-regressed", -22);
	for (unsigned endpoint = 0; endpoint < ADC5_MULTI_ENDPOINTS; endpoint++) {
		snapshot->endpoint[endpoint].start_ns = start;
		snapshot->endpoint[endpoint].end_ns = finish;
	}
}

static void adc5_multi_emit_irq(unsigned id, const char *phase, unsigned sample,
			       const struct adc5_multi_snapshot *snapshot)
{
	const struct adc5_irq_snapshot *header = &snapshot->endpoint[0];
	adc5_begin("record", "snapshot"); adc5_integer("id", id);
	adc5_field("phase", phase); adc5_integer("sample", sample);
	adc5_integer("start_ns", header->start_ns); adc5_integer("end_ns", header->end_ns);
	adc5_integer("cpus", header->cpus); adc5_integer("endpoints", ADC5_MULTI_ENDPOINTS); adc5_end();
	for (unsigned endpoint = 0; endpoint < ADC5_MULTI_ENDPOINTS; endpoint++) {
		const struct adc5_irq_snapshot *s = &snapshot->endpoint[endpoint];
		unsigned sid = adc5_multi_endpoints[endpoint].sid;
		adc5_begin("record", "irq"); adc5_integer("snapshot", id);
		adc5_integer("sid", sid); adc5_integer("virq", s->virq);
		adc5_integer("hwirq", s->hwirq); adc5_integer("periph", (s->hwirq >> 20) & 255);
		adc5_integer("irq", (s->hwirq >> 16) & 7); adc5_integer("apid", s->hwirq & 1023);
		adc5_integer("total", s->total); adc5_end();
		for (unsigned i = 0; i < s->cpus; i++) {
			adc5_begin("record", "irq-cpu"); adc5_integer("snapshot", id);
			adc5_integer("sid", sid); adc5_integer("cpu", s->cpu[i]);
			adc5_integer("count", s->count[i]); adc5_end();
		}
	}
}

static int adc5_multi_quiet(const char *phase, unsigned first,
			   const struct adc5_multi_snapshot *anchor)
{
	const struct adc5_multi_snapshot *previous = anchor;
	for (unsigned i = 0; i < ADC5_QUIET_SAMPLES; i++) {
		unsigned long deadline = adc5_sleep_sample(previous->endpoint[0].end_ns);
		struct adc5_multi_snapshot *current = &adc5_multi_snapshots[first + i];
		adc5_multi_read_irq(current); adc5_multi_emit_irq(first + i, phase, i + 1, current);
		if (current->endpoint[0].start_ns < deadline) adc5_abort("clock-regressed", -22);
		for (unsigned endpoint = 0; endpoint < ADC5_MULTI_ENDPOINTS; endpoint++)
			if (!adc5_irq_delta(&previous->endpoint[endpoint], &current->endpoint[endpoint], 0)) return 0;
		previous = current;
	}
	return previous->endpoint[0].end_ns >= anchor->endpoint[0].end_ns &&
		previous->endpoint[0].end_ns - anchor->endpoint[0].end_ns >= ADC5_QUIET_SAMPLES * ADC5_SAMPLE_NS;
}

static void adc5_multi_convert(const struct adc5_identity ids[ADC5_MULTI_ENDPOINTS], unsigned seq,
			      const struct adc5_multi_snapshot *before,
			      struct adc5_multi_snapshot *after)
{
	const char *values[] = {"0\n", "1250021\n"};
	const long expected[] = {0, 1250021};
	const char *value_steps[] = {"sid0-ref0-value", "sid0-ref1-value", "sid2-ref0-value",
		"sid2-ref1-value", "sid4-ref0-value", "sid4-ref1-value"};
	const char *irq_steps[] = {"sid0-ref0-irq-delta", "sid0-ref1-irq-delta", "sid2-ref0-irq-delta",
		"sid2-ref1-irq-delta", "sid4-ref0-irq-delta", "sid4-ref1-irq-delta"};
	const char *peer_steps[] = {"sid0-ref0-peer-quiet", "sid0-ref1-peer-quiet", "sid2-ref0-peer-quiet",
		"sid2-ref1-peer-quiet", "sid4-ref0-peer-quiet", "sid4-ref1-peer-quiet"};
	if (seq >= ADC5_MULTI_ENDPOINTS * 2) adc5_abort("input-sequence", -22);
	unsigned endpoint = seq / 2, channel = seq % 2;
	unsigned sid = adc5_multi_endpoints[endpoint].sid;
	char path[ADC5_PATH_CAP], value[64];
	if (!adc5_path(path, ids[endpoint].path, adc5_attrs[channel])) adc5_abort("input-path", -7);
	unsigned long start = adc5_now();
	if (start < before->endpoint[0].end_ns) adc5_abort("clock-regressed", -22);
	adc5_begin("record", "conversion-begin"); adc5_integer("seq", seq);
	adc5_integer("sid", sid); adc5_integer("channel", channel); adc5_integer("mono_ns", start); adc5_end();
	/* Exactly one selected _input open, read through EOF on the same fd.
	 * This invokes the mainline ADC driver in this QEMU-only profile.
	 */
	long n = adc5_read_all(path, value, sizeof(value));
	if (n < 0) adc5_abort("processed-input-read", n);
	unsigned long finish = adc5_now();
	if (finish < start) adc5_abort("clock-regressed", -22);
	adc5_begin("record", "value"); adc5_integer("seq", seq);
	adc5_integer("sid", sid); adc5_integer("channel", channel); adc5_integer("mono_ns", finish);
	adc5_integer("bytes", (unsigned long)n); adc5_append(" text_hex=");
	static const char digits[] = "0123456789abcdef";
	for (long i = 0; i < n; i++) {
		char byte[3] = {digits[(u8)value[i] >> 4], digits[(u8)value[i] & 15], 0};
		adc5_append(byte);
	}
	adc5_end();
	int exact = (usize)n == length(values[channel]) && equal(value, values[channel]);
	adc5_check(value_steps[seq], exact ? expected[channel] : -1000, expected[channel]);
	adc5_multi_read_irq(after); adc5_multi_emit_irq(11 + seq, "conversion-after", seq, after);
	if (after->endpoint[0].start_ns < finish) adc5_abort("clock-regressed", -22);
	adc5_check(irq_steps[seq], adc5_irq_delta(&before->endpoint[endpoint], &after->endpoint[endpoint], 1), 1);
	int peers_quiet = 1;
	for (unsigned peer = 0; peer < ADC5_MULTI_ENDPOINTS; peer++)
		if (peer != endpoint && !adc5_irq_delta(&before->endpoint[peer], &after->endpoint[peer], 0))
			peers_quiet = 0;
	adc5_check(peer_steps[seq], peers_quiet, 1);
}

static void observe_adc5_multi_events(void)
{
	struct adc5_identity ids[ADC5_MULTI_ENDPOINTS];
	const char *identity_steps[] = {"sid0-iio-identity", "sid2-iio-identity", "sid4-iio-identity"};
	const char *attribute_steps[] = {"sid0-reference-attributes", "sid2-reference-attributes", "sid4-reference-attributes"};
	const char *irq_steps[] = {"sid0-irq-identity", "sid2-irq-identity", "sid4-irq-identity"};
	long rc = 0;
#if CONSUMER_ADC5_28_INVENTORY
	unsigned inventory_channels = 0;
#endif
	for (unsigned attempt = 0; attempt < 300; attempt++) {
		rc = adc5_multi_find_iio(ids);
		if (rc < 0) adc5_abort("iio-discovery", rc);
		if (rc == 1) break;
		delay();
	}
	for (unsigned endpoint = 0; endpoint < ADC5_MULTI_ENDPOINTS; endpoint++) {
		const struct adc5_identity *id = &ids[endpoint];
		adc5_check(identity_steps[endpoint], rc, 1);
		adc5_multi_metadata(endpoint, "iio-device", id->entry);
		adc5_multi_metadata(endpoint, "iio-name", id->name);
		adc5_multi_metadata(endpoint, "iio-link", id->link);
		adc5_multi_metadata(endpoint, "iio-of-node", id->of_node);
		adc5_multi_metadata(endpoint, "parent-driver", id->driver);
		adc5_multi_metadata(endpoint, "parent-of-node", id->parent_node);
		long attributes = adc5_references(id);
		if (attributes < 0) adc5_abort("reference-attributes", attributes);
		adc5_check(attribute_steps[endpoint], attributes, 1);
		adc5_multi_metadata(endpoint, "ref0-attribute", adc5_attrs[0]);
		adc5_multi_metadata(endpoint, "ref1-attribute", adc5_attrs[1]);
		adc5_multi_metadata(endpoint, "ref0-label", "ref_gnd");
		adc5_multi_metadata(endpoint, "ref1-label", "vref_1p25");
#if CONSUMER_ADC5_28_INVENTORY
		long count = adc5_observe_inventory(id, adc5_multi_endpoints[endpoint].sid);
		if (count < 0) adc5_abort("28-channel-inventory", count);
		inventory_channels += (unsigned)count;
#endif
	}
#if CONSUMER_ADC5_28_INVENTORY
	if (inventory_channels != 28) adc5_abort("28-channel-count", -22);
	adc5_inventory_begin("complete"); adc5_integer("endpoints", 3);
	adc5_integer("channels", inventory_channels); adc5_integer("label_reads", inventory_channels);
	adc5_integer("added_input_reads", 0); adc5_end();
#endif
	adc5_multi_read_irq(&adc5_multi_snapshots[0]);
	adc5_multi_emit_irq(0, "baseline", 0, &adc5_multi_snapshots[0]);
	for (unsigned endpoint = 0; endpoint < ADC5_MULTI_ENDPOINTS; endpoint++) {
		const struct adc5_irq_snapshot *s = &adc5_multi_snapshots[0].endpoint[endpoint];
		int identity = s->hwirq == adc5_multi_endpoints[endpoint].hwirq;
		for (unsigned peer = 0; peer < ADC5_MULTI_ENDPOINTS; peer++)
			if (peer != endpoint && s->virq == adc5_multi_snapshots[0].endpoint[peer].virq) identity = 0;
		adc5_check(irq_steps[endpoint], identity, 1);
	}
	adc5_check("baseline-quiet", adc5_multi_quiet("baseline-quiet", 1, &adc5_multi_snapshots[0]), 1);
	for (unsigned seq = 0; seq < ADC5_MULTI_ENDPOINTS * 2; seq++)
		adc5_multi_convert(ids, seq, &adc5_multi_snapshots[10 + seq], &adc5_multi_snapshots[11 + seq]);
	int final_quiet = adc5_multi_quiet("final-quiet", 17, &adc5_multi_snapshots[16]);
	for (unsigned endpoint = 0; endpoint < ADC5_MULTI_ENDPOINTS; endpoint++)
		if (!adc5_irq_delta(&adc5_multi_snapshots[0].endpoint[endpoint],
				    &adc5_multi_snapshots[26].endpoint[endpoint], 2)) final_quiet = 0;
	adc5_check("final-quiet", final_quiet, 1);
}
#endif
#endif

#if CONSUMER_TSENS_REFERENCE
/* Linux 6.12.114 thermal_of/core/sysfs: a thermal zone is a virtual class
 * device. It has a type, not a provider of_node link. Join its unique type
 * with the live DT phandle/channel and the separately observed provider.
 * These are synthetic model reads; the host requires VALID on every STATUS
 * read, including automatic thermal-core reads. No getter-to-trace clock or
 * IRQ/freshness/calibration claim is made here.
 */
struct tsens_provider {
	char path[ADC5_PATH_CAP], driver[ADC5_PATH_CAP], driver_link[ADC5_PATH_CAP];
	char node[ADC5_PATH_CAP], node_link[ADC5_PATH_CAP];
	u32 phandle;
};
struct tsens_zone_identity {
	char entry[64], path[ADC5_PATH_CAP], link[ADC5_PATH_CAP], dt_path[ADC5_PATH_CAP];
};
struct tsens_zone_definition { unsigned controller, channel; const char *type; };
static const struct tsens_zone_definition tsens_zones[] = {
	{0, 0, "aoss0-thermal"}, {0, 1, "cpu0-thermal"}, {0, 2, "cpu1-thermal"},
	{0, 3, "cpu2-thermal"}, {0, 4, "cpu3-thermal"}, {0, 5, "cluster0-thermal"},
	{0, 6, "cluster1-thermal"}, {0, 7, "cpu4-top-thermal"}, {0, 8, "cpu5-top-thermal"},
	{0, 9, "cpu6-top-thermal"}, {0, 10, "cpu7-top-thermal"},
	{0, 11, "cpu4-bottom-thermal"}, {0, 12, "cpu5-bottom-thermal"},
	{0, 13, "cpu6-bottom-thermal"}, {0, 14, "cpu7-bottom-thermal"},
	{0, 15, "gpu-top-thermal"}, {1, 0, "aoss1-thermal"}, {1, 1, "wlan-thermal"},
	{1, 2, "video-thermal"}, {1, 3, "mem-thermal"}, {1, 4, "q6-hvx-thermal"},
	{1, 5, "camera-thermal"}, {1, 6, "compute-thermal"}, {1, 7, "npu-thermal"},
	{1, 8, "gpu-bottom-thermal"},
};
_Static_assert(sizeof(tsens_zones) / sizeof(tsens_zones[0]) == 25, "exact TSENS DT inventory");
static const char *tsens_nodes[] = {
	"/sys/firmware/devicetree/base/soc@0/thermal-sensor@c263000",
	"/sys/firmware/devicetree/base/soc@0/thermal-sensor@c265000",
};
static struct tsens_provider tsens_providers[2];
static struct tsens_zone_identity tsens_ids[25];

static void tsens_begin(const char *record)
{
	adc5_line_used = 0;
	adc5_append("TB371FC_TSENS_REFERENCE_V1 record="); adc5_append(record);
}

static __attribute__((noreturn)) void tsens_abort(const char *step, long code)
{
	tsens_begin("error"); adc5_field("step", step); adc5_signed("code", code); adc5_end();
	output("TB371FC_TSENS_REFERENCE_V1 FAIL\n"); poweroff();
}

static void tsens_check(const char *step, long actual, long expected)
{
	tsens_begin("check"); adc5_field("step", step); adc5_signed("actual", actual);
	adc5_signed("expected", expected); adc5_end();
	if (actual != expected) tsens_abort(step, actual);
}

static unsigned long tsens_now(void)
{
	struct timespec t;
	long rc = S2(113, 1, &t);
	if (rc != 0) tsens_abort("clock-monotonic", rc);
	if (t.sec < 0 || t.nsec < 0 || t.nsec >= 1000000000L ||
	    (unsigned long)t.sec > (~0UL - (unsigned long)t.nsec) / 1000000000UL)
		tsens_abort("clock-range", -75);
	return (unsigned long)t.sec * 1000000000UL + (unsigned long)t.nsec;
}

static long tsens_read_words(const char *dir, const char *leaf, u32 *words, unsigned count)
{
	char path[ADC5_PATH_CAP], bytes[33];
	if (!count || count > 8 || !adc5_path(path, dir, leaf)) return -7;
	long n = adc5_read_all(path, bytes, count * 4 + 1);
	if (n != (long)count * 4) return n < 0 ? n : -22;
	for (unsigned i = 0; i < count; i++)
		words[i] = ((u32)(u8)bytes[i * 4] << 24) | ((u32)(u8)bytes[i * 4 + 1] << 16) |
			   ((u32)(u8)bytes[i * 4 + 2] << 8) | (u8)bytes[i * 4 + 3];
	return 0;
}

static long tsens_exact_bytes(const char *dir, const char *leaf, const char *expected, usize size)
{
	char path[ADC5_PATH_CAP], bytes[128];
	if (size >= sizeof(bytes) || !adc5_path(path, dir, leaf)) return -7;
	long n = adc5_read_all(path, bytes, sizeof(bytes));
	if (n != (long)size) return n < 0 ? n : -22;
	for (usize i = 0; i < size; i++) if (bytes[i] != expected[i]) return -22;
	return 0;
}

static long tsens_provider_properties(struct tsens_provider *id, unsigned controller)
{
	static const char compatible[] = "qcom,sm8250-tsens\0qcom,tsens-v2";
	static const char interrupt_names[] = "uplow\0critical";
	u32 words[8], tm = controller ? 0xc265000 : 0xc263000;
	u32 srot = controller ? 0xc223000 : 0xc222000, count = controller ? 9 : 16;
	long rc = tsens_exact_bytes(id->node, "compatible", compatible, sizeof(compatible));
	if (rc) return rc;
	rc = tsens_exact_bytes(id->node, "interrupt-names", interrupt_names, sizeof(interrupt_names));
	if (rc) return rc;
	rc = tsens_read_words(id->node, "reg", words, 8);
	if (rc) return rc;
	if (words[0] || words[1] != tm || words[2] || words[3] != 0x1ff ||
	    words[4] || words[5] != srot || words[6] || words[7] != 0x1ff) return -22;
	rc = tsens_read_words(id->node, "interrupts", words, 6);
	if (rc) return rc;
	if (words[0] || words[1] != 506 + controller || words[2] != 4 ||
	    words[3] || words[4] != 508 + controller || words[5] != 4) return -22;
	rc = tsens_read_words(id->node, "#qcom,sensors", words, 1);
	if (rc || words[0] != count) return rc ? rc : -22;
	rc = tsens_read_words(id->node, "#thermal-sensor-cells", words, 1);
	if (rc || words[0] != 1) return rc ? rc : -22;
	rc = tsens_read_words(id->node, "phandle", words, 1);
	if (rc || !words[0]) return rc ? rc : -22;
	id->phandle = words[0];
	return 0;
}

static long tsens_find_providers(void)
{
	const char *dirpath = "/sys/bus/platform/drivers/qcom-tsens";
	struct adc5_directory dir;
	char entry[128], link[ADC5_PATH_CAP], path[ADC5_PATH_CAP];
	char node_link[ADC5_PATH_CAP], node[ADC5_PATH_CAP];
	unsigned seen = 0;
	long rc = adc5_dir_open(&dir, dirpath);
	if (rc < 0) return rc;
	while ((rc = adc5_dir_next(&dir, entry, sizeof(entry))) > 0) {
		if (equal(entry, ".") || equal(entry, "..") || equal(entry, "bind") ||
		    equal(entry, "unbind") || equal(entry, "uevent") || equal(entry, "module")) continue;
		rc = adc5_target(dirpath, entry, link, path);
		if (rc < 0) goto done;
		rc = adc5_target(path, "of_node", node_link, node);
		if (rc < 0) goto done;
		unsigned controller;
		for (controller = 0; controller < 2; controller++) if (equal(node, tsens_nodes[controller])) break;
		if (controller == 2 || (seen & (1U << controller)) || !adc5_prefix(path, "/sys/devices/platform/")) {
			rc = -22; goto done;
		}
		struct tsens_provider *id = &tsens_providers[controller];
		if (!adc5_copy(id->path, sizeof(id->path), path) || !adc5_copy(id->node, sizeof(id->node), node) ||
		    !adc5_copy(id->node_link, sizeof(id->node_link), node_link)) { rc = -7; goto done; }
		rc = adc5_target(path, "driver", id->driver_link, id->driver);
		if (rc < 0) goto done;
		if (!equal(id->driver, dirpath)) { rc = -22; goto done; }
		rc = tsens_provider_properties(id, controller);
		if (rc < 0) goto done;
		seen |= 1U << controller;
	}
	if (rc == 0) rc = seen == 3 && tsens_providers[0].phandle != tsens_providers[1].phandle ? 2 : -22;
done:
	{
		long closed = S1(57, dir.fd);
		return rc >= 0 && closed < 0 ? closed : rc;
	}
}

static int tsens_class_entry(const char *entry)
{
	if (!adc5_prefix(entry, "thermal_zone")) return 0;
	const char *p = entry + 12;
	if (!*p || (*p == '0' && p[1])) return 0;
	for (; *p; p++) if (*p < '0' || *p > '9') return 0;
	return 1;
}

static long tsens_find_zones(void)
{
	const char *classdir = "/sys/class/thermal";
	struct adc5_directory dir;
	char entry[64], path[ADC5_PATH_CAP], attribute[ADC5_PATH_CAP], type[64];
	u32 seen = 0;
	long rc = adc5_dir_open(&dir, classdir);
	if (rc < 0) return rc;
	while ((rc = adc5_dir_next(&dir, entry, sizeof(entry))) > 0) {
		if (!tsens_class_entry(entry)) continue;
		if (!adc5_path(path, classdir, entry) || !adc5_path(attribute, path, "type")) { rc = -7; goto done; }
		long n = adc5_read_all(attribute, type, sizeof(type));
		if (n <= 0 || type[n - 1] != '\n') { rc = n < 0 ? n : -22; goto done; }
		type[n - 1] = 0;
		if ((usize)n != length(type) + 1) { rc = -22; goto done; }
		unsigned zone;
		for (zone = 0; zone < 25; zone++) if (equal(type, tsens_zones[zone].type)) break;
		/* Other thermal types are not TSENS observations and get no temp read. */
		if (zone == 25) continue;
		if (seen & (1U << zone)) { rc = -22; goto done; }
		const struct tsens_zone_definition *definition = &tsens_zones[zone];
		struct tsens_zone_identity *id = &tsens_ids[zone];
		if (!adc5_copy(id->entry, sizeof(id->entry), entry)) { rc = -7; goto done; }
		rc = adc5_target(classdir, entry, id->link, id->path);
		if (rc < 0) goto done;
		if (!adc5_path(path, "/sys/devices/virtual/thermal", entry) || !equal(path, id->path) ||
		    !adc5_path(id->dt_path, "/sys/firmware/devicetree/base/thermal-zones", type)) { rc = -22; goto done; }
		u32 words[2];
		rc = tsens_read_words(id->dt_path, "thermal-sensors", words, 2);
		if (rc < 0) goto done;
		if (words[0] != tsens_providers[definition->controller].phandle ||
		    words[1] != definition->channel) { rc = -22; goto done; }
		rc = tsens_exact_bytes(id->path, "mode", "enabled\n", 8);
		if (rc < 0) goto done;
		seen |= 1U << zone;
	}
	if (rc == 0) rc = seen == ((1U << 25) - 1) ? 25 : -22;
done:
	{
		long closed = S1(57, dir.fd);
		return rc >= 0 && closed < 0 ? closed : rc;
	}
}

static void observe_tsens_reference(void)
{
	const char *chosen = "/sys/firmware/devicetree/base/chosen";
	const char *properties[] = {"tb371fc,qemu-tsens-reference-version",
		"tb371fc,qemu-tsens-reference-temperature-millicelsius", "tb371fc,qemu-tsens-reference-boot-enable-mask"};
	const u32 values[] = {CONSUMER_TSENS_REFERENCE_VERSION, CONSUMER_TSENS_REFERENCE_TEMPERATURE,
		CONSUMER_TSENS_REFERENCE_BOOT_MASK};
	long rc = tsens_exact_bytes(chosen, "tb371fc,qemu-tsens-reference-provenance", "synthetic", sizeof("synthetic"));
	if (rc) tsens_abort("synthetic-provenance", rc);
	for (unsigned i = 0; i < 3; i++) {
		u32 value;
		rc = tsens_read_words(chosen, properties[i], &value, 1);
		if (rc || value != values[i]) tsens_abort("synthetic-input", rc ? rc : -22);
	}
	tsens_begin("config"); adc5_field("provenance", "synthetic");
	adc5_integer("version_word", CONSUMER_TSENS_REFERENCE_VERSION);
	adc5_integer("temperature_millicelsius", CONSUMER_TSENS_REFERENCE_TEMPERATURE);
	adc5_integer("boot_enable_mask", CONSUMER_TSENS_REFERENCE_BOOT_MASK); adc5_end();
	tsens_check("synthetic-config", 1, 1);
	rc = tsens_find_providers();
	if (rc != 2) tsens_abort("provider-discovery", rc);
	for (unsigned controller = 0; controller < 2; controller++) {
		struct tsens_provider *id = &tsens_providers[controller];
		tsens_begin("controller"); adc5_integer("controller", controller);
		adc5_field("device_path", id->path); adc5_field("driver", id->driver);
		adc5_field("driver_link", id->driver_link); adc5_field("of_node", id->node);
		adc5_field("of_node_link", id->node_link); adc5_integer("phandle", id->phandle); adc5_end();
	}
	tsens_check("provider-count", rc, 2);
	rc = tsens_find_zones();
	if (rc != 25) tsens_abort("zone-discovery", rc);
	for (unsigned zone = 0; zone < 25; zone++) {
		const struct tsens_zone_definition *d = &tsens_zones[zone];
		struct tsens_zone_identity *id = &tsens_ids[zone];
		tsens_begin("zone"); adc5_integer("controller", d->controller); adc5_integer("channel", d->channel);
		adc5_field("type", d->type); adc5_field("entry", id->entry); adc5_field("device_path", id->path);
		adc5_field("class_link", id->link); adc5_field("dt_zone_path", id->dt_path);
		adc5_integer("provider_phandle", tsens_providers[d->controller].phandle);
		adc5_field("mode", "enabled"); adc5_end();
	}
	tsens_check("zone-count", rc, 25);
	unsigned long previous = 0;
	for (unsigned zone = 0; zone < 25; zone++) {
		const struct tsens_zone_definition *d = &tsens_zones[zone];
		struct tsens_zone_identity *id = &tsens_ids[zone];
		char path[ADC5_PATH_CAP], text[64];
		if (!adc5_path(path, id->path, "temp")) tsens_abort("temp-path", -7);
		unsigned long start = tsens_now();
		if (start < previous) tsens_abort("clock-regressed", -22);
		long n = adc5_read_all(path, text, sizeof(text));
		unsigned long finish = tsens_now(), temperature;
		if (finish < start) tsens_abort("clock-regressed", -22);
		if (n <= 1 || text[n - 1] != '\n' ||
		    !adc5_decimal(text, (usize)n - 1, 83900, &temperature) ||
		    temperature != CONSUMER_TSENS_REFERENCE_TEMPERATURE) tsens_abort("temp-value", n < 0 ? n : -22);
		tsens_begin("sample"); adc5_integer("seq", zone); adc5_integer("controller", d->controller);
		adc5_integer("channel", d->channel); adc5_field("entry", id->entry); adc5_field("type", d->type);
		adc5_integer("temperature_millicelsius", temperature); adc5_integer("start_ns", start);
		adc5_integer("end_ns", finish); adc5_end();
		previous = finish;
	}
	tsens_check("sample-count", 25, 25);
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


#if CONSUMER_CPUFREQ_REFERENCE
/*
 * QEMU-only, source-declared SO01/DF01 reference. These sysfs writes are never
 * enabled in the eight historical profiles or used to qualify physical DVFS.
 */
static const char *cpufreq_policies[] = {"policy0", "policy4", "policy7"};
static const char *cpufreq_cpu_dirs[] = {
	"/sys/devices/system/cpu/cpu0", "/sys/devices/system/cpu/cpu4", "/sys/devices/system/cpu/cpu7"
};
static const char *cpufreq_cpu_nodes[] = {
	"/sys/firmware/devicetree/base/cpus/cpu@0",
	"/sys/firmware/devicetree/base/cpus/cpu@400",
	"/sys/firmware/devicetree/base/cpus/cpu@700"
};
static const unsigned cpufreq_first_cpu[] = {0, 4, 7}, cpufreq_masks[] = {15, 112, 128};
static const unsigned long cpufreq_rates[3][4] = {
	{403200, 518400, 614400, 691200},
	{710400, 825600, 940800, 1056000},
	{844800, 960000, 1075200, 1190400}
};
static char cpufreq_paths[3][ADC5_PATH_CAP];

static void cpufreq_begin(const char *record)
{
	adc5_line_used = 0;
	adc5_append("TB371FC_CPUFREQ_REFERENCE_V1 record="); adc5_append(record);
}

static __attribute__((noreturn)) void cpufreq_abort(const char *step, long code)
{
	cpufreq_begin("error"); adc5_field("step", step); adc5_signed("code", code); adc5_end();
	output("TB371FC_CPUFREQ_REFERENCE_V1 FAIL\n"); poweroff();
}

static unsigned long cpufreq_now(void)
{
	struct timespec t;
	long rc = S2(113, 1, &t);
	if (rc != 0 || t.sec < 0 || t.nsec < 0 || t.nsec >= 1000000000L ||
	    (unsigned long)t.sec > (~0UL - (unsigned long)t.nsec) / 1000000000UL)
		cpufreq_abort("clock-monotonic", rc ? rc : -75);
	return (unsigned long)t.sec * 1000000000UL + (unsigned long)t.nsec;
}

static long cpufreq_words(const char *dir, const char *leaf, u32 *words, unsigned count)
{
	char path[ADC5_PATH_CAP], bytes[49];
	if (!count || count > 12 || !adc5_path(path, dir, leaf)) return -7;
	long n = adc5_read_all(path, bytes, count * 4 + 1);
	if (n != (long)count * 4) return n < 0 ? n : -22;
	for (unsigned i = 0; i < count; i++)
		words[i] = ((u32)(u8)bytes[i * 4] << 24) | ((u32)(u8)bytes[i * 4 + 1] << 16) |
			   ((u32)(u8)bytes[i * 4 + 2] << 8) | (u8)bytes[i * 4 + 3];
	return 0;
}

static long cpufreq_read(const char *dir, const char *leaf, char *buf, usize cap)
{
	char path[ADC5_PATH_CAP];
	if (!adc5_path(path, dir, leaf)) return -7;
	return adc5_read_all(path, buf, cap);
}

static unsigned long cpufreq_number(const char *dir, const char *leaf)
{
	char text[32]; unsigned long value;
	long n = cpufreq_read(dir, leaf, text, sizeof(text));
	if (n < 2 || text[n - 1] != '\n' ||
	    !adc5_decimal(text, (usize)n - 1, 0xffffffffUL, &value))
		cpufreq_abort("numeric-attribute", n < 0 ? n : -22);
	return value;
}

static unsigned cpufreq_cpu_mask(const char *dir, const char *leaf)
{
	char text[128]; unsigned mask = 0, count = 0;
	long n = cpufreq_read(dir, leaf, text, sizeof(text));
	if (n < 2 || text[n - 1] != '\n') cpufreq_abort("cpu-mask", n < 0 ? n : -22);
	const char *p = text, *end = text + n - 1, *word; usize size;
	while (adc5_word(&p, end, &word, &size)) {
		unsigned long cpu;
		if (++count > 8 || !adc5_decimal(word, size, 7, &cpu) || (mask & (1U << cpu)))
			cpufreq_abort("cpu-mask", -22);
		mask |= 1U << cpu;
	}
	if (!mask) cpufreq_abort("cpu-mask", -22);
	return mask;
}

static void cpufreq_write(const char *dir, const char *leaf, const char *text)
{
	char path[ADC5_PATH_CAP];
	if (!adc5_path(path, dir, leaf)) cpufreq_abort("sysfs-path", -7);
	long fd = open_path(path, O_WRONLY), written = -4;
	if (fd < 0) cpufreq_abort("sysfs-open", fd);
	usize size = length(text);
	for (unsigned calls = 0; calls < 64; calls++) {
		written = S3(64, fd, text, size);
		if (written != -4) break;
	}
	long closed = S1(57, fd);
	if (written != (long)size || closed < 0)
		cpufreq_abort("sysfs-write", written < 0 ? written : closed < 0 ? closed : -5);
}

static void cpufreq_write_number(const char *dir, const char *leaf, unsigned long value)
{
	char text[24]; usize at = sizeof(text) - 2;
	text[at + 1] = 0; text[at] = '\n';
	do { text[--at] = (char)('0' + value % 10); value /= 10; } while (value);
	cpufreq_write(dir, leaf, text + at);
}

static void cpufreq_require_text(const char *dir, const char *leaf, const char *expected)
{
	char text[256];
	long n = cpufreq_read(dir, leaf, text, sizeof(text));
	if (n < 0 || !equal(text, expected)) cpufreq_abort("text-attribute", n < 0 ? n : -22);
}

static u32 cpufreq_provider(const char *role, const char *driver, const char *expected_node)
{
	struct adc5_directory dir;
	char entry[128], raw[ADC5_PATH_CAP], path[ADC5_PATH_CAP], node[ADC5_PATH_CAP];
	/* adc5_copy writes the string and NUL before found can become one. */
	char driver_actual[ADC5_PATH_CAP], selected_path[ADC5_PATH_CAP];
	u32 phandle = 0; unsigned found = 0;
	long rc = adc5_dir_open(&dir, driver);
	if (rc < 0) cpufreq_abort("provider-directory", rc);
	while ((rc = adc5_dir_next(&dir, entry, sizeof(entry))) > 0) {
		if (equal(entry, ".") || equal(entry, "..") || equal(entry, "bind") ||
		    equal(entry, "unbind") || equal(entry, "uevent") || equal(entry, "module")) continue;
		rc = adc5_target(driver, entry, raw, path);
		if (rc < 0) break;
		rc = adc5_target(path, "of_node", raw, node);
		if (rc < 0) break;
		if (!equal(node, expected_node) || !adc5_prefix(path, "/sys/devices/platform/") || found) {
			rc = -22; break;
		}
		rc = adc5_target(path, "driver", raw, driver_actual);
		if (rc < 0) break;
		if (!equal(driver_actual, driver) || !adc5_copy(selected_path, sizeof(selected_path), path)) {
			rc = -22; break;
		}
		rc = cpufreq_words(node, "phandle", &phandle, 1);
		if (rc < 0 || !phandle || phandle == 0xffffffffU) { if (rc == 0) rc = -22; break; }
		found++;
	}
	long closed = S1(57, dir.fd);
	if (rc < 0 || closed < 0 || found != 1) cpufreq_abort("provider-identity", rc < 0 ? rc : closed < 0 ? closed : -22);
	cpufreq_begin("provider"); adc5_field("role", role); adc5_field("path", selected_path);
	adc5_field("node", expected_node); adc5_field("driver", driver);
	adc5_integer("phandle", phandle); adc5_end();
	return phandle;
}

static void cpufreq_check_chosen(void)
{
	static const char *keys[] = {
		"tb371fc,qemu-cpufreq-reference-lut-identity", "tb371fc,qemu-cpufreq-reference-dcvs-control",
		"tb371fc,qemu-cpufreq-reference-xo-hz", "tb371fc,qemu-cpufreq-reference-l3-lut-identity"
	};
	static const u32 expected[] = {0x534f3031, 0, 19200000, 0x44463031};
	const char *chosen = "/sys/firmware/devicetree/base/chosen";
	if (tsens_exact_bytes(chosen, "tb371fc,qemu-cpufreq-reference-provenance", "synthetic", 10) != 0)
		cpufreq_abort("reference-provenance", -22);
	for (unsigned i = 0; i < 4; i++) {
		u32 value;
		long rc = cpufreq_words(chosen, keys[i], &value, 1);
		if (rc < 0 || value != expected[i]) cpufreq_abort("reference-identity", rc < 0 ? rc : -22);
	}
	cpufreq_begin("configuration"); adc5_field("provenance", "synthetic");
	adc5_integer("lut", 0x534f3031); adc5_integer("l3_lut", 0x44463031);
	adc5_integer("xo_hz", 19200000); adc5_integer("dcvs", 0); adc5_end();
}

static void cpufreq_inventory(u32 freq_phandle, u32 l3_phandle)
{
	const char *root = "/sys/devices/system/cpu/cpufreq";
	struct adc5_directory dir; char entry[128]; unsigned seen = 0;
	cpufreq_require_text("/sys/devices/system/cpu", "online", "0-7\n");
	long rc = adc5_dir_open(&dir, root);
	if (rc < 0) cpufreq_abort("policy-directory", rc);
	while ((rc = adc5_dir_next(&dir, entry, sizeof(entry))) > 0) {
		if (equal(entry, ".") || equal(entry, "..") || equal(entry, "boost")) continue;
		unsigned domain;
		for (domain = 0; domain < 3; domain++) if (equal(entry, cpufreq_policies[domain])) break;
		if (domain == 3 || (seen & (1U << domain))) { rc = -22; break; }
		seen |= 1U << domain;
	}
	long closed = S1(57, dir.fd);
	if (rc < 0 || closed < 0 || seen != 7) cpufreq_abort("policy-inventory", rc < 0 ? rc : closed < 0 ? closed : -22);
	u32 gem, mc;
	if (cpufreq_words("/sys/firmware/devicetree/base/soc@0/interconnect@9100000", "phandle", &gem, 1) != 0 ||
	    cpufreq_words("/sys/firmware/devicetree/base/soc@0/interconnect@163d000", "phandle", &mc, 1) != 0 ||
	    !gem || !mc || gem == mc || gem == l3_phandle || mc == l3_phandle)
		cpufreq_abort("icc-phandles", -22);
	for (unsigned domain = 0; domain < 3; domain++) {
		char raw[ADC5_PATH_CAP], canonical[ADC5_PATH_CAP], text[256];
		if (!adc5_path(cpufreq_paths[domain], root, cpufreq_policies[domain]) ||
		    adc5_target(cpufreq_cpu_dirs[domain], "cpufreq", raw, canonical) < 0 ||
		    !equal(canonical, cpufreq_paths[domain])) cpufreq_abort("policy-cpu-link", -22);
		const char *path = cpufreq_paths[domain];
		cpufreq_require_text(path, "scaling_driver", "qcom-cpufreq-hw\n");
		unsigned related = cpufreq_cpu_mask(path, "related_cpus"), affected = cpufreq_cpu_mask(path, "affected_cpus");
		if (related != cpufreq_masks[domain] || affected != cpufreq_masks[domain])
			cpufreq_abort("policy-mask", -22);
		unsigned long low = cpufreq_number(path, "cpuinfo_min_freq"), high = cpufreq_number(path, "cpuinfo_max_freq");
		if (low != cpufreq_rates[domain][0] || high != cpufreq_rates[domain][3])
			cpufreq_abort("policy-frequency-range", -22);
		cpufreq_write(path, "scaling_governor", "performance\n");
		cpufreq_require_text(path, "scaling_governor", "performance\n");
		cpufreq_begin("policy"); adc5_integer("domain", domain); adc5_integer("policy", cpufreq_first_cpu[domain]);
		adc5_integer("related_mask", related); adc5_integer("affected_mask", affected);
		adc5_field("driver", "qcom-cpufreq-hw"); adc5_field("governor", "performance");
		adc5_integer("min_hw", low); adc5_integer("max_hw", high); adc5_end();
		long n = cpufreq_read(path, "scaling_available_frequencies", text, sizeof(text));
		if (n < 2 || text[n - 1] != '\n') cpufreq_abort("frequency-list", n < 0 ? n : -22);
		const char *cursor = text, *end = text + n - 1, *word; usize size;
		for (unsigned index = 0; index < 4; index++) {
			unsigned long khz;
			if (!adc5_word(&cursor, end, &word, &size) ||
			    !adc5_decimal(word, size, 0xffffffffUL, &khz) || khz != cpufreq_rates[domain][index])
				cpufreq_abort("frequency-list", -22);
			cpufreq_begin("frequency"); adc5_integer("domain", domain);
			adc5_integer("index", index); adc5_integer("khz", khz); adc5_end();
		}
		if (adc5_word(&cursor, end, &word, &size)) cpufreq_abort("frequency-list-extra", -22);
		u32 words[10], edge[2], clocks[2], opp;
		if (cpufreq_words(cpufreq_cpu_nodes[domain], "interconnects", words, 10) != 0 ||
		    cpufreq_words(cpufreq_cpu_nodes[domain], "qcom,freq-domain", edge, 2) != 0 ||
		    cpufreq_words(cpufreq_cpu_nodes[domain], "clocks", clocks, 2) != 0 ||
		    cpufreq_words(cpufreq_cpu_nodes[domain], "operating-points-v2", &opp, 1) != 0 ||
		    edge[0] != freq_phandle || edge[1] != domain || clocks[0] != edge[0] || clocks[1] != edge[1] ||
		    !opp || words[0] != gem || words[1] != 2 || words[2] != 0 || words[3] != mc ||
		    words[4] != 1 || words[5] != 0 || words[6] != l3_phandle || words[7] != 0 ||
		    words[8] != l3_phandle || words[9] != 1) cpufreq_abort("dual-icc-domain-edges", -22);
		cpufreq_begin("icc"); adc5_integer("domain", domain); adc5_integer("cpu", cpufreq_first_cpu[domain]);
		adc5_integer("freq_phandle", edge[0]); adc5_integer("opp_phandle", opp);
		adc5_integer("gem_phandle", gem); adc5_integer("mc_phandle", mc);
		adc5_integer("l3_phandle", words[6]); adc5_end();
	}
}

struct cpufreq_sample { unsigned long minimum, maximum, actual, completed, polls; };

static struct cpufreq_sample cpufreq_wait(unsigned domain, unsigned index, unsigned long started)
{
	struct cpufreq_sample sample = {0};
	unsigned long wanted = cpufreq_rates[domain][index];
	for (unsigned poll = 1; poll <= 201; poll++) {
		sample.minimum = cpufreq_number(cpufreq_paths[domain], "scaling_min_freq");
		sample.maximum = cpufreq_number(cpufreq_paths[domain], "scaling_max_freq");
		/* This attribute calls the LMH-aware driver getter, unlike scaling_cur_freq. */
		sample.actual = cpufreq_number(cpufreq_paths[domain], "cpuinfo_cur_freq");
		sample.completed = cpufreq_now(); sample.polls = poll;
		if (sample.completed < started || sample.completed - started > 3000000000UL)
			cpufreq_abort("policy-deadline", -110);
		if (sample.minimum == wanted && sample.maximum == wanted && sample.actual == wanted) return sample;
		struct timespec delay_time = {0, 10000000}, remaining;
		long rc = -4;
		for (unsigned interrupted = 0; interrupted < 64; interrupted++) {
			rc = S2(101, &delay_time, &remaining);
			if (rc != -4) break;
			delay_time = remaining;
		}
		if (rc != 0) cpufreq_abort("policy-wait", rc);
	}
	cpufreq_abort("policy-deadline", -110);
}

static struct cpufreq_sample cpufreq_clamp(unsigned domain, unsigned index, unsigned long started)
{
	const char *path = cpufreq_paths[domain];
	unsigned long wanted = cpufreq_rates[domain][index];
	if (index == 3) {
		cpufreq_write_number(path, "scaling_max_freq", wanted);
		cpufreq_write_number(path, "scaling_min_freq", wanted);
	} else {
		cpufreq_write_number(path, "scaling_min_freq", wanted);
		cpufreq_write_number(path, "scaling_max_freq", wanted);
	}
	return cpufreq_wait(domain, index, started);
}

/* TB371FC_L3_ICC_TRACE_WINDOW_BEGIN */
#if CONSUMER_L3_ICC_TRACE_WINDOW
/*
 * Only this explicitly selected PID1 owns this instance. The sysfs QoS writes
 * can schedule workers; a frequency getter is not an ICC completion barrier.
 * Fixed Linux 85d82e0d: trace.c, trace_output.c, trace_events.c and ring_buffer.c.
 * The regular trace file is read twice after stop; no pipe/snapshot is used.
 * Every new failure remains observational and does not abort the old consumer.
 */
#define L3W_ROOT "/tb371fc-l3-icc-trace"
#define L3W_INSTANCE L3W_ROOT "/instances/tb371fc-l3-icc-v1"
#define L3W_TRACE_BYTES (16U * 1024U)
#define L3W_FORMAT_BYTES 2048U
#define L3W_CONTROL_BYTES 4096U
#define L3W_STATS_BYTES 512U
#define L3W_BLOBS 31U
#define L3W_CHUNK_BYTES 384U
#define L3W_WIRE_BYTES (128U * 1024U)
#define L3W_WIRE_RECORDS 224U
#define L3W_CLOEXEC 0x80000
#define L3W_NOFOLLOW 0x20000
#define L3W_TRUNC 0x200
#define L3W_REMOVEDIR 0x200
_Static_assert(2U * L3W_CHUNK_BYTES + 180U <= 960U, "bounded trace hex record");
_Static_assert(L3W_TRACE_BYTES + 4U * L3W_FORMAT_BYTES +
               2U * L3W_CONTROL_BYTES + 24U * L3W_STATS_BYTES == 44U * 1024U,
               "fixed trace capture payload bound");

struct l3w_blob {
    const char *name;
    char *data;
    usize capacity;
    long rc;
};
static char l3w_formats[4][L3W_FORMAT_BYTES + 1U];
static char l3w_controls_data[2][L3W_CONTROL_BYTES + 1U];
static char l3w_stats[3][8][L3W_STATS_BYTES + 1U];
static char l3w_trace[L3W_TRACE_BYTES + 1U], l3w_trace_again[L3W_TRACE_BYTES + 1U];
static struct l3w_blob l3w_blobs[L3W_BLOBS];
static const char *const l3w_names[L3W_BLOBS] = {
    "format_bw_before", "format_end_before", "control_before",
    "stats_initial_cpu0", "stats_initial_cpu1", "stats_initial_cpu2", "stats_initial_cpu3",
    "stats_initial_cpu4", "stats_initial_cpu5", "stats_initial_cpu6", "stats_initial_cpu7",
    "stats_stop_cpu0", "stats_stop_cpu1", "stats_stop_cpu2", "stats_stop_cpu3",
    "stats_stop_cpu4", "stats_stop_cpu5", "stats_stop_cpu6", "stats_stop_cpu7",
    "trace", "format_bw_after", "format_end_after", "control_after",
    "stats_final_cpu0", "stats_final_cpu1", "stats_final_cpu2", "stats_final_cpu3",
    "stats_final_cpu4", "stats_final_cpu5", "stats_final_cpu6", "stats_final_cpu7"
};
static const char *const l3w_control_paths[] = {
    "current_tracer", "trace_clock", "buffer_size_kb", "tracing_cpumask", "tracing_on",
    "options/context-info", "options/raw", "options/hex", "options/bin", "options/verbose",
    "options/latency-format", "options/irq-info", "options/annotate", "options/userstacktrace",
    "options/stacktrace", "options/overwrite", "options/markers", "options/record-tgid",
    "trace_options", "set_event_pid", "set_event_notrace_pid", "set_event",
    "events/interconnect/icc_set_bw/filter", "events/interconnect/icc_set_bw_end/filter",
    "events/interconnect/icc_set_bw/enable", "events/interconnect/icc_set_bw_end/enable",
    "options/pause-on-trace", "buffer_subbuf_size_kb"
};
static const struct { const char *path, *value; } l3w_setup_writes[] = {
    {"tracing_on", "0\n"}, {"trace_clock", "global\n"},
    {"buffer_size_kb", "16\n"}, {"tracing_cpumask", "ff\n"},
    {"options/context-info", "1\n"}, {"options/raw", "0\n"}, {"options/hex", "0\n"},
    {"options/bin", "0\n"}, {"options/verbose", "0\n"}, {"options/latency-format", "0\n"},
    {"options/irq-info", "0\n"}, {"options/annotate", "0\n"},
    {"options/userstacktrace", "0\n"}, {"options/stacktrace", "0\n"},
    {"options/overwrite", "0\n"}, {"options/markers", "1\n"},
    {"options/pause-on-trace", "0\n"},
    {"events/interconnect/icc_set_bw/enable", "1\n"},
    {"events/interconnect/icc_set_bw_end/enable", "1\n"}
};
static const char *l3w_error_stage = "none";
static long l3w_error_rc, l3w_error_control = -1;
static long l3w_marker_fd = -1, l3w_tid, l3w_second_read_rc = -125;
static unsigned l3w_owned_dir, l3w_mounted, l3w_owned_instance;
static unsigned l3w_setup_done, l3w_markers, l3w_trace_same, l3w_stop_done, l3w_cleanup_done;
static unsigned l3w_wire_records, l3w_wire_bytes;
static char l3w_line[960];
static char *l3w_target;
static usize l3w_used, l3w_capacity;
static int l3w_builder_ok;

static void l3w_failure(const char *stage, long rc)
{
    if (equal(l3w_error_stage, "none")) {
        l3w_error_stage = stage;
        l3w_error_rc = rc;
    }
}

static void l3w_builder(char *buffer, usize capacity)
{
    l3w_target = buffer; l3w_capacity = capacity; l3w_used = 0; l3w_builder_ok = 1;
}

static void l3w_text(const char *text)
{
    while (*text) {
        if (l3w_used >= l3w_capacity) { l3w_builder_ok = 0; return; }
        l3w_target[l3w_used++] = *text++;
    }
}

static void l3w_unsigned(unsigned long value)
{
    char text[24];
    usize at = sizeof(text) - 1U;
    text[at] = 0;
    do { text[--at] = '0' + value % 10UL; value /= 10UL; } while (value);
    l3w_text(text + at);
}

static void l3w_signed(long value)
{
    if (value < 0) l3w_text("-");
    l3w_unsigned(value < 0 ? 0UL - (unsigned long)value : (unsigned long)value);
}

static void l3w_integer(const char *name, unsigned long value)
{
    l3w_text(" "); l3w_text(name); l3w_text("="); l3w_unsigned(value);
}

static void l3w_hex(const char *data, usize size)
{
    static const char digits[] = "0123456789abcdef";
    for (usize i = 0; i < size; i++) {
        u8 value = (u8)data[i];
        char pair[3] = {digits[value >> 4], digits[value & 15U], 0};
        l3w_text(pair);
    }
}

static int l3w_path(char path[256], const char *leaf)
{
    usize used = 0;
    const char *parts[] = {L3W_INSTANCE, "/", leaf};
    for (unsigned part = 0; part < 3U; part++)
        for (const char *p = parts[part]; *p; p++) {
            if (used >= 255U) { l3w_failure("path", -7); return 0; }
            path[used++] = *p;
        }
    path[used] = 0;
    return 1;
}

static long l3w_read(const char *leaf, char *data, usize capacity)
{
    char path[256];
    if (!l3w_path(path, leaf)) return -7;
    /* Existing bounded EOF/overflow/EINTR/close primitive, without its callers. */
    return adc5_read_all(path, data, capacity);
}

static int l3w_write_fd(long fd, const char *data, usize size, const char *stage)
{
    long rc = -4;
    for (unsigned calls = 0; calls < 64U; calls++) {
        rc = S3(64, fd, data, size);
        if (rc != -4) break;
    }
    if (rc != (long)size) { l3w_failure(stage, rc); return 0; }
    return 1;
}

static int l3w_write(const char *leaf, const char *value)
{
    char path[256];
    if (!l3w_path(path, leaf)) return 0;
    long fd = open_path(path, O_WRONLY | L3W_CLOEXEC | L3W_NOFOLLOW);
    if (fd < 0) { l3w_failure("control-open", fd); return 0; }
    int good = l3w_write_fd(fd, value, length(value), "control-write");
    long closed = S1(57, fd);
    if (closed != 0) { l3w_failure("control-close", closed); good = 0; }
    return good;
}

static int l3w_token(const char *raw, const char *wanted)
{
    usize size = length(wanted);
    while (*raw) {
        while (*raw == ' ' || *raw == '\n' || *raw == '\t') raw++;
        const char *first = raw;
        while (*raw && *raw != ' ' && *raw != '\n' && *raw != '\t') raw++;
        if ((usize)(raw - first) == size) {
            usize i = 0;
            while (i < size && first[i] == wanted[i]) i++;
            if (i == size) return 1;
        }
    }
    return 0;
}

static int l3w_clock(const char *raw)
{
    unsigned left = 0, right = 0;
    for (const char *p = raw; *p; p++) { left += *p == '['; right += *p == ']'; }
    return left == 1U && right == 1U && l3w_token(raw, "[global]");
}

static int l3w_mask(const char *raw)
{
    unsigned long value = 0;
    unsigned digits = 0;
    for (const char *p = raw; *p; p++) {
        unsigned digit;
        if (*p == ',' || *p == '\n') continue;
        if (*p >= '0' && *p <= '9') digit = *p - '0';
        else if (*p >= 'a' && *p <= 'f') digit = *p - 'a' + 10;
        else if (*p >= 'A' && *p <= 'F') digit = *p - 'A' + 10;
        else return 0;
        if (value > 15UL) return 0;
        value = value * 16UL + digit;
        digits++;
    }
    return digits && value == 255UL;
}

static int l3w_control_value(unsigned id, unsigned after, const char *raw)
{
    if (id == 0U) return equal(raw, "nop\n");
    if (id == 1U) return l3w_clock(raw);
    /*
     * The same instance must report 4 KiB subbuffers (read-only id 27).
     * AArch64's 16-byte header leaves 4080 bytes: the unchanged 16 KiB
     * request needs five pages, so Linux prints (5 * 4080) >> 10 == 19.
     */
    if (id == 2U) return equal(raw, "19\n");
    if (id == 3U) return l3w_mask(raw);
    if (id == 17U) return equal(raw, "0\n") || equal(raw, "1\n");
    if (id == 18U) return l3w_token(raw, "noprintk-msg-only");
    if (id == 19U || id == 20U) return !*raw;
    if (id == 21U) {
        if (after) return !*raw;
        return equal(raw, "interconnect:icc_set_bw\ninterconnect:icc_set_bw_end\n") ||
               equal(raw, "interconnect:icc_set_bw_end\ninterconnect:icc_set_bw\n");
    }
    if (id == 22U || id == 23U) return equal(raw, "none\n");
    if (id == 24U || id == 25U) return equal(raw, after ? "0\n" : "1\n");
    if (id == 27U) return equal(raw, "4\n");
    return equal(raw, id == 5U || id == 16U ? "1\n" : "0\n");
}

static int l3w_capture_controls(unsigned after)
{
    struct l3w_blob *blob = &l3w_blobs[after ? 22U : 2U];
    char raw[2049];
    int good = 1;
    l3w_builder(blob->data, blob->capacity - 1U);
    for (unsigned id = 0; id < sizeof(l3w_control_paths) / sizeof(l3w_control_paths[0]); id++) {
        long rc = l3w_read(l3w_control_paths[id], raw, sizeof(raw));
        l3w_text("id="); l3w_unsigned(id); l3w_text(" rc="); l3w_signed(rc);
        l3w_text(" data=");
        if (rc > 0) l3w_hex(raw, (usize)rc); else l3w_text("-");
        l3w_text("\n");
        if (rc < 0 || !l3w_control_value(id, after, raw)) {
            if (equal(l3w_error_stage, "none")) l3w_error_control = (long)id;
            l3w_failure(rc < 0 ? "control-read" : "control-value", rc);
            good = 0;
        }
    }
    if (!l3w_builder_ok) {
        blob->rc = -7; l3w_failure("control-packet-budget", -7); return 0;
    }
    blob->data[l3w_used] = 0; blob->rc = (long)l3w_used;
    return good;
}

static int l3w_capture_blob(unsigned id, const char *path)
{
    struct l3w_blob *blob = &l3w_blobs[id];
    blob->rc = l3w_read(path, blob->data, blob->capacity);
    if (blob->rc <= 0) { l3w_failure(blob->name, blob->rc); return 0; }
    return 1;
}

static int l3w_capture_stats(unsigned phase)
{
    unsigned start = phase == 0U ? 3U : phase == 1U ? 11U : 23U;
    int good = 1;
    for (unsigned cpu = 0; cpu < 8U; cpu++) {
        char leaf[] = "per_cpu/cpu0/stats";
        leaf[11] = '0' + cpu;
        if (!l3w_capture_blob(start + cpu, leaf)) good = 0;
    }
    return good;
}

static int l3w_same(const char *a, long a_size, const char *b, long b_size)
{
    if (a_size < 0 || a_size != b_size) return 0;
    for (long i = 0; i < a_size; i++) if (a[i] != b[i]) return 0;
    return 1;
}

static void l3w_initialize(void)
{
    for (unsigned i = 0; i < L3W_BLOBS; i++) {
        l3w_blobs[i].name = l3w_names[i]; l3w_blobs[i].rc = -125;
    }
    for (unsigned i = 0; i < 4U; i++) {
        unsigned id = i < 2U ? i : i + 18U;
        l3w_blobs[id].data = l3w_formats[i];
        l3w_blobs[id].capacity = sizeof(l3w_formats[i]);
    }
    for (unsigned i = 0; i < 2U; i++) {
        unsigned id = i ? 22U : 2U;
        l3w_blobs[id].data = l3w_controls_data[i];
        l3w_blobs[id].capacity = sizeof(l3w_controls_data[i]);
    }
    for (unsigned phase = 0; phase < 3U; phase++)
        for (unsigned cpu = 0; cpu < 8U; cpu++) {
            unsigned id = (phase == 0U ? 3U : phase == 1U ? 11U : 23U) + cpu;
            l3w_blobs[id].data = l3w_stats[phase][cpu];
            l3w_blobs[id].capacity = sizeof(l3w_stats[phase][cpu]);
        }
    l3w_blobs[19].data = l3w_trace;
    l3w_blobs[19].capacity = sizeof(l3w_trace);
}

static void l3w_prepare(void)
{
    char path[256];
    l3w_initialize();
    long rc = S3(34, AT_FDCWD, L3W_ROOT, 0700);
    if (rc != 0) { l3w_failure("mount-directory", rc); return; }
    l3w_owned_dir = 1;
    rc = S5(40, "tracefs", L3W_ROOT, "tracefs", 14, 0);
    if (rc != 0) { l3w_failure("mount-tracefs", rc); return; }
    l3w_mounted = 1;
    rc = S3(34, AT_FDCWD, L3W_INSTANCE, 0700);
    if (rc != 0) { l3w_failure("instance-directory", rc); return; }
    l3w_owned_instance = 1;
    for (unsigned i = 0; i < sizeof(l3w_setup_writes) / sizeof(l3w_setup_writes[0]); i++)
        if (!l3w_write(l3w_setup_writes[i].path, l3w_setup_writes[i].value)) return;
    if (!l3w_capture_blob(0U, "events/interconnect/icc_set_bw/format") ||
        !l3w_capture_blob(1U, "events/interconnect/icc_set_bw_end/format") ||
        !l3w_capture_controls(0U)) return;
    if (!l3w_path(path, "trace")) return;
    long cleared = open_path(path, O_WRONLY | L3W_TRUNC | L3W_CLOEXEC | L3W_NOFOLLOW);
    if (cleared < 0) { l3w_failure("clear-open", cleared); return; }
    rc = S1(57, cleared);
    if (rc != 0) { l3w_failure("clear-close", rc); return; }
    if (!l3w_capture_stats(0U)) return;
    if (!l3w_path(path, "trace_marker")) return;
    l3w_marker_fd = open_path(path, O_WRONLY | L3W_CLOEXEC | L3W_NOFOLLOW);
    if (l3w_marker_fd < 0) { l3w_failure("marker-open", l3w_marker_fd); return; }
    l3w_tid = S1(178, 0);
    if (l3w_tid != 1) { l3w_failure("marker-tid", l3w_tid); return; }
    if (!l3w_write("tracing_on", "1\n")) return;
    char enabled[8];
    rc = l3w_read("tracing_on", enabled, sizeof(enabled));
    if (rc != 2 || !equal(enabled, "1\n")) { l3w_failure("tracing-on-readback", rc); return; }
    l3w_setup_done = 1;
}

static void l3w_mark(unsigned kind, unsigned edge, unsigned seq,
                     unsigned domain, unsigned index, unsigned long khz)
{
    if (!l3w_setup_done || !equal(l3w_error_stage, "none")) return;
    if (kind > 1U || edge > 1U || domain >= 3U || index >= 4U ||
        seq >= (kind ? 6U : 3U) || l3w_markers >= 18U) {
        l3w_failure("marker-arguments", -22); return;
    }
    l3w_builder(l3w_line, sizeof(l3w_line));
    l3w_text("TB371FC_L3_ICC_WINDOW_V1 kind=");
    l3w_text(kind ? "transition" : "prepare");
    l3w_text(" edge="); l3w_text(edge ? "end" : "begin");
    l3w_integer("seq", seq); l3w_integer("domain", domain);
    l3w_integer("index", index); l3w_integer("khz", khz);
    l3w_integer("tid", (unsigned long)l3w_tid); l3w_text("\n");
    if (!l3w_builder_ok) { l3w_failure("marker-budget", -7); return; }
    if (l3w_write_fd(l3w_marker_fd, l3w_line, l3w_used, "marker-write")) l3w_markers++;
}

static void l3w_wire_begin(const char *kind)
{
    l3w_builder(l3w_line, sizeof(l3w_line));
    l3w_text("TB371FC_L3_ICC_TRACE_WINDOW_V1 record="); l3w_text(kind);
}

static int l3w_wire_emit(void)
{
    l3w_text("\n");
    if (!l3w_builder_ok || l3w_wire_records >= L3W_WIRE_RECORDS ||
        l3w_used > L3W_WIRE_BYTES - l3w_wire_bytes) return 0;
    if (!protocol_record_write(l3w_line, l3w_used)) return 0;
    l3w_wire_records++; l3w_wire_bytes += (unsigned)l3w_used;
    return 1;
}

static void l3w_emit_capture(void)
{
    usize payload = 0;
    l3w_wire_begin("begin");
    l3w_integer("version", 1U); l3w_integer("blobs", L3W_BLOBS);
    l3w_integer("windows", 9U); l3w_integer("expected_markers", 18U);
    l3w_text(" manifest_sha256="); l3w_text(CONSUMER_VENUS_MANIFEST_SHA);
    if (!l3w_wire_emit()) return;
    l3w_wire_begin("status");
    l3w_integer("setup_done", l3w_setup_done); l3w_integer("marker_writes", l3w_markers);
    l3w_integer("stop_done", l3w_stop_done); l3w_integer("trace_same", l3w_trace_same);
    l3w_integer("cleanup_done", l3w_cleanup_done);
    l3w_text(" second_read_rc="); l3w_signed(l3w_second_read_rc);
    l3w_text(" stage="); l3w_text(l3w_error_stage);
    l3w_text(" rc="); l3w_signed(l3w_error_rc);
    l3w_text(" control_id="); l3w_signed(l3w_error_control);
    if (!l3w_wire_emit()) return;
    for (unsigned id = 0; id < L3W_BLOBS; id++) {
        const struct l3w_blob *blob = &l3w_blobs[id];
        usize size = blob->rc >= 0 ? (usize)blob->rc : 0U;
        usize chunks = (size + L3W_CHUNK_BYTES - 1U) / L3W_CHUNK_BYTES;
        if (size >= blob->capacity || payload > 44U * 1024U - size) return;
        payload += size;
        l3w_wire_begin("blob"); l3w_integer("id", id);
        l3w_text(" role="); l3w_text(blob->name);
        l3w_text(" rc="); l3w_signed(blob->rc);
        l3w_integer("bytes", size); l3w_integer("chunks", chunks);
        if (!l3w_wire_emit()) return;
        for (usize seq = 0, offset = 0; offset < size; seq++) {
            usize count = size - offset;
            if (count > L3W_CHUNK_BYTES) count = L3W_CHUNK_BYTES;
            l3w_wire_begin("chunk"); l3w_integer("id", id); l3w_integer("seq", seq);
            l3w_integer("offset", offset); l3w_integer("bytes", count);
            l3w_text(" data="); l3w_hex(blob->data + offset, count);
            if (!l3w_wire_emit()) return;
            offset += count;
        }
    }
    l3w_wire_begin("end"); l3w_integer("blobs", L3W_BLOBS);
    l3w_integer("payload_bytes", payload); l3w_integer("records_before_end", l3w_wire_records);
    (void)l3w_wire_emit();
}

static void l3w_finish(void)
{
    int cleanup = 1;
    if (l3w_owned_instance) {
        int stopped = l3w_write("tracing_on", "0\n");
        if (!l3w_write("events/interconnect/icc_set_bw/enable", "0\n")) stopped = 0;
        if (!l3w_write("events/interconnect/icc_set_bw_end/enable", "0\n")) stopped = 0;
        l3w_stop_done = (unsigned)stopped;
        if (!stopped) cleanup = 0;
        if (l3w_marker_fd >= 0) {
            long rc = S1(57, l3w_marker_fd);
            l3w_marker_fd = -1;
            if (rc != 0) { l3w_failure("marker-close", rc); cleanup = 0; }
        }
        if (l3w_setup_done && stopped) {
            (void)l3w_capture_stats(1U);
            l3w_blobs[19].rc = l3w_read("trace", l3w_trace, sizeof(l3w_trace));
            l3w_second_read_rc = l3w_read("trace", l3w_trace_again, sizeof(l3w_trace_again));
            l3w_trace_same = l3w_same(l3w_trace, l3w_blobs[19].rc,
                                     l3w_trace_again, l3w_second_read_rc);
            if (!l3w_trace_same) l3w_failure("trace-double-read", l3w_second_read_rc);
            (void)l3w_capture_blob(20U, "events/interconnect/icc_set_bw/format");
            (void)l3w_capture_blob(21U, "events/interconnect/icc_set_bw_end/format");
            if (!l3w_same(l3w_formats[0], l3w_blobs[0].rc, l3w_formats[2], l3w_blobs[20].rc) ||
                !l3w_same(l3w_formats[1], l3w_blobs[1].rc, l3w_formats[3], l3w_blobs[21].rc))
                l3w_failure("format-changed", -22);
            (void)l3w_capture_controls(1U);
            (void)l3w_capture_stats(2U);
        }
        long rc = S3(35, AT_FDCWD, L3W_INSTANCE, L3W_REMOVEDIR);
        if (rc != 0) { l3w_failure("remove-instance", rc); cleanup = 0; }
    }
    if (l3w_mounted) {
        long rc = S2(39, L3W_ROOT, 0);
        if (rc != 0) { l3w_failure("unmount", rc); cleanup = 0; }
    }
    if (l3w_owned_dir) {
        long rc = S3(35, AT_FDCWD, L3W_ROOT, L3W_REMOVEDIR);
        if (rc != 0) { l3w_failure("remove-mount-directory", rc); cleanup = 0; }
    }
    l3w_cleanup_done = (unsigned)cleanup;
    l3w_emit_capture();
}
#endif
/* TB371FC_L3_ICC_TRACE_WINDOW_END */

static void observe_cpufreq_reference(void)
{
	cpufreq_check_chosen();
	u32 freq = cpufreq_provider("cpufreq", "/sys/bus/platform/drivers/qcom-cpufreq-hw",
				   "/sys/firmware/devicetree/base/soc@0/cpufreq@18591000");
	u32 l3 = cpufreq_provider("l3", "/sys/bus/platform/drivers/osm-l3",
				 "/sys/firmware/devicetree/base/soc@0/interconnect@18590000");
	if (freq == l3) cpufreq_abort("provider-alias", -22);
	cpufreq_inventory(freq, l3);
/* TB371FC_L3_ICC_TRACE_WINDOW_PREPARE_BEGIN */
#if CONSUMER_L3_ICC_TRACE_WINDOW
	l3w_prepare();
#endif
/* TB371FC_L3_ICC_TRACE_WINDOW_PREPARE_END */
	for (unsigned domain = 0; domain < 3; domain++) {
/* TB371FC_L3_ICC_TRACE_WINDOW_PREPARE_BEGIN_BEGIN */
#if CONSUMER_L3_ICC_TRACE_WINDOW
		l3w_mark(0U, 0U, domain, domain, 0U, cpufreq_rates[domain][0]);
#endif
/* TB371FC_L3_ICC_TRACE_WINDOW_PREPARE_BEGIN_END */
		unsigned long started = cpufreq_now();
		struct cpufreq_sample s = cpufreq_clamp(domain, 0, started);
/* TB371FC_L3_ICC_TRACE_WINDOW_PREPARE_END_BEGIN */
#if CONSUMER_L3_ICC_TRACE_WINDOW
		l3w_mark(0U, 1U, domain, domain, 0U, cpufreq_rates[domain][0]);
#endif
/* TB371FC_L3_ICC_TRACE_WINDOW_PREPARE_END_END */
		cpufreq_begin("prepared"); adc5_integer("domain", domain);
		adc5_integer("minimum", s.minimum); adc5_integer("maximum", s.maximum);
		adc5_integer("actual", s.actual); adc5_integer("started_ns", started);
		adc5_integer("completed_ns", s.completed); adc5_integer("polls", s.polls); adc5_end();
	}
	for (unsigned seq = 0; seq < 6; seq++) {
		unsigned domain = seq / 2, index = seq % 2 ? 0 : 3;
/* TB371FC_L3_ICC_TRACE_WINDOW_TRANSITION_BEGIN_BEGIN */
#if CONSUMER_L3_ICC_TRACE_WINDOW
		l3w_mark(1U, 0U, seq, domain, index, cpufreq_rates[domain][index]);
#endif
/* TB371FC_L3_ICC_TRACE_WINDOW_TRANSITION_BEGIN_END */
		unsigned long started = cpufreq_now();
		cpufreq_begin("begin"); adc5_integer("seq", seq); adc5_integer("domain", domain);
		adc5_integer("index", index); adc5_integer("khz", cpufreq_rates[domain][index]);
		adc5_integer("started_ns", started); adc5_end();
		struct cpufreq_sample s = cpufreq_clamp(domain, index, started);
/* TB371FC_L3_ICC_TRACE_WINDOW_TRANSITION_END_BEGIN */
#if CONSUMER_L3_ICC_TRACE_WINDOW
		l3w_mark(1U, 1U, seq, domain, index, cpufreq_rates[domain][index]);
#endif
/* TB371FC_L3_ICC_TRACE_WINDOW_TRANSITION_END_END */
		cpufreq_begin("transition"); adc5_integer("seq", seq); adc5_integer("domain", domain);
		adc5_integer("index", index); adc5_integer("minimum", s.minimum); adc5_integer("maximum", s.maximum);
		adc5_integer("actual", s.actual); adc5_integer("completed_ns", s.completed);
		adc5_integer("polls", s.polls); adc5_end();
		for (unsigned peer = 0; peer < 3; peer++) {
			const char *path = cpufreq_paths[peer];
			unsigned long minimum = cpufreq_number(path, "scaling_min_freq");
			unsigned long maximum = cpufreq_number(path, "scaling_max_freq");
			unsigned long actual = cpufreq_number(path, "cpuinfo_cur_freq");
			unsigned long expected = cpufreq_rates[peer][peer == domain ? index : 0];
			if (minimum != expected || maximum != expected || actual != expected)
				cpufreq_abort("peer-feedback", -22);
			cpufreq_begin("feedback"); adc5_integer("seq", seq); adc5_integer("domain", peer);
			adc5_integer("minimum", minimum); adc5_integer("maximum", maximum);
			adc5_integer("actual", actual); adc5_end();
		}
	}
/* TB371FC_L3_ICC_TRACE_WINDOW_FINISH_BEGIN */
#if CONSUMER_L3_ICC_TRACE_WINDOW
	l3w_finish();
#endif
/* TB371FC_L3_ICC_TRACE_WINDOW_FINISH_END */
}
#endif


#if CONSUMER_UFS_REFERENCE
/* Ordinary block I/O from QEMU ad2753 tb371fc/tests/ufs-guest.c.
 * This branch needs no stock contents, handoff state, RPMB or inline crypto.
 * Linux v6.12.114 arm64 fcntl/asm-generic unistd/linux fs.h define these ABI
 * values. O_DIRECT and page-aligned buffers keep reads out of the page cache.
 */
#define UFS_DISK_BYTES (64UL * 1024 * 1024)
#define UFS_IO_OFFSET (4UL * 1024 * 1024)
#define UFS_IO_BYTES 32768UL
#define UFS_ARM64_O_DIRECT 0200000
#define UFS_ARM64_O_CLOEXEC 02000000
#define UFS_BLKSSZGET 0x1268
#define UFS_BLKGETSIZE64 0x80081272UL
static u8 ufs_write_buffer[UFS_IO_BYTES] __attribute__((aligned(4096)));
static u8 ufs_read_buffer[UFS_IO_BYTES] __attribute__((aligned(4096)));

static void ufs_begin(const char *record)
{
	adc5_line_used = 0;
	adc5_append("TB371FC_UFS_REFERENCE_V1 record=");
	adc5_append(record);
}

static int ufs_lun_zero(const char *path)
{
	const char *leaf = path;
	for (const char *p = path; *p; p++) if (*p == '/') leaf = p + 1;
	const char *p = leaf;
	while (*p >= '0' && *p <= '9') p++;
	return p != leaf && equal(p, ":0:0:0");
}

static int ufs_block_name(const char *name)
{
	if (name[0] != 's' || name[1] != 'd' || !name[2]) return 0;
	for (const char *p = name + 2; *p; p++)
		if (*p < 'a' || *p > 'z') return 0;
	return 1;
}

static long ufs_find_block(const char *hci, char *block, char *scsi, char *device)
{
	struct adc5_directory dir;
	char name[64], raw[ADC5_PATH_CAP], candidate[ADC5_PATH_CAP];
	char parent[ADC5_PATH_CAP];
	long rc = adc5_dir_open(&dir, "/sys/class/block");
	unsigned found = 0;
	if (rc < 0) return rc;
	while ((rc = adc5_dir_next(&dir, name, sizeof(name))) > 0) {
		if (!ufs_block_name(name)) continue;
		if (adc5_target("/sys/class/block", name, raw, candidate) != 1 ||
		    !adc5_prefix(candidate, hci) || candidate[length(hci)] != '/' ||
		    adc5_target(candidate, "device", raw, parent) != 1 ||
		    !adc5_prefix(parent, hci) || parent[length(hci)] != '/' ||
		    !ufs_lun_zero(parent)) continue;
		if (++found != 1 || !adc5_copy(block, ADC5_PATH_CAP, candidate) ||
		    !adc5_copy(scsi, ADC5_PATH_CAP, parent) ||
		    !adc5_path(device, "/dev", name)) {
			rc = -22;
			break;
		}
	}
	long closed = S1(57, dir.fd);
	if (rc < 0) return rc;
	if (closed < 0) return closed;
	return found == 1 ? 1 : 0;
}

static int ufs_default_dma_strict(const char *hci, char *group)
{
	char raw[ADC5_PATH_CAP], path[ADC5_PATH_CAP], mode[16];
	if (adc5_target(hci, "iommu_group", raw, group) != 1 ||
	    !adc5_prefix(group, "/sys/kernel/iommu_groups/")) return 0;
	const char *p = group + length("/sys/kernel/iommu_groups/");
	if (!*p) return 0;
	for (; *p; p++) if (*p < '0' || *p > '9') return 0;
	if (!adc5_path(path, group, "type")) return 0;
	return adc5_read_all(path, mode, sizeof(mode)) == 4 && equal(mode, "DMA\n");
}

static int ufs_payload_equal(void)
{
	for (usize i = 0; i < UFS_IO_BYTES; i++)
		if (ufs_read_buffer[i] != ufs_write_buffer[i]) return 0;
	return 1;
}

static void observe_ufs_reference(void)
{
	static const char *names[] = {
		"hci_bound", "phy_bound", "block_parent", "scsi_lun0",
		"iommu_default_dma_strict", "block_open", "sector_bytes", "capacity_bytes",
		"direct_write_bytes", "fsync_rc", "direct_read_equal", "close_rc",
		"reopen_equal", "final_close_rc",
	};
	static const long expected[] = {
		1, 1, 1, 1, 1, 1, 4096, UFS_DISK_BYTES, UFS_IO_BYTES, 0, 1, 0, 1, 0,
	};
	long actual[sizeof(expected) / sizeof(expected[0])];
	char hci[ADC5_PATH_CAP], block[ADC5_PATH_CAP];
	char scsi[ADC5_PATH_CAP], group[ADC5_PATH_CAP];
	char raw[ADC5_PATH_CAP], device[ADC5_PATH_CAP];
	long fd = -1, rc = 0, found = 0;
	u32 sector = 0;
	unsigned long capacity = 0;
	unsigned failures = 0;
	adc5_copy(hci, sizeof(hci), "unavailable");
	adc5_copy(block, sizeof(block), "unavailable");
	adc5_copy(scsi, sizeof(scsi), "unavailable");
	adc5_copy(group, sizeof(group), "unavailable");
	for (unsigned i = 0; i < sizeof(actual) / sizeof(actual[0]); i++) actual[i] = -125;
	if (adc5_target("/sys/bus/platform/devices", "1d84000.ufshc", raw, hci) != 1)
		goto done;
	/* A bounded ordinary discovery wait, before the unchanged CPUFreq sequence. */
	for (unsigned attempt = 0; attempt < 3000; attempt++) {
		found = ufs_find_block(hci, block, scsi, device);
		if (found == 1) break;
		delay();
	}
	actual[0] = pdc_link_has_suffix("/sys/bus/platform/devices/1d84000.ufshc/driver",
	                                "/ufshcd-qcom");
	actual[1] = pdc_link_has_suffix("/sys/bus/platform/devices/1d87000.phy/driver",
	                                "/qcom-qmp-ufs-phy");
	actual[2] = found == 1;
	actual[3] = found == 1 && ufs_lun_zero(scsi);
	actual[4] = ufs_default_dma_strict(hci, group);
	if (!actual[0] || !actual[1] || !actual[2] || !actual[3] || !actual[4]) goto done;
	fd = open_path(device, O_RDWR | UFS_ARM64_O_DIRECT | UFS_ARM64_O_CLOEXEC);
	actual[5] = fd >= 0 ? 1 : fd;
	if (fd < 0) goto done;
	rc = S3(29, fd, UFS_BLKSSZGET, &sector);
	actual[6] = rc < 0 ? rc : (long)sector;
	rc = S3(29, fd, UFS_BLKGETSIZE64, &capacity);
	actual[7] = rc < 0 ? rc : (capacity <= UFS_DISK_BYTES ? (long)capacity : -75);
	if (actual[6] != 4096 || actual[7] != (long)UFS_DISK_BYTES) goto done;
	for (usize i = 0; i < UFS_IO_BYTES; i++) {
		ufs_write_buffer[i] = (u8)((i * 37 + 0x61) & 255);
		ufs_read_buffer[i] = 0;
	}
	actual[8] = S4(68, fd, ufs_write_buffer, UFS_IO_BYTES, UFS_IO_OFFSET);
	actual[9] = S1(82, fd);
	rc = S4(67, fd, ufs_read_buffer, UFS_IO_BYTES, UFS_IO_OFFSET);
	actual[10] = rc < 0 ? rc : (rc == (long)UFS_IO_BYTES && ufs_payload_equal());
	actual[11] = S1(57, fd);
	fd = -1;
	fd = open_path(device, O_RDWR | UFS_ARM64_O_DIRECT | UFS_ARM64_O_CLOEXEC);
	if (fd < 0) {
		actual[12] = fd;
		goto done;
	}
	for (usize i = 0; i < UFS_IO_BYTES; i++) ufs_read_buffer[i] = 0;
	rc = S4(67, fd, ufs_read_buffer, UFS_IO_BYTES, UFS_IO_OFFSET);
	actual[12] = rc < 0 ? rc : (rc == (long)UFS_IO_BYTES && ufs_payload_equal());
	actual[13] = S1(57, fd);
	fd = -1;
done:
	if (fd >= 0) {
		rc = S1(57, fd);
		if (actual[13] == -125) actual[13] = rc;
	}
	const char *identity_names[] = {"hci", "block", "scsi", "iommu_group"};
	const char *identity_paths[] = {hci, block, scsi, group};
	for (unsigned i = 0; i < 4; i++) {
		ufs_begin("identity");
		adc5_field("name", identity_names[i]); adc5_field("path", identity_paths[i]); adc5_end();
	}
	for (unsigned i = 0; i < sizeof(actual) / sizeof(actual[0]); i++) {
		ufs_begin("check"); adc5_field("name", names[i]);
		adc5_signed("actual", actual[i]); adc5_signed("expected", expected[i]); adc5_end();
		if (actual[i] != expected[i]) failures++;
	}
	ufs_begin("result");
	adc5_integer("checks", sizeof(actual) / sizeof(actual[0]));
	adc5_integer("failures", failures); adc5_end();
	/* Continue all pre-existing domains even after a failed UFS sub-check. */
}
#endif


#if CONSUMER_USB_REFERENCE
/*
 * Linux v6.12.114 roles/class.c and typec/class.c register class devices
 * with a parent and fwnode, but do not promise a class-device of_node link.
 * Join their actual device link to separately observed platform providers.
 * This is finite metadata observation, not a PHY/PD/peer traffic test.
 */
#ifndef CONSUMER_USB_MODULE_ROWS
#error "USB requires the generated, authenticated USB21 load-plan header"
#endif
_Static_assert(CONSUMER_USB_MODULE_COUNT >= 5 && CONSUMER_USB_MODULE_COUNT <= 21,
	       "bounded USB module closure");
struct usb_module_definition { const char *name, *filename, *sha256; };
static const struct usb_module_definition usb_modules[] = {CONSUMER_USB_MODULE_ROWS};
_Static_assert(sizeof(usb_modules) / sizeof(usb_modules[0]) == CONSUMER_USB_MODULE_COUNT,
	       "USB module header row count");
struct usb_provider_definition { const char *role, *driver, *node; };
static const struct usb_provider_definition usb_providers[] = {
	{"wrapper", "/sys/bus/platform/drivers/dwc3-qcom",
	 "/sys/firmware/devicetree/base/soc@0/usb@a6f8800"},
	{"core", "/sys/bus/platform/drivers/dwc3",
	 "/sys/firmware/devicetree/base/soc@0/usb@a6f8800/usb@a600000"},
	{"hs_phy", "/sys/bus/platform/drivers/qcom-snps-hs-femto-v2-phy",
	 "/sys/firmware/devicetree/base/soc@0/phy@88e3000"},
	{"ss_phy", "/sys/bus/platform/drivers/qcom-qmp-combo-phy",
	 "/sys/firmware/devicetree/base/soc@0/phy@88e8000"},
	{"vbus", "/sys/bus/platform/drivers/qcom-usb-vbus-regulator",
	 "/sys/firmware/devicetree/base/soc@0/spmi@c440000/pmic@2/usb-vbus-regulator@1100"},
	{"typec", "/sys/bus/platform/drivers/qcom,pmic-typec",
	 "/sys/firmware/devicetree/base/soc@0/spmi@c440000/pmic@2/typec@1500"},
	{"retimer", "/sys/bus/i2c/drivers/ps5169",
	 "/sys/firmware/devicetree/base/soc@0/geniqup@ac0000/i2c@a84000/typec-retimer@28"},
	{"sbu_mux", "/sys/bus/i2c/drivers/fsa4480",
	 "/sys/firmware/devicetree/base/soc@0/geniqup@8c0000/i2c@894000/typec-mux@42"},
};
struct usb_observed_provider {
	long rc;
	char path[ADC5_PATH_CAP], node[ADC5_PATH_CAP], driver[ADC5_PATH_CAP];
};
struct usb_observed_class {
	long rc;
	char path[ADC5_PATH_CAP], parent[ADC5_PATH_CAP], entry[128];
};
static struct usb_observed_provider usb_observed[8];
static struct usb_observed_class usb_role, usb_typec;
static long usb_module_results[21][3];

static void usb_begin(const char *record)
{
	adc5_line_used = 0;
	adc5_append("TB371FC_USB_REFERENCE_V1 record="); adc5_append(record);
}

static void usb_identity(const char *role, const char *key, const char *value)
{
	usb_begin("identity"); adc5_field("role", role); adc5_field("key", key);
	adc5_field("value", value); adc5_end();
}

static unsigned long usb_now(void)
{
	struct timespec t;
	if (S2(113, 1, &t) != 0 || t.sec < 0 || t.nsec < 0 || t.nsec >= 1000000000L ||
	    (unsigned long)t.sec > (~0UL - (unsigned long)t.nsec) / 1000000000UL) return 0;
	return (unsigned long)t.sec * 1000000000UL + (unsigned long)t.nsec;
}

static int usb_control_entry(const char *name)
{
	return equal(name, ".") || equal(name, "..") || equal(name, "bind") ||
	       equal(name, "unbind") || equal(name, "uevent") || equal(name, "module") ||
	       equal(name, "new_id") || equal(name, "remove_id");
}

static long usb_find_provider(unsigned index)
{
	const struct usb_provider_definition *def = &usb_providers[index];
	struct usb_observed_provider *id = &usb_observed[index];
	struct adc5_directory dir;
	char entry[128], raw[ADC5_PATH_CAP], path[ADC5_PATH_CAP];
	char node[ADC5_PATH_CAP], driver[ADC5_PATH_CAP];
	unsigned found = 0;
	adc5_copy(id->path, sizeof(id->path), "unavailable");
	adc5_copy(id->node, sizeof(id->node), "unavailable");
	adc5_copy(id->driver, sizeof(id->driver), "unavailable");
	long rc = adc5_dir_open(&dir, def->driver);
	if (rc < 0) return rc == -2 ? 0 : rc;
	while ((rc = adc5_dir_next(&dir, entry, sizeof(entry))) > 0) {
		if (usb_control_entry(entry)) continue;
		rc = adc5_target(def->driver, entry, raw, path);
		if (rc < 0) break;
		rc = adc5_target(path, "of_node", raw, node);
		if (rc < 0) break;
		if (!equal(node, def->node)) continue;
		rc = adc5_target(path, "driver", raw, driver);
		if (rc < 0) break;
		if (!equal(driver, def->driver) || !adc5_prefix(path, "/sys/devices/platform/") || ++found != 1) {
			rc = -22; break;
		}
		if (!adc5_copy(id->path, sizeof(id->path), path) ||
		    !adc5_copy(id->node, sizeof(id->node), node) ||
		    !adc5_copy(id->driver, sizeof(id->driver), driver)) { rc = -7; break; }
	}
	long closed = S1(57, dir.fd);
	if (rc < 0) return rc;
	if (closed < 0) return closed;
	return found == 1 ? 1 : 0;
}

static int usb_typec_port_name(const char *name)
{
	if (!adc5_prefix(name, "port")) return 0;
	const char *p = name + 4;
	if (!*p) return 0;
	for (; *p; p++) if (*p < '0' || *p > '9') return 0;
	return 1;
}

static long usb_find_class(const char *directory, const char *parent,
			   int typec, struct usb_observed_class *id)
{
	struct adc5_directory dir;
	char entry[128], raw[ADC5_PATH_CAP], path[ADC5_PATH_CAP], actual[ADC5_PATH_CAP];
	unsigned found = 0;
	adc5_copy(id->path, sizeof(id->path), "unavailable");
	adc5_copy(id->parent, sizeof(id->parent), "unavailable");
	adc5_copy(id->entry, sizeof(id->entry), "unavailable");
	long rc = adc5_dir_open(&dir, directory);
	if (rc < 0) return rc == -2 ? 0 : rc;
	while ((rc = adc5_dir_next(&dir, entry, sizeof(entry))) > 0) {
		if (equal(entry, ".") || equal(entry, "..") || (typec && !usb_typec_port_name(entry))) continue;
		rc = adc5_target(directory, entry, raw, path);
		if (rc < 0) break;
		rc = adc5_target(path, "device", raw, actual);
		if (rc < 0) break;
		if (!equal(actual, parent)) continue;
		if (!adc5_prefix(path, parent) || path[length(parent)] != '/' || ++found != 1) {
			rc = -22; break;
		}
		if (!adc5_copy(id->path, sizeof(id->path), path) ||
		    !adc5_copy(id->parent, sizeof(id->parent), actual) ||
		    !adc5_copy(id->entry, sizeof(id->entry), entry)) { rc = -7; break; }
	}
	long closed = S1(57, dir.fd);
	if (rc < 0) return rc;
	if (closed < 0) return closed;
	return found == 1 ? 1 : 0;
}

static long usb_observe_link(const char *dir, const char *leaf, const char *wanted, char *target)
{
	char raw[ADC5_PATH_CAP];
	adc5_copy(target, ADC5_PATH_CAP, "unavailable");
	long rc = adc5_target(dir, leaf, raw, target);
	if (rc == 1 && !equal(target, wanted)) return -22;
	return rc;
}

static long usb_partner_inventory(const char *port, unsigned *partners, unsigned *cables)
{
	struct adc5_directory dir;
	char entry[128], wanted_partner[128], wanted_cable[128];
	usize size = length(port);
	*partners = *cables = 0;
	if (size + 9 >= sizeof(wanted_partner)) return -7;
	for (usize i = 0; i < size; i++) wanted_partner[i] = wanted_cable[i] = port[i];
	if (!adc5_copy(wanted_partner + size, sizeof(wanted_partner) - size, "-partner") ||
	    !adc5_copy(wanted_cable + size, sizeof(wanted_cable) - size, "-cable")) return -7;
	long rc = adc5_dir_open(&dir, "/sys/class/typec");
	if (rc < 0) return rc;
	while ((rc = adc5_dir_next(&dir, entry, sizeof(entry))) > 0) {
		if (equal(entry, wanted_partner)) (*partners)++;
		if (equal(entry, wanted_cable)) (*cables)++;
	}
	long closed = S1(57, dir.fd);
	return rc < 0 ? rc : closed < 0 ? closed : 0;
}

static int usb_attribute(const char *name, const char *one, const char *two)
{
	char path[ADC5_PATH_CAP], value[64], hex[129];
	long rc = -7;
	if (usb_typec.rc == 1 && adc5_path(path, usb_typec.path, name))
		rc = adc5_read_all(path, value, sizeof(value));
	if (rc >= 0) {
		static const char digits[] = "0123456789abcdef";
		for (long i = 0; i < rc; i++) {
			hex[i * 2] = digits[(u8)value[i] >> 4];
			hex[i * 2 + 1] = digits[(u8)value[i] & 15];
		}
		hex[rc * 2] = 0;
	}
	usb_begin("attribute"); adc5_field("name", name); adc5_signed("rc", rc);
	adc5_field("value_hex", rc > 0 ? hex : "-"); adc5_end();
	return rc > 0 && (equal(value, one) || (two && equal(value, two)));
}

static void observe_usb_reference(void)
{
	unsigned failures = 0, attempts = 0, partners = 0, cables = 0;
	unsigned long started = usb_now();
	int loads_ok = 1;
	usb_begin("configuration"); adc5_field("module_profile", CONSUMER_USB_MODULE_PROFILE);
	adc5_field("manifest_sha256", CONSUMER_USB_MANIFEST_SHA);
	adc5_field("plan_sha256", CONSUMER_USB_PLAN_SHA);
	adc5_integer("module_count", CONSUMER_USB_MODULE_COUNT); adc5_integer("provider_count", 8); adc5_end();
	for (unsigned i = 0; i < CONSUMER_USB_MODULE_COUNT; i++) {
		const struct usb_module_definition *module = &usb_modules[i];
		long *result = usb_module_results[i];
		result[0] = result[1] = result[2] = -125;
		if (loads_ok) {
			char path[ADC5_PATH_CAP];
			if (!adc5_path(path, "/lib/modules", module->filename)) result[0] = -7;
			else {
				long fd = open_path(path, O_RDONLY | ADC5_ARM64_O_CLOEXEC);
				result[0] = fd < 0 ? fd : 0;
				if (fd >= 0) {
					/* No force/ignore-vermagic/signature flags and no retry of a partial load. */
					result[1] = S3(273, fd, "", 0);
					result[2] = S1(57, fd);
				}
			}
		}
		loads_ok = loads_ok && !result[0] && !result[1] && !result[2];
		if (result[0] || result[1] || result[2]) failures++;
		usb_begin("module"); adc5_integer("index", i); adc5_field("name", module->name);
		adc5_field("filename", module->filename); adc5_field("sha256", module->sha256);
		adc5_signed("open_rc", result[0]); adc5_signed("load_rc", result[1]);
		adc5_signed("close_rc", result[2]); adc5_end();
	}
	/* Re-read each complete join per round. No accumulation of stale matches.
	 * The original process deadline still bounds async probe and every syscall.
	 */
	for (unsigned round = 0; round < 3000; round++) {
		int ready = 1;
		attempts++;
		for (unsigned i = 0; i < 8; i++) {
			usb_observed[i].rc = usb_find_provider(i);
			if (usb_observed[i].rc != 1) ready = 0;
		}
		usb_role.rc = usb_find_class("/sys/class/usb_role", usb_observed[1].path, 0, &usb_role);
		usb_typec.rc = usb_find_class("/sys/class/typec", usb_observed[5].path, 1, &usb_typec);
		if (usb_role.rc != 1 || usb_typec.rc != 1) ready = 0;
		if (ready || !loads_ok) break;
		delay();
	}
	for (unsigned i = 0; i < 8; i++) {
		struct usb_observed_provider *id = &usb_observed[i];
		usb_begin("provider"); adc5_integer("index", i); adc5_field("role", usb_providers[i].role);
		adc5_signed("rc", id->rc); adc5_end();
		usb_identity(usb_providers[i].role, "path", id->path);
		usb_identity(usb_providers[i].role, "node", id->node);
		usb_identity(usb_providers[i].role, "driver", id->driver);
		if (id->rc != 1) failures++;
	}
	struct usb_observed_class *classes[] = {&usb_role, &usb_typec};
	const char *class_names[] = {"role_switch", "typec_port"};
	for (unsigned i = 0; i < 2; i++) {
		usb_begin("class"); adc5_field("role", class_names[i]); adc5_signed("rc", classes[i]->rc); adc5_end();
		usb_identity(class_names[i], "path", classes[i]->path);
		usb_identity(class_names[i], "parent", classes[i]->parent);
		usb_identity(class_names[i], "entry", classes[i]->entry);
		if (classes[i]->rc != 1) failures++;
	}
	/* component_add/link creation can fail independently of device registration.
	 * Report absent optional links; present links must still name the right peer.
	 */
	char connector[ADC5_PATH_CAP], switch_link[ADC5_PATH_CAP];
	long first = usb_observe_link(usb_role.path, "connector", usb_typec.path, connector);
	long second = usb_observe_link(usb_typec.path, "usb-role-switch", usb_role.path, switch_link);
	usb_begin("link"); adc5_field("name", "connector"); adc5_signed("rc", first);
	adc5_field("value", connector); adc5_end();
	usb_begin("link"); adc5_field("name", "usb_role_switch"); adc5_signed("rc", second);
	adc5_field("value", switch_link); adc5_end();
	if (!((first == 1 && second == 1) || (first == -2 && second == -2))) failures++;
	if (!usb_attribute("data_role", "[host] device\n", "host [device]\n")) failures++;
	if (!usb_attribute("power_role", "[source] sink\n", "source [sink]\n")) failures++;
	if (!usb_attribute("orientation", "unknown\n", 0)) failures++;
	long scan = usb_typec.rc == 1 ? usb_partner_inventory(usb_typec.entry, &partners, &cables) : -125;
	usb_begin("unattached"); adc5_signed("scan_rc", scan);
	adc5_integer("partner_count", partners); adc5_integer("cable_count", cables); adc5_end();
	if (scan != 0 || partners || cables) failures++;
	unsigned long completed = usb_now();
	usb_begin("window"); adc5_integer("started_ns", started); adc5_integer("completed_ns", completed);
	adc5_integer("attempts", attempts); adc5_end();
	if (!started || completed < started) failures++;
	usb_begin("result"); adc5_integer("module_count", CONSUMER_USB_MODULE_COUNT);
	adc5_integer("providers", 8); adc5_integer("classes", 2);
	adc5_integer("failures", failures); adc5_end();
	/* A USB failure remains independent; continue UFS and all original domains. */
}
#endif



#if CONSUMER_NATIVE_QCE_BWMON
#ifndef CONSUMER_NATIVE_MODULE_ROWS
#error "Native QCE/BWMON requires an authenticated segmented load-plan header"
#endif
_Static_assert(CONSUMER_NATIVE_MODULE_COUNT >= 2 &&
	       CONSUMER_NATIVE_MODULE_COUNT + CONSUMER_USB_MODULE_COUNT <= 23,
	       "bounded same-cohort native closure");
struct native_module_definition { const char *name, *filename, *sha256; unsigned long dependencies; };

#if CONSUMER_NATIVE_VENUS
/* Same syscalls as the old MDSS loop; only the new opt-in shares this helper. */
static void native_attempt_module(const struct native_module_definition *module,
                                  unsigned long ready, long result[3])
{
    result[0] = result[1] = result[2] = -125;
    if ((ready & module->dependencies) == module->dependencies) {
        char path[ADC5_PATH_CAP];
        if (!adc5_path(path, "/lib/modules", module->filename)) result[0] = -7;
        else {
            long fd = open_path(path, O_RDONLY | ADC5_ARM64_O_CLOEXEC);
            result[0] = fd < 0 ? fd : 0;
            if (fd >= 0) {
                result[1] = S3(273, fd, "", 0);
                result[2] = S1(57, fd);
            }
        }
    }
}
#endif
static const struct native_module_definition native_modules[] = {CONSUMER_NATIVE_MODULE_ROWS};
_Static_assert(sizeof(native_modules) / sizeof(native_modules[0]) == CONSUMER_NATIVE_MODULE_COUNT,
	       "native header count");
struct native_provider_definition { const char *role, *driver, *node, *module; };
static const struct native_provider_definition native_providers[] = {
	{"bam", "/sys/bus/platform/drivers/bam-dma-engine",
	 "/sys/firmware/devicetree/base/soc@0/dma-controller@1dc4000", 0},
	{"qce", "/sys/bus/platform/drivers/qcrypto",
	 "/sys/firmware/devicetree/base/soc@0/crypto@1dfa000", "/sys/module/qcrypto"},
	{"llcc_bwmon", "/sys/bus/platform/drivers/qcom-bwmon",
	 "/sys/firmware/devicetree/base/soc@0/pmu@9091000", "/sys/module/icc_bwmon"},
	{"cpu_bwmon", "/sys/bus/platform/drivers/qcom-bwmon",
	 "/sys/firmware/devicetree/base/soc@0/pmu@90b6400", "/sys/module/icc_bwmon"},
};
struct native_observed_provider {
	long rc, owner_rc;
	char path[ADC5_PATH_CAP], node[ADC5_PATH_CAP], driver[ADC5_PATH_CAP], module[ADC5_PATH_CAP];
};
static struct native_observed_provider native_observed[4];
static long native_module_results[23][3];

static void native_begin(const char *kind)
{
	adc5_line_used = 0;
	adc5_append("TB371FC_NATIVE_QCE_BWMON_V1 record="); adc5_append(kind);
}

static void native_identity(const char *role, const char *key, const char *value)
{
	native_begin("identity"); adc5_field("role", role); adc5_field("key", key);
	adc5_field("value", value); adc5_end();
}

static long native_find_provider(unsigned index)
{
	const struct native_provider_definition *def = &native_providers[index];
	struct native_observed_provider *id = &native_observed[index];
	struct adc5_directory dir;
	char entry[128], raw[ADC5_PATH_CAP], path[ADC5_PATH_CAP], node[ADC5_PATH_CAP];
	char driver[ADC5_PATH_CAP], module[ADC5_PATH_CAP], state_path[ADC5_PATH_CAP], state[32];
	unsigned found = 0;
	id->owner_rc = -125;
	adc5_copy(id->path, sizeof(id->path), "unavailable");
	adc5_copy(id->node, sizeof(id->node), "unavailable");
	adc5_copy(id->driver, sizeof(id->driver), "unavailable");
	adc5_copy(id->module, sizeof(id->module), "unavailable");
	long rc = adc5_dir_open(&dir, def->driver);
	if (rc < 0) return rc == -2 ? 0 : rc;
	while ((rc = adc5_dir_next(&dir, entry, sizeof(entry))) > 0) {
		if (usb_control_entry(entry)) continue;
		rc = adc5_target(def->driver, entry, raw, path);
		if (rc < 0) break;
		rc = adc5_target(path, "of_node", raw, node);
		if (rc < 0) break;
		if (!equal(node, def->node)) continue;
		rc = adc5_target(path, "driver", raw, driver);
		if (rc < 0) break;
		if (!equal(driver, def->driver) || !adc5_prefix(path, "/sys/devices/platform/") || ++found != 1) {
			rc = -22; break;
		}
		adc5_copy(module, sizeof(module), "unavailable");
		id->owner_rc = adc5_target(driver, "module", raw, module);
		if (def->module) {
			if (id->owner_rc != 1 || !equal(module, def->module)) { rc = -22; break; }
			if (!adc5_path(state_path, module, "initstate") ||
			    adc5_read_all(state_path, state, sizeof(state)) != 5 || !equal(state, "live\n")) {
				id->owner_rc = -22; rc = -22; break;
			}
		} else {
			/* The retained config/modules.builtin independently require BAM built-in. */
			if (id->owner_rc != -2) { rc = -22; break; }
			adc5_copy(module, sizeof(module), "builtin");
		}
		if (!adc5_copy(id->path, sizeof(id->path), path) ||
		    !adc5_copy(id->node, sizeof(id->node), node) ||
		    !adc5_copy(id->driver, sizeof(id->driver), driver) ||
		    !adc5_copy(id->module, sizeof(id->module), module)) { rc = -7; break; }
	}
	long closed = S1(57, dir.fd);
	if (rc < 0) return rc;
	if (closed < 0) return closed;
	return found == 1 ? 1 : 0;
}

static void observe_native_qce_bwmon(void)
{
	unsigned long ready = 0, started = usb_now();
	unsigned attempts = 0;
	native_begin("configuration");
	adc5_field("manifest_sha256", CONSUMER_NATIVE_MANIFEST_SHA);
	adc5_field("plan_sha256", CONSUMER_NATIVE_PLAN_SHA);
	adc5_field("probe_sha256", CONSUMER_NATIVE_PROBE_SHA);
	adc5_integer("module_count", CONSUMER_NATIVE_MODULE_COUNT); adc5_end();
	for (unsigned i = 0; i < CONSUMER_USB_MODULE_COUNT; i++)
		if (!usb_module_results[i][0] && !usb_module_results[i][1] && !usb_module_results[i][2])
			ready |= 1UL << i;
	for (unsigned i = 0; i < CONSUMER_NATIVE_MODULE_COUNT; i++) {
		const struct native_module_definition *module = &native_modules[i];
		long *result = native_module_results[i];
		result[0] = result[1] = result[2] = -125;
		if ((ready & module->dependencies) == module->dependencies) {
			char path[ADC5_PATH_CAP];
			if (!adc5_path(path, "/lib/modules", module->filename)) result[0] = -7;
			else {
				long fd = open_path(path, O_RDONLY | ADC5_ARM64_O_CLOEXEC);
				result[0] = fd < 0 ? fd : 0;
				if (fd >= 0) {
					result[1] = S3(273, fd, "", 0);
					result[2] = S1(57, fd);
				}
			}
		}
		if (!result[0] && !result[1] && !result[2])
			ready |= 1UL << (CONSUMER_USB_MODULE_COUNT + i);
		native_begin("module"); adc5_integer("index", i); adc5_field("name", module->name);
		adc5_field("filename", module->filename); adc5_field("sha256", module->sha256);
		adc5_signed("open_rc", result[0]); adc5_signed("load_rc", result[1]);
		adc5_signed("close_rc", result[2]); adc5_end();
	}
	/* This poll observes complete joins each round. It injects no counters/IRQ/sync_state. */
	for (unsigned round = 0; round < 3000; round++) {
		int all = 1;
		attempts++;
		for (unsigned i = 0; i < 4; i++) {
			native_observed[i].rc = native_find_provider(i);
			if (native_observed[i].rc != 1) all = 0;
		}
		if (all) break;
		delay();
	}
	for (unsigned i = 0; i < 4; i++) {
		const struct native_provider_definition *def = &native_providers[i];
		struct native_observed_provider *id = &native_observed[i];
		native_begin("provider"); adc5_integer("index", i); adc5_field("role", def->role);
		adc5_signed("rc", id->rc); adc5_signed("owner_rc", id->owner_rc); adc5_end();
		native_identity(def->role, "path", id->path);
		native_identity(def->role, "node", id->node);
		native_identity(def->role, "driver", id->driver);
		native_identity(def->role, "module", id->module);
	}
	native_begin("window"); adc5_integer("started_ns", started);
	adc5_integer("completed_ns", usb_now()); adc5_integer("attempts", attempts); adc5_end();
	long pid = -125, waited = -125;
	u32 status = 0;
	unsigned waits = 0;
	if ((ready & CONSUMER_NATIVE_QCE_MASK) == CONSUMER_NATIVE_QCE_MASK &&
	    native_observed[0].rc == 1 && native_observed[1].rc == 1) {
		/* Independent executable in the original initramfs, no shell or host fallback. */
		pid = S5(220, 17, 0, 0, 0, 0);
		if (pid == 0) {
			char *args[] = {"/qce-native-hash-probe", 0};
			char *env[] = {0};
			long rc = S3(221, args[0], args, env);
			native_begin("exec_failure"); adc5_signed("pid", S1(172, 0));
			adc5_signed("rc", rc); adc5_end();
			S1(94, 127);
			for (;;) { }
		}
	}
	native_begin("spawn"); adc5_signed("pid", pid); adc5_end();
	if (pid > 1) {
		do {
			waits++;
			waited = S4(260, pid, &status, 0, 0);
		} while (waited == -4 && waits < 128);
	}
	if (waited <= 0) status = 0;
	native_begin("process"); adc5_integer("pid", pid > 1 ? (unsigned long)pid : 0);
	adc5_signed("wait_rc", waited); adc5_integer("status", status);
	adc5_integer("exited", waited > 0 && !(status & 127));
	adc5_integer("exit_code", waited > 0 ? (status >> 8) & 255 : 0);
	adc5_integer("signal", waited > 0 ? status & 127 : 0);
	adc5_integer("attempts", waits); adc5_end();
	native_begin("result"); adc5_integer("module_count", CONSUMER_NATIVE_MODULE_COUNT);
	adc5_integer("providers", 4); adc5_end();
	/* No failure here promotes or suppresses the original CPU/L3 and other domains. */
}
#endif


#if CONSUMER_NATIVE_MDSS
#ifndef CONSUMER_MDSS_MODULE_ROWS
#error "Native MDSS requires the authenticated same-build MSM28 append header"
#endif
_Static_assert(CONSUMER_MDSS_MODULE_COUNT >= 1 &&
               CONSUMER_MDSS_MODULE_COUNT + CONSUMER_NATIVE_MODULE_COUNT + CONSUMER_USB_MODULE_COUNT <= 28,
               "bounded same-cohort MDSS append");
static const struct native_module_definition mdss_modules[] = {CONSUMER_MDSS_MODULE_ROWS};
_Static_assert(sizeof(mdss_modules) / sizeof(mdss_modules[0]) == CONSUMER_MDSS_MODULE_COUNT,
               "MDSS header count");
static const struct native_provider_definition mdss_providers[] = {
    {"rpmhpd", "/sys/bus/platform/drivers/qcom-rpmhpd",
     "/sys/firmware/devicetree/base/soc@0/rsc@18200000/power-controller", 0},
    {"dispcc", "/sys/bus/platform/drivers/disp_cc-sm8250",
     "/sys/firmware/devicetree/base/soc@0/clock-controller@af00000", 0},
    {"mdss", "/sys/bus/platform/drivers/msm-mdss",
     "/sys/firmware/devicetree/base/soc@0/display-subsystem@ae00000", "/sys/module/msm"},
};
static struct native_observed_provider mdss_observed[3];
static long mdss_module_results[28][3];
struct mdss_power_state {
    long control_rc, status_rc;
    char control[16], status[16];
};
struct mdss_power_write {
    long attempted, open_rc, write_rc, close_rc;
};
static struct mdss_power_state mdss_power_states[3];
static struct mdss_power_write mdss_power_writes[2];

static void mdss_begin(const char *kind)
{
    adc5_line_used = 0;
    adc5_append("TB371FC_NATIVE_MDSS_V1 record="); adc5_append(kind);
}

static void mdss_identity(const char *role, const char *key, const char *value)
{
    mdss_begin("identity"); adc5_field("role", role); adc5_field("key", key);
    adc5_field("value", value); adc5_end();
}

static long mdss_find_provider(unsigned index)
{
    const struct native_provider_definition *def = &mdss_providers[index];
    struct native_observed_provider *id = &mdss_observed[index];
    struct adc5_directory dir;
    char entry[128], raw[ADC5_PATH_CAP], path[ADC5_PATH_CAP], node[ADC5_PATH_CAP];
    char driver[ADC5_PATH_CAP], module[ADC5_PATH_CAP], state_path[ADC5_PATH_CAP], state[32];
    unsigned found = 0;
    id->owner_rc = -125;
    adc5_copy(id->path, sizeof(id->path), "unavailable");
    adc5_copy(id->node, sizeof(id->node), "unavailable");
    adc5_copy(id->driver, sizeof(id->driver), "unavailable");
    adc5_copy(id->module, sizeof(id->module), "unavailable");
    long rc = adc5_dir_open(&dir, def->driver);
    if (rc < 0) return rc == -2 ? 0 : rc;
    while ((rc = adc5_dir_next(&dir, entry, sizeof(entry))) > 0) {
        if (usb_control_entry(entry)) continue;
        rc = adc5_target(def->driver, entry, raw, path);
        if (rc < 0) break;
        rc = adc5_target(path, "of_node", raw, node);
        if (rc < 0) break;
        if (!equal(node, def->node)) continue;
        rc = adc5_target(path, "driver", raw, driver);
        if (rc < 0) break;
        if (!equal(driver, def->driver) || !adc5_prefix(path, "/sys/devices/platform/") || ++found != 1) {
            rc = -22; break;
        }
        adc5_copy(module, sizeof(module), "unavailable");
        id->owner_rc = adc5_target(driver, "module", raw, module);
        if (def->module) {
            if (id->owner_rc != 1 || !equal(module, def->module)) { rc = -22; break; }
            if (!adc5_path(state_path, module, "initstate") ||
                adc5_read_all(state_path, state, sizeof(state)) != 5 || !equal(state, "live\n")) {
                id->owner_rc = -22; rc = -22; break;
            }
        } else {
            /* Actual config/modules.builtin independently require both providers built-in. */
            if (id->owner_rc != -2) { rc = -22; break; }
            adc5_copy(module, sizeof(module), "builtin");
        }
        if (!adc5_copy(id->path, sizeof(id->path), path) ||
            !adc5_copy(id->node, sizeof(id->node), node) ||
            !adc5_copy(id->driver, sizeof(id->driver), driver) ||
            !adc5_copy(id->module, sizeof(id->module), module)) { rc = -7; break; }
    }
    long closed = S1(57, dir.fd);
    if (rc < 0) return rc;
    if (closed < 0) return closed;
    return found == 1 ? 1 : 0;
}

static void mdss_read_power(struct mdss_power_state *out)
{
    char path[ADC5_PATH_CAP], raw[64];
    if (!adc5_path(path, mdss_observed[2].path, "power/control")) out->control_rc = -7;
    else out->control_rc = adc5_read_all(path, raw, sizeof(raw));
    if (out->control_rc >= 0) {
        const char *value = "invalid";
        if (out->control_rc == 3 && equal(raw, "on\n")) value = "on";
        if (out->control_rc == 5 && equal(raw, "auto\n")) value = "auto";
        adc5_copy(out->control, sizeof(out->control), value);
    }
    if (!adc5_path(path, mdss_observed[2].path, "power/runtime_status")) out->status_rc = -7;
    else out->status_rc = adc5_read_all(path, raw, sizeof(raw));
    if (out->status_rc >= 0) {
        const char *value = "invalid";
        if (out->status_rc == 7 && equal(raw, "active\n")) value = "active";
        if (out->status_rc == 10 && equal(raw, "suspended\n")) value = "suspended";
        if (out->status_rc == 11 && equal(raw, "suspending\n")) value = "suspending";
        if (out->status_rc == 9 && equal(raw, "resuming\n")) value = "resuming";
        if (out->status_rc == 6 && equal(raw, "error\n")) value = "error";
        if (out->status_rc == 12 && equal(raw, "unsupported\n")) value = "unsupported";
        adc5_copy(out->status, sizeof(out->status), value);
    }
}

static void mdss_emit_power_read(const char *phase, const struct mdss_power_state *out)
{
    mdss_begin("power_read"); adc5_field("phase", phase);
    adc5_signed("control_rc", out->control_rc); adc5_signed("status_rc", out->status_rc);
    adc5_field("control", out->control); adc5_field("status", out->status); adc5_end();
}

static void mdss_write_power(const char *value, struct mdss_power_write *out)
{
    char path[ADC5_PATH_CAP];
    const char *raw = equal(value, "auto") ? "auto\n" : "on\n";
    out->attempted = 1;
    if (!adc5_path(path, mdss_observed[2].path, "power/control")) out->open_rc = -7;
    else {
        long fd = open_path(path, O_WRONLY | ADC5_ARM64_O_CLOEXEC);
        out->open_rc = fd < 0 ? fd : 0;
        if (fd >= 0) {
            /* One complete standard sysfs write, never a private driver callback. */
            out->write_rc = S3(64, fd, raw, length(raw));
            out->close_rc = S1(57, fd);
        }
    }
}

static void mdss_emit_power_write(const char *phase, const char *target, const struct mdss_power_write *out)
{
    mdss_begin("power_write"); adc5_field("phase", phase); adc5_signed("attempted", out->attempted);
    adc5_field("target", target); adc5_signed("open_rc", out->open_rc);
    adc5_signed("write_rc", out->write_rc); adc5_signed("close_rc", out->close_rc); adc5_end();
}

static void observe_native_mdss(void)
{
    unsigned long ready = 0, started = usb_now();
    unsigned attempts = 0;
    mdss_begin("configuration");
    adc5_field("manifest_sha256", CONSUMER_MDSS_MANIFEST_SHA);
    adc5_field("plan_sha256", CONSUMER_MDSS_PLAN_SHA);
    adc5_field("root_plan_sha256", CONSUMER_MDSS_ROOT_PLAN_SHA);
    adc5_integer("module_count", CONSUMER_MDSS_MODULE_COUNT);
    adc5_integer("authored_boot_handoff", 1); adc5_end();
    for (unsigned i = 0; i < CONSUMER_USB_MODULE_COUNT; i++)
        if (!usb_module_results[i][0] && !usb_module_results[i][1] && !usb_module_results[i][2])
            ready |= 1UL << i;
    for (unsigned i = 0; i < CONSUMER_NATIVE_MODULE_COUNT; i++)
        if (!native_module_results[i][0] && !native_module_results[i][1] && !native_module_results[i][2])
            ready |= 1UL << (CONSUMER_USB_MODULE_COUNT + i);
    for (unsigned i = 0; i < CONSUMER_MDSS_MODULE_COUNT; i++) {
        const struct native_module_definition *module = &mdss_modules[i];
        long *result = mdss_module_results[i];
#if CONSUMER_NATIVE_VENUS
        native_attempt_module(module, ready, result);
#else
        result[0] = result[1] = result[2] = -125;
        if ((ready & module->dependencies) == module->dependencies) {
            char path[ADC5_PATH_CAP];
            if (!adc5_path(path, "/lib/modules", module->filename)) result[0] = -7;
            else {
                long fd = open_path(path, O_RDONLY | ADC5_ARM64_O_CLOEXEC);
                result[0] = fd < 0 ? fd : 0;
                if (fd >= 0) {
                    result[1] = S3(273, fd, "", 0);
                    result[2] = S1(57, fd);
                }
            }
        }
#endif
        if (!result[0] && !result[1] && !result[2])
            ready |= 1UL << (CONSUMER_USB_MODULE_COUNT + CONSUMER_NATIVE_MODULE_COUNT + i);
        mdss_begin("module"); adc5_integer("index", i); adc5_field("name", module->name);
        adc5_field("filename", module->filename); adc5_field("sha256", module->sha256);
        adc5_signed("open_rc", result[0]); adc5_signed("load_rc", result[1]);
        adc5_signed("close_rc", result[2]); adc5_end();
    }
    for (unsigned round = 0; round < 3000; round++) {
        int all = 1;
        attempts++;
        for (unsigned i = 0; i < 3; i++) {
            mdss_observed[i].rc = mdss_find_provider(i);
            if (mdss_observed[i].rc != 1) all = 0;
        }
        if (all) break;
        delay();
    }
    for (unsigned i = 0; i < 3; i++) {
        const struct native_provider_definition *def = &mdss_providers[i];
        const struct native_observed_provider *id = &mdss_observed[i];
        mdss_begin("provider"); adc5_integer("index", i); adc5_field("role", def->role);
        adc5_signed("rc", id->rc); adc5_signed("owner_rc", id->owner_rc); adc5_end();
        mdss_identity(def->role, "path", id->path);
        mdss_identity(def->role, "node", id->node);
        mdss_identity(def->role, "driver", id->driver);
        mdss_identity(def->role, "module", id->module);
    }
    mdss_begin("window"); adc5_integer("started_ns", started);
    adc5_integer("completed_ns", usb_now()); adc5_integer("attempts", attempts); adc5_end();
    for (unsigned i = 0; i < 3; i++) {
        mdss_power_states[i].control_rc = mdss_power_states[i].status_rc = -125;
        adc5_copy(mdss_power_states[i].control, sizeof(mdss_power_states[i].control), "unavailable");
        adc5_copy(mdss_power_states[i].status, sizeof(mdss_power_states[i].status), "unavailable");
    }
    for (unsigned i = 0; i < 2; i++) {
        mdss_power_writes[i].attempted = 0;
        mdss_power_writes[i].open_rc = mdss_power_writes[i].write_rc = mdss_power_writes[i].close_rc = -125;
    }
    int eligible = (ready & CONSUMER_MDSS_REQUIRED_MASK) == CONSUMER_MDSS_REQUIRED_MASK &&
                   mdss_observed[0].rc == 1 && mdss_observed[1].rc == 1 && mdss_observed[2].rc == 1;
    if (eligible) mdss_read_power(&mdss_power_states[0]);
    mdss_emit_power_read("before", &mdss_power_states[0]);
    const char *original = mdss_power_states[0].control;
    int readable = equal(original, "auto") || equal(original, "on");
    if (eligible && readable) mdss_write_power("on", &mdss_power_writes[0]);
    mdss_emit_power_write("request", "on", &mdss_power_writes[0]);
    if (eligible && readable) mdss_read_power(&mdss_power_states[1]);
    mdss_emit_power_read("requested", &mdss_power_states[1]);
    /*
     * Restore even after open/write/close failure: a short or failed syscall is
     * not evidence that no control state changed. No "auto" implies suspended.
     * A synchronous kernel PM call can block; the unchanged outer 600s governs.
     */
    if (eligible && readable) mdss_write_power(original, &mdss_power_writes[1]);
    mdss_emit_power_write("restore", readable ? original : "unavailable", &mdss_power_writes[1]);
    if (eligible && readable) mdss_read_power(&mdss_power_states[2]);
    mdss_emit_power_read("restored", &mdss_power_states[2]);
    mdss_begin("result"); adc5_integer("module_count", CONSUMER_MDSS_MODULE_COUNT);
    adc5_integer("providers", 3); adc5_end();
    /* Preserve all child-driver diagnostics and the original strict CPU/L3 path. */
}
#endif


/* L3 memory snapshot transport: compiled only for the explicit extraction input. */
#if CONSUMER_L3_ICC_MEMORY_EXTRACT
#define L3_MEMORY_FILE_BYTES (72U * 1024U + 95U)
#define L3_MEMORY_CHUNK_BYTES 384U
#define L3_MEMORY_MAX_CHUNKS 193U
#define L3_MEMORY_MS_RDONLY 1
static char l3_memory_snapshot[L3_MEMORY_FILE_BYTES + 1U];
_Static_assert((L3_MEMORY_FILE_BYTES + L3_MEMORY_CHUNK_BYTES - 1U) /
               L3_MEMORY_CHUNK_BYTES == L3_MEMORY_MAX_CHUNKS, "finite memory chunks");
_Static_assert(2U * L3_MEMORY_CHUNK_BYTES + 79U <= 960U, "atomic hex record bound");

static void l3_memory_begin(const char *record)
{
	adc5_line_used = 0;
	adc5_append("TB371FC_L3_ICC_MEMORY_HEX_V1 record=");
	adc5_append(record);
}

static int l3_memory_emit(void)
{
	adc5_append("\n");
	return protocol_record_write(adc5_line, adc5_line_used);
}

static void l3_memory_error(const char *stage, long rc)
{
	l3_memory_begin("error");
	adc5_field("stage", stage);
	adc5_signed("rc", rc);
	/* A failed record write is never retried as a tail or a new success record. */
	(void)l3_memory_emit();
}

/* Snapshot-only OPEN retry; successful reads keep this one immutable open. */
static long l3_memory_read_snapshot(const char *path, char *buf, usize cap)
{
	long fd = -11;
	for (unsigned attempt = 0; attempt < 8U; attempt++) {
		fd = open_path(path, O_RDONLY);
		if (fd >= 0) break;
		if (fd != -11 || attempt == 7U) return fd;
		/* At most seven sleeps; neither open nor sleep has a per-call deadline. */
		struct timespec pause = {0, 1000000};
		long slept = S2(101, &pause, 0);
		if (slept != 0) return slept < 0 ? slept : -22;
	}
	usize used = 0;
	long result = -7;
	for (unsigned calls = 0; calls < 256; calls++) {
		char extra;
		usize room = cap - 1 - used;
		long n = S3(63, fd, room ? buf + used : &extra, room ? room : 1);
		if (n == -4) continue;
		if (n < 0) { result = n; break; }
		if (!n) { buf[used] = 0; result = (long)used; break; }
		if (!room || (usize)n > room) break;
		used += (usize)n;
	}
	long closed = S1(57, fd);
	return result >= 0 && closed < 0 ? closed : result;
}

static void extract_l3_memory_snapshot(void)
{
	static const char digits[] = "0123456789abcdef";
	long rc = S5(40, "debugfs", "/sys/kernel/debug", "debugfs", L3_MEMORY_MS_RDONLY, 0);
	if (rc != 0) {
		l3_memory_error("mount", rc);
		return;
	}
	/* Bounded OPEN retries only; one successful open is read and closed before output. */
	long bytes = l3_memory_read_snapshot("/sys/kernel/debug/interconnect/tb371fc_l3_memory_snapshot",
					    l3_memory_snapshot, sizeof(l3_memory_snapshot));
	if (bytes < 0) {
		l3_memory_error("read_all", bytes);
		return;
	}
	if (!bytes) {
		l3_memory_error("empty", 0);
		return;
	}
	usize total = (usize)bytes;
	usize chunks = (total + L3_MEMORY_CHUNK_BYTES - 1U) / L3_MEMORY_CHUNK_BYTES;
	l3_memory_begin("begin");
	adc5_integer("bytes", total);
	adc5_integer("chunks", chunks);
	adc5_integer("chunk_bytes", L3_MEMORY_CHUNK_BYTES);
	if (!l3_memory_emit()) return;
	for (usize seq = 0, offset = 0; offset < total; seq++) {
		usize count = total - offset;
		if (count > L3_MEMORY_CHUNK_BYTES) count = L3_MEMORY_CHUNK_BYTES;
		l3_memory_begin("chunk");
		adc5_integer("seq", seq);
		adc5_integer("offset", offset);
		adc5_integer("bytes", count);
		adc5_append(" data=");
		for (usize i = 0; i < count; i++) {
			u8 value = (u8)l3_memory_snapshot[offset + i];
			char hex[3] = {digits[value >> 4], digits[value & 15U], 0};
			adc5_append(hex);
		}
		if (!l3_memory_emit()) return;
		offset += count;
	}
	l3_memory_begin("end");
	adc5_integer("bytes", total);
	adc5_integer("chunks", chunks);
	(void)l3_memory_emit();
}


/*
 * Post-extraction, read-only census of the fixed full-DT provider set.
 * Linux 85d82e0d7c2dfd3e75d34f35b7ebbf41f45c9c4e:
 * drivers/base/{core,dd}.c and Documentation/ABI/testing/sysfs-class-devlink.
 * A driver symlink can exist during probe; state_synced is set before a queued
 * callback is flushed. Neither observation proves callback execution or the
 * interconnect core's distinct global synced_state. VIDEOCC/Venus do not have
 * sync_state callbacks. Missing attributes remain missing, not zero.
 *
 * All reads finish before this marker is emitted. The two device observations
 * bracket this census's link reads, not the earlier snapshot capture. Sysfs
 * reads are not atomic together, and device-lock waits have no local deadline;
 * the existing outer 600s run boundary still applies. No sysfs writes occur.
 */
#define L3_CENSUS_TARGETS 14U
#define L3_CENSUS_LINKS 128U
#define L3_CENSUS_SAMPLES 16U
#define L3_CENSUS_ATTR_CAP 32U
#define L3_CENSUS_UNREAD (-125L)
#define L3_CENSUS_RECORDS (3U + 7U * L3_CENSUS_TARGETS + 4U * L3_CENSUS_SAMPLES)
#define L3_CENSUS_OUTPUT_BYTES (128U * 1024U)
#define L3_CENSUS_OF_ROOT "/sys/firmware/devicetree/base"
#define L3_CENSUS_DEVLINK_ROOT "/sys/devices/virtual/devlink/"

struct l3_census_target {
	const char *of_node, *driver;
	unsigned supplier_links;
};
static const struct l3_census_target l3_census_targets[L3_CENSUS_TARGETS] = {
	{ L3_CENSUS_OF_ROOT "/interconnect-qup-virt", "qnoc-sm8250", 0 },
	{ L3_CENSUS_OF_ROOT "/soc@0/interconnect@1500000", "qnoc-sm8250", 0 },
	{ L3_CENSUS_OF_ROOT "/soc@0/interconnect@1620000", "qnoc-sm8250", 0 },
	{ L3_CENSUS_OF_ROOT "/soc@0/interconnect@163d000", "qnoc-sm8250", 0 },
	{ L3_CENSUS_OF_ROOT "/soc@0/interconnect@16e0000", "qnoc-sm8250", 0 },
	{ L3_CENSUS_OF_ROOT "/soc@0/interconnect@1700000", "qnoc-sm8250", 0 },
	{ L3_CENSUS_OF_ROOT "/soc@0/interconnect@1733000", "qnoc-sm8250", 0 },
	{ L3_CENSUS_OF_ROOT "/soc@0/interconnect@1740000", "qnoc-sm8250", 0 },
	{ L3_CENSUS_OF_ROOT "/soc@0/interconnect@90c0000", "qnoc-sm8250", 0 },
	{ L3_CENSUS_OF_ROOT "/soc@0/interconnect@9100000", "qnoc-sm8250", 0 },
	{ L3_CENSUS_OF_ROOT "/soc@0/interconnect@9990000", "qnoc-sm8250", 0 },
	{ L3_CENSUS_OF_ROOT "/soc@0/interconnect@18590000", "osm-l3", 0 },
	{ L3_CENSUS_OF_ROOT "/soc@0/video-codec@aa00000", "qcom-venus", 1 },
	{ L3_CENSUS_OF_ROOT "/soc@0/clock-controller@abf0000", "sm8250-videocc", 1 },
};
/*
 * An unattempted read has rc=-125/value=-1. An attempted attribute preserves
 * adc5_read_all's rc; value=-1 means unavailable or not an exact listed token.
 * Directory open_rc=0 means opened (not descriptor zero); read_rc/close_rc are
 * the actual helper/syscall results. EOF does not make a global atomic census.
 */
struct l3_census_attr { long rc, value; };
struct l3_census_scan {
	long open_rc, read_rc, close_rc;
	unsigned entries, references, errors, eof;
};
struct l3_census_node {
	char path[ADC5_PATH_CAP], of_node[2][ADC5_PATH_CAP], driver[2][ADC5_PATH_CAP];
	long of_rc[2], driver_rc[2];
	struct l3_census_attr state[2], waiting[2];
	struct l3_census_scan links;
	unsigned matches;
};
struct l3_census_link {
	char path[ADC5_PATH_CAP], supplier[ADC5_PATH_CAP], consumer[ADC5_PATH_CAP];
	long supplier_rc, consumer_rc;
	struct l3_census_attr status, sync_only, runtime_pm, auto_remove;
	unsigned origin_supplier_mask, origin_consumer_mask, relation_errors;
};
static struct l3_census_node l3_census_nodes[L3_CENSUS_TARGETS];
static struct l3_census_link l3_census_links[L3_CENSUS_LINKS];
static struct l3_census_scan l3_census_platform;
static unsigned l3_census_link_count, l3_census_limit_hit, l3_census_records;
static usize l3_census_output_bytes;
_Static_assert(sizeof(l3_census_nodes) + sizeof(l3_census_links) < 384U * 1024U,
	       "finite census storage, no allocation");
_Static_assert(ADC5_PATH_CAP + 160U <= 960U, "single census identity record");
_Static_assert(L3_CENSUS_TARGETS <= 32U && L3_CENSUS_SAMPLES == 16U,
	       "target masks and first-eight/last-eight samples");
_Static_assert(L3_CENSUS_RECORDS == 165U, "census record budget");

static void l3_census_scan_init(struct l3_census_scan *s)
{
	s->open_rc = s->read_rc = s->close_rc = L3_CENSUS_UNREAD;
	s->entries = s->references = s->errors = s->eof = 0;
}

static long l3_census_target_path(const char *dir, const char *leaf, char *out)
{
	char raw[ADC5_PATH_CAP];
	long rc = adc5_target(dir, leaf, raw, out);
	if (rc != 1) (void)adc5_copy(out, ADC5_PATH_CAP, "unavailable");
	return rc;
}

/*
 * Local output codes, not kernel enum values: binary 0/1; status in array
 * order 0..6; auto_remove never=0/consumer-unbind=1/supplier-unbind=2.
 * A "not tracked" link is deliberately counted as nonactive but is not a
 * sync blocker. No managed flag is inferred. Tokens include exactly one LF.
 */
static const char *l3_census_binary_values[] = { "0\n", "1\n" };
static const char *l3_census_status_values[] = {
	"not tracked\n", "dormant\n", "available\n", "consumer probing\n",
	"active\n", "supplier unbinding\n", "unknown\n",
};
static const char *l3_census_remove_values[] = {
	"never\n", "consumer unbind\n", "supplier unbind\n",
};

static void l3_census_read_attr(const char *dir, const char *leaf,
				const char *const *values, unsigned count,
				struct l3_census_attr *a)
{
	char path[ADC5_PATH_CAP], text[L3_CENSUS_ATTR_CAP];
	a->value = -1;
	a->rc = -7;
	if (!adc5_path(path, dir, leaf)) return;
	a->rc = adc5_read_all(path, text, sizeof(text));
	if (a->rc < 0) return;
	/* rc is the actual read_all result, including its close-error behavior. */
	for (unsigned i = 0; i < count; i++)
		if ((usize)a->rc == length(values[i]) && equal(text, values[i])) {
			a->value = (long)i;
			return;
		}
}

/*
 * Discovery consumes bounded Linux path bytes, not output tokens. These helpers
 * do not change the shared ADC5 callers or the later link-collection grammar.
 * A matched path still has to fit its existing output grammar before commit.
 */
static int l3_census_discovery_name(const char *name)
{
	if (equal(name, ".") || equal(name, "..")) return 0;
	if (!*name) return -1;
	for (const char *p = name; *p; p++) if (*p == '/') return -1;
	return 1;
}

static long l3_census_discovery_target(const char *dir, const char *leaf, char *out)
{
	char path[ADC5_PATH_CAP], raw[ADC5_PATH_CAP];
	if (!adc5_path(path, dir, leaf)) return -7;
	long n = -4;
	for (unsigned calls = 0; calls < 64; calls++) {
		n = S4(78, AT_FDCWD, path, raw, sizeof(raw));
		if (n != -4) break;
	}
	if (n <= 0) return n < 0 ? n : -22;
	if ((usize)n >= sizeof(raw)) return -7;
	for (long i = 0; i < n; i++) if (!raw[i]) return -22;
	raw[n] = 0;
	const char *parts[2] = {raw[0] == '/' ? "/" : dir, raw};
	usize used = 1;
	out[0] = '/'; out[1] = 0;
	for (unsigned part = 0; part < 2; part++) {
		const char *p = parts[part];
		if (part == 0 && *p != '/') return -22;
		while (*p) {
			while (*p == '/') p++;
			const char *first = p;
			while (*p && *p != '/') p++;
			usize size = (usize)(p - first);
			if (!size || (size == 1 && first[0] == '.')) continue;
			if (size == 2 && first[0] == '.' && first[1] == '.') {
				if (used == 1) return -22;
				while (used > 1 && out[used - 1] != '/') used--;
				if (used > 1) used--;
			} else {
				if (used + size + 2 > ADC5_PATH_CAP) return -22;
				if (used > 1) out[used++] = '/';
				for (usize i = 0; i < size; i++) out[used++] = first[i];
			}
			out[used] = 0;
		}
	}
	return 1;
}

static int l3_census_discovery_output_path(const char *path, int native_venus)
{
	for (const char *p = path; *p; p++) {
		u8 c = (u8)*p;
		if (c <= 32 || c >= 127 || c == '=') return 0;
		if (native_venus && !((c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z') ||
		    (c >= '0' && c <= '9') || c == '_' || c == '+' || c == '.' ||
		    c == ',' || c == '@' || c == ':' || c == '/' || c == '-')) return 0;
	}
	return 1;
}

static int l3_census_entry_name(const char *name)
{
	if (equal(name, ".") || equal(name, "..")) return 0;
	for (const char *p = name; *p; p++)
		if ((u8)*p <= 32 || (u8)*p >= 127 || *p == '=' || *p == '/') return -1;
	return 1;
}

static void l3_census_initialize(void)
{
	l3_census_link_count = l3_census_limit_hit = l3_census_records = 0;
	l3_census_output_bytes = 0;
	l3_census_scan_init(&l3_census_platform);
	for (unsigned i = 0; i < L3_CENSUS_TARGETS; i++) {
		struct l3_census_node *n = &l3_census_nodes[i];
		n->matches = 0;
		(void)adc5_copy(n->path, sizeof(n->path), "unavailable");
		l3_census_scan_init(&n->links);
		for (unsigned phase = 0; phase < 2; phase++) {
			(void)adc5_copy(n->of_node[phase], ADC5_PATH_CAP, "unavailable");
			(void)adc5_copy(n->driver[phase], ADC5_PATH_CAP, "unavailable");
			n->of_rc[phase] = n->driver_rc[phase] = L3_CENSUS_UNREAD;
			n->state[phase].rc = n->waiting[phase].rc = L3_CENSUS_UNREAD;
			n->state[phase].value = n->waiting[phase].value = -1;
		}
	}
}

static void l3_census_discover(void)
{
	static const char root[] = "/sys/bus/platform/devices";
	struct adc5_directory dir;
	char name[256], path[ADC5_PATH_CAP], of_node[ADC5_PATH_CAP];
	long rc = adc5_dir_open(&dir, root);
	l3_census_platform.open_rc = rc < 0 ? rc : 0;
	if (rc < 0) return;
	while ((rc = adc5_dir_next(&dir, name, sizeof(name))) > 0) {
		int valid = l3_census_discovery_name(name);
		if (!valid) continue;
		l3_census_platform.entries++;
		if (valid < 0) { l3_census_platform.errors++; continue; }
		long target = l3_census_discovery_target(root, name, path);
		if (target != 1 || !adc5_prefix(path, "/sys/devices/")) {
			l3_census_platform.errors++;
			continue;
		}
		target = l3_census_discovery_target(path, "of_node", of_node);
		if (target == -2) continue; /* Non-OF platform entries are not targets. */
		if (target != 1) { l3_census_platform.errors++; continue; }
		for (unsigned i = 0; i < L3_CENSUS_TARGETS; i++)
			if (equal(of_node, l3_census_targets[i].of_node)) {
				if (!l3_census_discovery_output_path(path, 0)) {
					/* This is an incomplete prefix, never a skipped matching device. */
					l3_census_platform.errors++;
					rc = -22;
					goto finished;
				}
				struct l3_census_node *n = &l3_census_nodes[i];
				n->matches++;
				if (n->matches == 1)
					(void)adc5_copy(n->path, sizeof(n->path), path);
			}
	}
finished:
	l3_census_platform.read_rc = rc;
	l3_census_platform.eof = rc == 0;
	l3_census_platform.close_rc = S1(57, dir.fd);
}

static void l3_census_observe_node(unsigned index, unsigned phase)
{
	struct l3_census_node *n = &l3_census_nodes[index];
	/* Zero matches and ambiguous matches are both left unobserved. */
	if (n->matches != 1) return;
	n->of_rc[phase] = l3_census_target_path(n->path, "of_node", n->of_node[phase]);
	n->driver_rc[phase] = l3_census_target_path(n->path, "driver", n->driver[phase]);
	l3_census_read_attr(n->path, "state_synced", l3_census_binary_values, 2,
			   &n->state[phase]);
	l3_census_read_attr(n->path, "waiting_for_supplier", l3_census_binary_values, 2,
			   &n->waiting[phase]);
}

static void l3_census_observe_link(struct l3_census_link *link, const char *path)
{
	(void)adc5_copy(link->path, sizeof(link->path), path);
	link->origin_supplier_mask = link->origin_consumer_mask = link->relation_errors = 0;
	link->supplier_rc = l3_census_target_path(path, "supplier", link->supplier);
	link->consumer_rc = l3_census_target_path(path, "consumer", link->consumer);
	l3_census_read_attr(path, "status", l3_census_status_values, 7, &link->status);
	l3_census_read_attr(path, "sync_state_only", l3_census_binary_values, 2,
			   &link->sync_only);
	l3_census_read_attr(path, "runtime_pm", l3_census_binary_values, 2,
			   &link->runtime_pm);
	l3_census_read_attr(path, "auto_remove_on", l3_census_remove_values, 3,
			   &link->auto_remove);
}

static void l3_census_collect_links(unsigned index)
{
	struct l3_census_node *n = &l3_census_nodes[index];
	if (n->matches != 1 || n->of_rc[0] != 1 ||
	    !equal(n->of_node[0], l3_census_targets[index].of_node) ||
	    l3_census_limit_hit) return;
	struct adc5_directory dir;
	char name[256], path[ADC5_PATH_CAP];
	long rc = adc5_dir_open(&dir, n->path);
	n->links.open_rc = rc < 0 ? rc : 0;
	if (rc < 0) return;
	while ((rc = adc5_dir_next(&dir, name, sizeof(name))) > 0) {
		int valid = l3_census_entry_name(name);
		if (!valid) continue;
		n->links.entries++;
		if (valid < 0) { n->links.errors++; continue; }
		int supplier = adc5_prefix(name, "consumer:");
		int consumer = l3_census_targets[index].supplier_links &&
			       adc5_prefix(name, "supplier:");
		if (!supplier && !consumer) continue;
		n->links.references++;
		long target = l3_census_target_path(n->path, name, path);
		if (target != 1 || !adc5_prefix(path, L3_CENSUS_DEVLINK_ROOT)) {
			n->links.errors++;
			continue;
		}
		unsigned found = 0;
		while (found < l3_census_link_count &&
		       !equal(path, l3_census_links[found].path)) found++;
		if (found == l3_census_link_count) {
			if (l3_census_link_count == L3_CENSUS_LINKS) {
				/* A 129th unique link, not merely 128 stored links. */
				l3_census_limit_hit = 1;
				break;
			}
			l3_census_observe_link(&l3_census_links[found], path);
			l3_census_link_count++;
		}
		struct l3_census_link *link = &l3_census_links[found];
		/* Each unique link is read once; duplicate references add origin bits. */
		if (supplier) link->origin_supplier_mask |= 1U << index;
		if (consumer) link->origin_consumer_mask |= 1U << index;
		if ((supplier && (link->supplier_rc != 1 || !equal(link->supplier, n->path))) ||
		    (consumer && (link->consumer_rc != 1 || !equal(link->consumer, n->path)))) {
			link->relation_errors++;
			n->links.errors++;
		}
	}
	n->links.read_rc = rc;
	n->links.eof = rc == 0;
	n->links.close_rc = S1(57, dir.fd);
}

static int l3_census_expected_driver(unsigned index, unsigned phase)
{
	char path[ADC5_PATH_CAP];
	return l3_census_nodes[index].driver_rc[phase] == 1 &&
	       adc5_path(path, "/sys/bus/platform/drivers", l3_census_targets[index].driver) &&
	       equal(l3_census_nodes[index].driver[phase], path);
}

static void l3_census_begin(const char *record)
{
	adc5_line_used = 0;
	adc5_append("TB371FC_L3_ICC_CENSUS_V1 record=");
	adc5_append(record);
}

static int l3_census_emit(void)
{
	adc5_append("\n");
	if (l3_census_records >= L3_CENSUS_RECORDS ||
	    adc5_line_used > L3_CENSUS_OUTPUT_BYTES - l3_census_output_bytes) return 0;
	if (!protocol_record_write(adc5_line, adc5_line_used)) return 0;
	l3_census_records++;
	l3_census_output_bytes += adc5_line_used;
	return 1;
}

static int l3_census_identity(const char *record, unsigned index,
			      const char *kind, long rc, const char *path)
{
	l3_census_begin(record);
	adc5_integer("index", index); adc5_field("kind", kind);
	adc5_signed("rc", rc); adc5_field("path", path);
	return l3_census_emit();
}

static int l3_census_emit_node(unsigned index)
{
	const struct l3_census_node *n = &l3_census_nodes[index];
	l3_census_begin("node");
	adc5_integer("index", index); adc5_integer("matches", n->matches);
	adc5_field("expected_of", l3_census_targets[index].of_node);
	adc5_field("expected_driver", l3_census_targets[index].driver);
	adc5_integer("of_before_matches", n->of_rc[0] == 1 &&
		     equal(n->of_node[0], l3_census_targets[index].of_node));
	adc5_integer("of_after_matches", n->of_rc[1] == 1 &&
		     equal(n->of_node[1], l3_census_targets[index].of_node));
	adc5_integer("of_link_equal", n->of_rc[0] == 1 && n->of_rc[1] == 1 &&
		     equal(n->of_node[0], n->of_node[1]));
	adc5_integer("driver_before_matches", l3_census_expected_driver(index, 0));
	adc5_integer("driver_after_matches", l3_census_expected_driver(index, 1));
	adc5_integer("driver_link_equal", n->driver_rc[0] == 1 && n->driver_rc[1] == 1 &&
		     equal(n->driver[0], n->driver[1]));
	adc5_signed("link_open_rc", n->links.open_rc);
	adc5_signed("link_read_rc", n->links.read_rc);
	adc5_signed("link_close_rc", n->links.close_rc);
	adc5_integer("link_eof", n->links.eof);
	adc5_integer("link_entries", n->links.entries);
	adc5_integer("link_references", n->links.references);
	adc5_integer("link_errors", n->links.errors);
	if (!l3_census_emit()) return 0;
	l3_census_begin("node_attributes"); adc5_integer("index", index);
	adc5_signed("state_before_rc", n->state[0].rc);
	adc5_signed("state_before", n->state[0].value);
	adc5_signed("state_after_rc", n->state[1].rc);
	adc5_signed("state_after", n->state[1].value);
	adc5_signed("waiting_before_rc", n->waiting[0].rc);
	adc5_signed("waiting_before", n->waiting[0].value);
	adc5_signed("waiting_after_rc", n->waiting[1].rc);
	adc5_signed("waiting_after", n->waiting[1].value);
	if (!l3_census_emit()) return 0;
	return l3_census_identity("node_path", index, "first_match", n->matches ? 1 : L3_CENSUS_UNREAD, n->path) &&
	       l3_census_identity("node_path", index, "of_before", n->of_rc[0], n->of_node[0]) &&
	       l3_census_identity("node_path", index, "of_after", n->of_rc[1], n->of_node[1]) &&
	       l3_census_identity("node_path", index, "driver_before", n->driver_rc[0], n->driver[0]) &&
	       l3_census_identity("node_path", index, "driver_after", n->driver_rc[1], n->driver[1]);
}

static int l3_census_emit_link(unsigned index)
{
	const struct l3_census_link *link = &l3_census_links[index];
	l3_census_begin("link_sample"); adc5_integer("index", index);
	adc5_integer("origin_supplier_mask", link->origin_supplier_mask);
	adc5_integer("origin_consumer_mask", link->origin_consumer_mask);
	adc5_integer("relation_errors", link->relation_errors);
	adc5_signed("status_rc", link->status.rc); adc5_signed("status", link->status.value);
	adc5_signed("sync_only_rc", link->sync_only.rc); adc5_signed("sync_only", link->sync_only.value);
	adc5_signed("runtime_pm_rc", link->runtime_pm.rc); adc5_signed("runtime_pm", link->runtime_pm.value);
	adc5_signed("auto_remove_rc", link->auto_remove.rc); adc5_signed("auto_remove", link->auto_remove.value);
	if (!l3_census_emit()) return 0;
	return l3_census_identity("link_path", index, "devlink", 1, link->path) &&
	       l3_census_identity("link_path", index, "supplier", link->supplier_rc, link->supplier) &&
	       l3_census_identity("link_path", index, "consumer", link->consumer_rc, link->consumer);
}

static void observe_l3_provider_census(void)
{
	unsigned samples[L3_CENSUS_SAMPLES], nonactive = 0, status_counts[8] = {0};
	unsigned attribute_errors = 0, endpoint_errors = 0, relation_errors = 0;
	l3_census_initialize();
	l3_census_discover();
	for (unsigned i = 0; i < L3_CENSUS_TARGETS; i++) l3_census_observe_node(i, 0);
	for (unsigned i = 0; i < L3_CENSUS_TARGETS; i++) l3_census_collect_links(i);
	for (unsigned i = 0; i < L3_CENSUS_TARGETS; i++) l3_census_observe_node(i, 1);
	for (unsigned i = 0; i < l3_census_link_count; i++) {
		const struct l3_census_link *link = &l3_census_links[i];
		long status = link->status.value;
		status_counts[status >= 0 && status <= 6 ? (unsigned)status : 7U]++;
		attribute_errors += link->status.value < 0;
		attribute_errors += link->sync_only.value < 0;
		attribute_errors += link->runtime_pm.value < 0;
		attribute_errors += link->auto_remove.value < 0;
		endpoint_errors += link->supplier_rc != 1 || !adc5_prefix(link->supplier, "/sys/devices/");
		endpoint_errors += link->consumer_rc != 1 || !adc5_prefix(link->consumer, "/sys/devices/");
		relation_errors += link->relation_errors;
		if (status == 4) continue;
		if (nonactive < L3_CENSUS_SAMPLES) samples[nonactive] = i;
		else {
			for (unsigned j = 8; j + 1 < L3_CENSUS_SAMPLES; j++) samples[j] = samples[j + 1];
			samples[L3_CENSUS_SAMPLES - 1] = i;
		}
		nonactive++;
	}
	unsigned sample_count = nonactive < L3_CENSUS_SAMPLES ? nonactive : L3_CENSUS_SAMPLES;
	/* All observation syscalls are above; serialization performs only record writes. */
	l3_census_begin("begin");
	adc5_integer("targets", L3_CENSUS_TARGETS); adc5_integer("link_limit", L3_CENSUS_LINKS);
	adc5_integer("sample_limit", L3_CENSUS_SAMPLES); adc5_integer("record_limit", L3_CENSUS_RECORDS);
	adc5_integer("byte_limit", L3_CENSUS_OUTPUT_BYTES); adc5_integer("post_extract_call", 1);
	adc5_signed("platform_open_rc", l3_census_platform.open_rc);
	adc5_signed("platform_read_rc", l3_census_platform.read_rc);
	adc5_signed("platform_close_rc", l3_census_platform.close_rc);
	adc5_integer("platform_eof", l3_census_platform.eof);
	adc5_integer("platform_entries", l3_census_platform.entries);
	adc5_integer("platform_errors", l3_census_platform.errors);
	if (!l3_census_emit()) return;
	for (unsigned i = 0; i < L3_CENSUS_TARGETS; i++)
		if (!l3_census_emit_node(i)) return;
	l3_census_begin("links");
	adc5_integer("unique", l3_census_link_count); adc5_integer("limit_hit", l3_census_limit_hit);
	adc5_integer("status_not_tracked", status_counts[0]); adc5_integer("status_dormant", status_counts[1]);
	adc5_integer("status_available", status_counts[2]); adc5_integer("status_probing", status_counts[3]);
	adc5_integer("status_active", status_counts[4]); adc5_integer("status_unbinding", status_counts[5]);
	adc5_integer("status_unknown", status_counts[6]); adc5_integer("status_unparsed", status_counts[7]);
	adc5_integer("attribute_errors", attribute_errors); adc5_integer("endpoint_errors", endpoint_errors);
	adc5_integer("relation_errors", relation_errors);
	adc5_integer("nonactive", nonactive); adc5_integer("samples", sample_count);
	adc5_integer("omitted", nonactive - sample_count);
	if (!l3_census_emit()) return;
	for (unsigned i = 0; i < sample_count; i++)
		if (!l3_census_emit_link(samples[i])) return;
	l3_census_begin("end"); adc5_integer("records", l3_census_records + 1U);
	adc5_integer("collection_finished", 1);
	adc5_integer("atomic_snapshot", 0); adc5_integer("managed_flag_observed", 0);
	adc5_integer("state_callback_proven", 0); adc5_integer("icc_global_synced_observed", 0);
	adc5_integer("pending_set_complete", 0); adc5_integer("snapshot_time_associated", 0);
	adc5_integer("seq0_associated", 0); adc5_integer("icc_cause_proven", 0);
	adc5_integer("runtime_qualified", 0); adc5_integer("physical_qualified", 0);
	(void)l3_census_emit();
}
#endif



/*
 * Unwired native Venus observation slice. Build/run still reject the
 * input-only Venus profile. No bind/unbind, firmware, PM or state_synced writes.
 * sysfs identity is not probe entry/return; the existing outer deadline applies.
 */
#if CONSUMER_NATIVE_VENUS
#ifndef CONSUMER_VENUS_ROOT_ROWS
#error "Native Venus requires the verified root and predecessor header"
#endif
_Static_assert(CONSUMER_VENUS_PREVIOUS_COUNT ==
               CONSUMER_USB_MODULE_COUNT + CONSUMER_NATIVE_MODULE_COUNT + CONSUMER_MDSS_MODULE_COUNT &&
               CONSUMER_VENUS_PREVIOUS_COUNT <= 28 &&
               CONSUMER_VENUS_USB_COUNT == CONSUMER_USB_MODULE_COUNT &&
               CONSUMER_VENUS_QBW_COUNT == CONSUMER_NATIVE_MODULE_COUNT &&
               CONSUMER_VENUS_MDSS_COUNT == CONSUMER_MDSS_MODULE_COUNT,
               "Venus predecessor segments must match the same compiled cohort");
_Static_assert(CONSUMER_VENUS_ROOT_COUNT >= 1 && CONSUMER_VENUS_ROOT_COUNT <= 64,
               "bounded Venus root closure");
struct venus_root_definition {
    struct native_module_definition module;
    unsigned slot;
    long previous_index;
};
static const struct native_module_definition venus_previous[] = {CONSUMER_VENUS_PREVIOUS_ROWS};
static const struct venus_root_definition venus_roots[] = {CONSUMER_VENUS_ROOT_ROWS};
_Static_assert(sizeof(venus_previous) / sizeof(venus_previous[0]) == CONSUMER_VENUS_PREVIOUS_COUNT &&
               sizeof(venus_roots) / sizeof(venus_roots[0]) == CONSUMER_VENUS_ROOT_COUNT,
               "Venus header counts");
static unsigned venus_records, venus_bytes;
static const char venus_of[] = "/sys/firmware/devicetree/base/soc@0/video-codec@aa00000";
static const char venus_driver[] = "/sys/bus/platform/drivers/qcom-venus";
static const char venus_module[] = "/sys/module/venus_core";
static const char *venus_init_values[] = {"live\n", "coming\n", "going\n"};

static void venus_begin(const char *kind)
{
    adc5_line_used = 0;
    adc5_append("TB371FC_NATIVE_VENUS_V1 record="); adc5_append(kind);
}

static int venus_emit(void)
{
    adc5_append("\n");
    if (venus_records >= 192U || adc5_line_used > 960U ||
        adc5_line_used > 128U * 1024U - venus_bytes) return 0;
    if (!protocol_record_write(adc5_line, adc5_line_used)) return 0;
    venus_records++;
    venus_bytes += adc5_line_used;
    return 1;
}

/* Read the original result arrays; never manufacture success from EEXIST. */
static int venus_previous_receipt(unsigned index, long result[3])
{
    const struct native_module_definition *expected = &venus_previous[index];
    const char *name, *filename, *digest;
    const long *actual;
    unsigned long dependencies = expected->dependencies;
    if (index < CONSUMER_USB_MODULE_COUNT) {
        const struct usb_module_definition *module = &usb_modules[index];
        name = module->name; filename = module->filename; digest = module->sha256;
        actual = usb_module_results[index];
    } else if (index < CONSUMER_USB_MODULE_COUNT + CONSUMER_NATIVE_MODULE_COUNT) {
        unsigned local = index - CONSUMER_USB_MODULE_COUNT;
        const struct native_module_definition *module = &native_modules[local];
        name = module->name; filename = module->filename; digest = module->sha256;
        dependencies = module->dependencies; actual = native_module_results[local];
    } else {
        unsigned local = index - CONSUMER_USB_MODULE_COUNT - CONSUMER_NATIVE_MODULE_COUNT;
        const struct native_module_definition *module = &mdss_modules[local];
        name = module->name; filename = module->filename; digest = module->sha256;
        dependencies = module->dependencies; actual = mdss_module_results[local];
    }
    for (unsigned i = 0; i < 3; i++) result[i] = actual[i];
    return equal(expected->name, name) && equal(expected->filename, filename) &&
           equal(expected->sha256, digest) && expected->dependencies == dependencies;
}

static int venus_identity(const char *phase, const char *kind, long rc, const char *path)
{
    venus_begin("identity"); adc5_field("phase", phase); adc5_field("kind", kind);
    adc5_signed("rc", rc); adc5_field("path", path);
    return venus_emit();
}

/* Independent pre/post reads: not the final census's two link-scan phases. */
static int venus_observe_identity(const char *phase)
{
    static const char root[] = "/sys/bus/platform/devices";
    struct adc5_directory dir;
    struct l3_census_scan scan;
    struct l3_census_attr state;
    char name[256], path[ADC5_PATH_CAP], node[ADC5_PATH_CAP];
    char first[ADC5_PATH_CAP], current_of[ADC5_PATH_CAP], driver[ADC5_PATH_CAP], owner[ADC5_PATH_CAP];
    long of_rc = -125, driver_rc = -125, owner_rc;
    unsigned matches = 0, calls = 0;
    l3_census_scan_init(&scan);
    (void)adc5_copy(first, sizeof(first), "unavailable");
    (void)adc5_copy(current_of, sizeof(current_of), "unavailable");
    (void)adc5_copy(driver, sizeof(driver), "unavailable");
    long rc = adc5_dir_open(&dir, root);
    scan.open_rc = rc < 0 ? rc : 0;
    if (rc >= 0) {
        while (calls++ < 4096U && (rc = adc5_dir_next(&dir, name, sizeof(name))) > 0) {
            scan.entries++;
            int valid = l3_census_discovery_name(name);
            if (!valid) continue;
            if (valid < 0) { scan.errors++; continue; }
            long target = l3_census_discovery_target(root, name, path);
            if (target != 1 || !adc5_prefix(path, "/sys/devices/")) { scan.errors++; continue; }
            target = l3_census_discovery_target(path, "of_node", node);
            if (target == -2) continue;
            if (target != 1) { scan.errors++; continue; }
            if (equal(node, venus_of)) {
                if (!l3_census_discovery_output_path(path, 1)) {
                    scan.errors++; rc = -22; /* Unrepresentable match: stop incomplete. */
                    break;
                }
                matches++;
                if (matches == 1) (void)adc5_copy(first, sizeof(first), path);
            }
        }
        if (rc > 0) rc = -7; /* Bounded incomplete scan; never a unique-proof success. */
        scan.read_rc = rc; scan.eof = rc == 0; scan.close_rc = S1(57, dir.fd);
        if (matches == 1 && scan.eof && !scan.close_rc && !scan.errors) {
            of_rc = l3_census_target_path(first, "of_node", current_of);
            driver_rc = l3_census_target_path(first, "driver", driver);
        }
    }
    owner_rc = l3_census_target_path(venus_driver, "module", owner);
    l3_census_read_attr(venus_module, "initstate", venus_init_values, 3, &state);
    venus_begin("observation"); adc5_field("phase", phase);
    adc5_signed("open_rc", scan.open_rc); adc5_signed("read_rc", scan.read_rc);
    adc5_signed("close_rc", scan.close_rc); adc5_integer("entries", scan.entries);
    adc5_integer("errors", scan.errors); adc5_integer("matches", matches); adc5_integer("eof", scan.eof);
    adc5_signed("init_rc", state.rc); adc5_signed("init_state", state.value);
    return venus_emit() &&
           venus_identity(phase, "device", matches ? 1 : -125, first) &&
           venus_identity(phase, "of", of_rc, current_of) &&
           venus_identity(phase, "driver", driver_rc, driver) &&
           venus_identity(phase, "owner", owner_rc, owner);
}

static void observe_native_venus(void)
{
    unsigned long ready = 0;
    venus_records = venus_bytes = 0;
    venus_begin("begin"); adc5_field("manifest_sha256", CONSUMER_VENUS_MANIFEST_SHA);
    adc5_field("plan_sha256", CONSUMER_VENUS_PLAN_SHA);
    adc5_integer("previous_count", CONSUMER_VENUS_PREVIOUS_COUNT);
    adc5_integer("root_count", CONSUMER_VENUS_ROOT_COUNT);
    if (!venus_emit()) return;
    for (unsigned i = 0; i < CONSUMER_VENUS_PREVIOUS_COUNT; i++) {
        long result[3];
        int matched = venus_previous_receipt(i, result);
        const struct native_module_definition *module = &venus_previous[i];
        if (matched && !result[0] && !result[1] && !result[2] &&
            (ready & module->dependencies) == module->dependencies) ready |= 1UL << i;
        venus_begin("previous"); adc5_integer("index", i); adc5_integer("same_definition", matched);
        adc5_signed("open_rc", result[0]); adc5_signed("load_rc", result[1]); adc5_signed("close_rc", result[2]);
        if (!venus_emit()) return;
    }
    if (!venus_observe_identity("before")) return;
    for (unsigned i = 0; i < CONSUMER_VENUS_ROOT_COUNT; i++) {
        const struct venus_root_definition *def = &venus_roots[i];
        const struct native_module_definition *module = &def->module;
        long result[3] = {-125, -125, -125};
        int eligible = (ready & module->dependencies) == module->dependencies;
        if (def->slot >= 64 || def->previous_index >= CONSUMER_VENUS_PREVIOUS_COUNT ||
            def->previous_index < -1) return;
        const char *action = def->previous_index >= 0 ? "reuse" : eligible ? "load" : "skip";
        venus_begin("module_begin"); adc5_integer("index", i); adc5_field("action", action);
        adc5_integer("slot", def->slot); adc5_signed("previous_index", def->previous_index);
        if (!venus_emit()) return; /* No syscall when its begin record could not be retained. */
        if (def->previous_index >= 0) {
            const struct native_module_definition *previous = &venus_previous[def->previous_index];
            if (!equal(module->name, previous->name) || !equal(module->filename, previous->filename) ||
                !equal(module->sha256, previous->sha256) || module->dependencies != previous->dependencies ||
                def->slot != (unsigned)def->previous_index) return;
            (void)venus_previous_receipt((unsigned)def->previous_index, result);
        } else {
            native_attempt_module(module, ready, result);
            if (!result[0] && !result[1] && !result[2]) ready |= 1UL << def->slot;
        }
        venus_begin("module_end"); adc5_integer("index", i);
        adc5_signed("open_rc", result[0]); adc5_signed("load_rc", result[1]); adc5_signed("close_rc", result[2]);
        if (!venus_emit()) return;
    }
    if (!venus_observe_identity("after")) return;
    venus_begin("end"); adc5_integer("ready_mask", ready);
    adc5_integer("required_mask", CONSUMER_VENUS_REQUIRED_MASK);
    adc5_integer("probe_result_available", 0); adc5_integer("probe_errno_available", 0);
    adc5_integer("native_probe_qualified", 0); adc5_integer("firmware_loading_qualified", 0);
    adc5_integer("pas9_qualified", 0); adc5_integer("hfi_initialization_qualified", 0);
    adc5_integer("physical_or_guest_qualification", 0);
    (void)venus_emit();
}
#endif

__attribute__((noreturn)) void _start(void)
{
	S5(40, "devtmpfs", "/dev", "devtmpfs", 0, 0);
	S5(40, "proc", "/proc", "proc", 0, 0);
	S5(40, "sysfs", "/sys", "sysfs", 0, 0);
	console_fd = open_path("/dev/ttyMSM0", O_WRONLY);
	if (console_fd < 0) console_fd = open_path("/dev/console", O_WRONLY);
#if CONSUMER_ADC5_MULTI_EVENTS
	/* A devkmsg write can otherwise silently return success at its rate limit. */
	char devkmsg_mode[16];
	long record_fd = open_path("/dev/kmsg", O_WRONLY);
	if (record_fd < 0 ||
	    read_file("/proc/sys/kernel/printk_devkmsg", devkmsg_mode, sizeof(devkmsg_mode)) != 3 ||
	    !equal(devkmsg_mode, "on\n")) {
#if CONSUMER_TSENS_REFERENCE
		output("TB371FC_TSENS_REFERENCE_V1 FAIL\n");
#else
		output("TB371FC_ADC5_MULTI_EVENTS_V1 FAIL\n");
#endif
		poweroff();
	}
	/* Retain the already-open UART descriptor and its existing activation. */
	console_fd = record_fd;
#endif
	check("pid1", S1(172, 0), 1);
	struct utsname u;
	check("uname", S1(160, &u), 0);
#if CONSUMER_CPUFREQ_REFERENCE
	check("kernel-release", equal(u.release, "6.12.114-tb371fc-icc1"), 1);
#else
	check("kernel-release", equal(u.release, "6.12.114-tb371fc-round17"), 1);
#endif
	check("aarch64", equal(u.machine, "aarch64"), 1);
	require_text("qemu-profile", "/sys/firmware/devicetree/base/chosen/tb371fc,qemu-consumer-profile", CONSUMER_PROFILE);
	require_text("qemu-model", "/sys/firmware/devicetree/base/model", CONSUMER_MODEL);
#if CONSUMER_USB_REFERENCE
	observe_usb_reference();
#endif
#if CONSUMER_UFS_REFERENCE
	observe_ufs_reference();
#endif
#if CONSUMER_NATIVE_QCE_BWMON
	observe_native_qce_bwmon();
#endif
#if CONSUMER_NATIVE_MDSS
	observe_native_mdss();
#endif
#if CONSUMER_NATIVE_VENUS
	observe_native_venus();
#endif
#if CONSUMER_PDC_LEGACY
	observe_pdc_legacy();
#endif
#if CONSUMER_LLCC_REFERENCE
	observe_llcc_reference();
#endif
#if CONSUMER_ADC5_EVENTS
	observe_adc5_events();
#elif CONSUMER_ADC5_MULTI_EVENTS
	observe_adc5_multi_events();
#endif
#if CONSUMER_TSENS_REFERENCE
	observe_tsens_reference();
#endif
#if CONSUMER_CPUFREQ_REFERENCE
	observe_cpufreq_reference();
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
#if CONSUMER_TSENS_REFERENCE
	tsens_check("complete", 0, 0);
#endif
#if CONSUMER_ADC5_EVENTS || CONSUMER_ADC5_MULTI_EVENTS
	adc5_check("complete", 0, 0);
#endif
#if CONSUMER_LLCC_REFERENCE
	llcc_check("complete", 0, 0);
#endif
#if CONSUMER_PDC_LEGACY
	pdc_check("complete", 0, 0);
#endif
	check("complete", 0, 0);
#if CONSUMER_CPUFREQ_REFERENCE
	cpufreq_begin("complete"); adc5_integer("policies", 3); adc5_integer("frequencies", 12);
	adc5_integer("transitions", 6); adc5_integer("feedback", 18); adc5_end();
#endif
#if CONSUMER_L3_ICC_MEMORY_EXTRACT
	extract_l3_memory_snapshot();
	observe_l3_provider_census();
#endif
	poweroff();
}

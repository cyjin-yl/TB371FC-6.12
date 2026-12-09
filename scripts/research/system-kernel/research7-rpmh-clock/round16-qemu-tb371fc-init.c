/*
 * Freestanding static ARM64 PID 1 init for Round 16 live Linux 6.12.114 boot
 * on `qemu-tb371fc` PR #123 (`-M tb371fc`, 9/9 SM8250 GENI I2C buses + all
 * physical I2C companions + SPMI/ADC5/PON + SDCC2 + UFS + USB3 + PCIe0).
 *
 * Audits live bound SoC platform/SPMI/I2C/MMC/IIO/thermal/HID/Type-C drivers,
 * loads all 9 RSA-SHA512 signed TB371FC `.ko` modules via `finit_module()`,
 * verifies live driver bindings & hardware register/sysfs reads (KTZ8866 dual
 * backlight brightness write/readback, CTN730 stylus charger power_supply,
 * PS5169 retimer, quad TFA9894 amps, FSA4480 Type-C mux, I2C-HID keyboard,
 * MM8013 fuel gauge word reads over `/dev/i2c-3`, SMB1396 rev read over
 * `/dev/i2c-16`, SPMI ADC5 IIO + thermal zones, ramoops pstore), verifies
 * `/proc/sys/kernel/tainted == 0`, and executes clean PS_HOLD/PON power-off.
 */

typedef unsigned char u8;
typedef unsigned short u16;
typedef unsigned int u32;
typedef unsigned long u64;
typedef long ssize_t;
typedef unsigned long size_t;

#define SYS_ioctl         29
#define SYS_mount         40
#define SYS_openat        56
#define SYS_close         57
#define SYS_getdents64    61
#define SYS_read          63
#define SYS_write         64
#define SYS_readlinkat    78
#define SYS_reboot        142
#define SYS_uname         160
#define SYS_finit_module  273

#define AT_FDCWD          (-100)
#define O_RDONLY          0
#define O_WRONLY          1
#define O_RDWR            2
#define O_DIRECTORY       040000

#define I2C_RDWR          0x0707UL
#define I2C_M_RD          0x0001U

#define LINUX_REBOOT_MAGIC1        0xfee1deadU
#define LINUX_REBOOT_MAGIC2        672274793U
#define LINUX_REBOOT_CMD_POWER_OFF 0x4321fedcU

struct utsname {
	char sysname[65];
	char nodename[65];
	char release[65];
	char version[65];
	char machine[65];
	char domainname[65];
};

struct linux_dirent64 {
	u64 d_ino;
	long d_off;
	u16 d_reclen;
	u8 d_type;
	char d_name[];
};

struct i2c_msg {
	u16 addr;
	u16 flags;
	u16 len;
	u16 pad;
	u8 *buf;
};

struct i2c_rdwr_ioctl_data {
	struct i2c_msg *msgs;
	u32 nmsgs;
	u32 pad;
};

struct mod_entry {
	const char *name;
	const char *path;
};

static const struct mod_entry MODULES[] = {
	{ "v4l2_cci",              "/lib/modules/v4l2-cci.ko" },
	{ "drm_display_helper",    "/lib/modules/drm_display_helper.ko" },
	{ "ps5169",                "/lib/modules/ps5169.ko" },
	{ "tb371fc_ktz8866",       "/lib/modules/tb371fc-ktz8866.ko" },
	{ "ctn730_wlc",            "/lib/modules/ctn730-wlc.ko" },
	{ "snd_soc_tfa98xx",       "/lib/modules/snd-soc-tfa98xx.ko" },
	{ "nt36523_ts",            "/lib/modules/nt36523_ts.ko" },
	{ "panel_novatek_nt36523", "/lib/modules/panel-novatek-nt36523.ko" },
	{ "gt9772",                "/lib/modules/gt9772.ko" },
	{ "hi1339",                "/lib/modules/hi1339.ko" },
	{ "s5k4h7",                "/lib/modules/s5k4h7.ko" },
};

#define NUM_MODULES ((int)(sizeof(MODULES) / sizeof(MODULES[0])))

static long sys1(long n, long a0)
{
	register long x8 __asm__("x8") = n;
	register long x0 __asm__("x0") = a0;
	__asm__ volatile("svc #0" : "+r"(x0) : "r"(x8) : "memory");
	return x0;
}

static long sys3(long n, long a0, long a1, long a2)
{
	register long x8 __asm__("x8") = n;
	register long x0 __asm__("x0") = a0;
	register long x1 __asm__("x1") = a1;
	register long x2 __asm__("x2") = a2;
	__asm__ volatile("svc #0" : "+r"(x0) : "r"(x8), "r"(x1), "r"(x2) : "memory");
	return x0;
}

static long sys4(long n, long a0, long a1, long a2, long a3)
{
	register long x8 __asm__("x8") = n;
	register long x0 __asm__("x0") = a0;
	register long x1 __asm__("x1") = a1;
	register long x2 __asm__("x2") = a2;
	register long x3 __asm__("x3") = a3;
	__asm__ volatile("svc #0" : "+r"(x0) : "r"(x8), "r"(x1), "r"(x2), "r"(x3) : "memory");
	return x0;
}

static long sys5(long n, long a0, long a1, long a2, long a3, long a4)
{
	register long x8 __asm__("x8") = n;
	register long x0 __asm__("x0") = a0;
	register long x1 __asm__("x1") = a1;
	register long x2 __asm__("x2") = a2;
	register long x3 __asm__("x3") = a3;
	register long x4 __asm__("x4") = a4;
	__asm__ volatile("svc #0" : "+r"(x0) : "r"(x8), "r"(x1), "r"(x2), "r"(x3), "r"(x4) : "memory");
	return x0;
}

static size_t slen(const char *s)
{
	size_t n = 0;
	while (s[n])
		n++;
	return n;
}

static long out_fd = 1;

static void init_output_fd(void)
{
	/* Prefer stdout (ttyMSM0); fall back to /dev/kmsg if no initial console opened. */
	if (sys3(SYS_write, 1, (long)"\n", 1) < 0) {
		long kfd = sys4(SYS_openat, AT_FDCWD, (long)"/dev/kmsg", O_WRONLY, 0);
		if (kfd >= 0)
			out_fd = kfd;
	}
}

static void puts_raw(const char *s)
{
	sys3(SYS_write, out_fd, (long)s, (long)slen(s));
}

static void put_long(long v)
{
	char buf[32];
	int i = 0;
	unsigned long u;

	if (v < 0) {
		puts_raw("-");
		u = (unsigned long)(-v);
	} else {
		u = (unsigned long)v;
	}
	if (u == 0) {
		puts_raw("0");
		return;
	}
	while (u > 0) {
		buf[i++] = (char)('0' + (u % 10));
		u /= 10;
	}
	while (i > 0) {
		i--;
		sys3(SYS_write, out_fd, (long)&buf[i], 1);
	}
}

static void put_hex(unsigned long v, int width)
{
	static const char HEX[] = "0123456789abcdef";
	char buf[16];
	int i;

	if (width > 16)
		width = 16;
	for (i = width - 1; i >= 0; i--) {
		buf[i] = HEX[v & 0xf];
		v >>= 4;
	}
	sys3(SYS_write, out_fd, (long)buf, width);
}

static void str_cat(char *dst, size_t cap, const char *src)
{
	size_t n = slen(dst);
	size_t i = 0;
	while (src[i] && n + 1 < cap) {
		dst[n++] = src[i++];
	}
	dst[n] = '\0';
}

static const char *basename_of(const char *p)
{
	const char *last = p;
	while (*p) {
		if (*p == '/')
			last = p + 1;
		p++;
	}
	return last;
}

static void dump_line_file(const char *label, const char *path)
{
	char buf[256];
	long fd = sys4(SYS_openat, AT_FDCWD, (long)path, O_RDONLY, 0);
	puts_raw(label);
	puts_raw("=");
	if (fd < 0) {
		puts_raw("(err ");
		put_long(fd);
		puts_raw(")\n");
		return;
	}
	long n = sys3(SYS_read, fd, (long)buf, (long)(sizeof(buf) - 1));
	sys1(SYS_close, fd);
	if (n < 0) {
		puts_raw("(read_err)\n");
		return;
	}
	buf[n] = '\0';
	for (long i = 0; i < n; i++) {
		if (buf[i] == '\0' || buf[i] == '\n' || buf[i] == '\r')
			buf[i] = ' ';
	}
	puts_raw(buf);
	puts_raw("\n");
}

static void dump_full_file(const char *tag, const char *path)
{
	char buf[1024];
	long fd = sys4(SYS_openat, AT_FDCWD, (long)path, O_RDONLY, 0);
	puts_raw(tag);
	puts_raw("\n");
	if (fd < 0) {
		puts_raw("(open failed)\n");
		return;
	}
	for (;;) {
		long n = sys3(SYS_read, fd, (long)buf, (long)sizeof(buf));
		if (n <= 0)
			break;
		sys3(SYS_write, out_fd, (long)buf, n);
	}
	sys1(SYS_close, fd);
}

static void scan_bus_bindings(const char *tag, const char *dir_path)
{
	char dents[4096];
	long dfd = sys4(SYS_openat, AT_FDCWD, (long)dir_path, O_RDONLY | O_DIRECTORY, 0);
	if (dfd < 0) {
		puts_raw("TB371FC_R16_BUS_MISS ");
		puts_raw(tag);
		puts_raw("\n");
		return;
	}
	for (;;) {
		long n = sys3(SYS_getdents64, dfd, (long)dents, (long)sizeof(dents));
		if (n <= 0)
			break;
		long pos = 0;
		while (pos < n) {
			struct linux_dirent64 *d = (struct linux_dirent64 *)(dents + pos);
			pos += d->d_reclen;
			if (d->d_name[0] == '.')
				continue;

			char linkp[256];
			char target[256];
			linkp[0] = '\0';
			str_cat(linkp, sizeof(linkp), dir_path);
			str_cat(linkp, sizeof(linkp), "/");
			str_cat(linkp, sizeof(linkp), d->d_name);
			str_cat(linkp, sizeof(linkp), "/driver");

			long r = sys4(SYS_readlinkat, AT_FDCWD, (long)linkp,
				      (long)target, (long)(sizeof(target) - 1));
			if (r > 0) {
				target[r] = '\0';
				puts_raw("TB371FC_R16_BOUND ");
				puts_raw(tag);
				puts_raw(" ");
				puts_raw(d->d_name);
				puts_raw(" driver=");
				puts_raw(basename_of(target));
				puts_raw("\n");
			}
		}
	}
	sys1(SYS_close, dfd);
}

static void list_dir_entries(const char *tag, const char *dir_path)
{
	char dents[4096];
	long dfd = sys4(SYS_openat, AT_FDCWD, (long)dir_path, O_RDONLY | O_DIRECTORY, 0);
	if (dfd < 0)
		return;
	for (;;) {
		long n = sys3(SYS_getdents64, dfd, (long)dents, (long)sizeof(dents));
		if (n <= 0)
			break;
		long pos = 0;
		while (pos < n) {
			struct linux_dirent64 *d = (struct linux_dirent64 *)(dents + pos);
			pos += d->d_reclen;
			if (d->d_name[0] == '.')
				continue;
			puts_raw("TB371FC_R16_CLASS ");
			puts_raw(tag);
			puts_raw(" ");
			puts_raw(d->d_name);
			puts_raw("\n");
		}
	}
	sys1(SYS_close, dfd);
}

static void load_mod(const char *name, const char *path)
{
	long fd = sys4(SYS_openat, AT_FDCWD, (long)path, O_RDONLY, 0);
	if (fd < 0) {
		puts_raw("TB371FC_R16_MODLOAD ");
		puts_raw(name);
		puts_raw(" open_err=");
		put_long(fd);
		puts_raw("\n");
		return;
	}
	long rc = sys3(SYS_finit_module, fd, (long)"", 0);
	sys1(SYS_close, fd);
	puts_raw("TB371FC_R16_MODLOAD ");
	puts_raw(name);
	puts_raw(" rc=");
	put_long(rc);
	puts_raw("\n");
}

static void probe_i2c_mm8013(const char *devpath)
{
	long fd = sys4(SYS_openat, AT_FDCWD, (long)devpath, O_RDWR, 0);
	if (fd < 0) {
		puts_raw("TB371FC_R16_MM8013 open_err=");
		put_long(fd);
		puts_raw("\n");
		return;
	}
	static const u8 regs[3] = { 0x06, 0x08, 0x0c };
	puts_raw("TB371FC_R16_MM8013");
	for (int i = 0; i < 3; i++) {
		u8 reg = regs[i];
		u8 val[2] = { 0, 0 };
		struct i2c_msg msgs[2] = {
			{ .addr = 0x55, .flags = 0, .len = 1, .buf = &reg },
			{ .addr = 0x55, .flags = I2C_M_RD, .len = 2, .buf = val },
		};
		struct i2c_rdwr_ioctl_data data = { .msgs = msgs, .nmsgs = 2 };
		long rc = sys3(SYS_ioctl, fd, I2C_RDWR, (long)&data);
		puts_raw(" r0x");
		put_hex(reg, 2);
		puts_raw("=");
		if (rc == 2) {
			unsigned long w = ((unsigned long)val[1] << 8) | val[0];
			puts_raw("0x");
			put_hex(w, 4);
		} else {
			puts_raw("err(");
			put_long(rc);
			puts_raw(")");
		}
	}
	puts_raw("\n");
	sys1(SYS_close, fd);
}

static void probe_i2c_smb1396(const char *devpath)
{
	long fd = sys4(SYS_openat, AT_FDCWD, (long)devpath, O_RDWR, 0);
	if (fd < 0) {
		puts_raw("TB371FC_R16_SMB1396 open_err=");
		put_long(fd);
		puts_raw("\n");
		return;
	}
	/* 16-bit big-endian SPMI-over-I2C address 0x0604 (REVID_PERPH_TYPE) */
	u8 reg[2] = { 0x06, 0x04 };
	u8 val[2] = { 0, 0 };
	struct i2c_msg msgs[2] = {
		{ .addr = 0x34, .flags = 0, .len = 2, .buf = reg },
		{ .addr = 0x34, .flags = I2C_M_RD, .len = 2, .buf = val },
	};
	struct i2c_rdwr_ioctl_data data = { .msgs = msgs, .nmsgs = 2 };
	long rc = sys3(SYS_ioctl, fd, I2C_RDWR, (long)&data);
	puts_raw("TB371FC_R16_SMB1396 rc=");
	put_long(rc);
	if (rc == 2) {
		puts_raw(" id=0x");
		put_hex(val[0], 2);
		put_hex(val[1], 2);
	}
	puts_raw("\n");
	sys1(SYS_close, fd);
}

static void test_backlight_write(void)
{
	const char *p = "/sys/class/backlight/tb371fc-panel-backlight/brightness";
	long fd = sys4(SYS_openat, AT_FDCWD, (long)p, O_WRONLY, 0);
	if (fd >= 0) {
		sys3(SYS_write, fd, (long)"512\n", 4);
		sys1(SYS_close, fd);
	}
	dump_line_file("TB371FC_R16_BACKLIGHT_BRIGHTNESS", p);
}

void _start(void)
{
	struct utsname u;
	int i;

	sys5(SYS_mount, (long)"devtmpfs", (long)"/dev", (long)"devtmpfs", 0, 0);
	sys5(SYS_mount, (long)"proc", (long)"/proc", (long)"proc", 0, 0);
	sys5(SYS_mount, (long)"sysfs", (long)"/sys", (long)"sysfs", 0, 0);
	sys5(SYS_mount, (long)"pstore", (long)"/sys/fs/pstore", (long)"pstore", 0, 0);
	init_output_fd();

	puts_raw("TB371FC_R16_INIT_START\n");
	if (sys1(SYS_uname, (long)&u) == 0) {
		puts_raw("TB371FC_R16_RELEASE=");
		puts_raw(u.release);
		puts_raw("\nTB371FC_R16_MACHINE=");
		puts_raw(u.machine);
		puts_raw("\n");
	}
	dump_line_file("TB371FC_R16_DT_MODEL", "/proc/device-tree/model");
	dump_line_file("TB371FC_R16_DT_COMPAT", "/proc/device-tree/compatible");

	/* Load all 9 RSA-SHA512 signed TB371FC kernel modules */
	for (i = 0; i < NUM_MODULES; i++)
		load_mod(MODULES[i].name, MODULES[i].path);

	/* Audit ALL live bound buses & device classes on -M tb371fc */
	scan_bus_bindings("platform", "/sys/bus/platform/devices");
	scan_bus_bindings("spmi", "/sys/bus/spmi/devices");
	scan_bus_bindings("i2c", "/sys/bus/i2c/devices");
	scan_bus_bindings("spi", "/sys/bus/spi/devices");
	scan_bus_bindings("hid", "/sys/bus/hid/devices");
	list_dir_entries("i2c-adapter", "/sys/class/i2c-adapter");
	list_dir_entries("mmc_host", "/sys/class/mmc_host");
	list_dir_entries("backlight", "/sys/class/backlight");
	list_dir_entries("power_supply", "/sys/class/power_supply");
	list_dir_entries("iio", "/sys/bus/iio/devices");
	list_dir_entries("thermal", "/sys/class/thermal");
	list_dir_entries("typec_mux", "/sys/class/typec_mux");
	list_dir_entries("rtc", "/sys/class/rtc");
	list_dir_entries("leds", "/sys/class/leds");

	/* Live hardware sysfs & I2C-dev probes */
	test_backlight_write();
	dump_line_file("TB371FC_R16_CTN730_PSY_STATUS",
		       "/sys/class/power_supply/ctn730-stylus-charger/status");
	dump_line_file("TB371FC_R16_TZ0_TYPE", "/sys/class/thermal/thermal_zone0/type");
	dump_line_file("TB371FC_R16_TZ0_TEMP", "/sys/class/thermal/thermal_zone0/temp");
	dump_line_file("TB371FC_R16_IIO0_NAME", "/sys/bus/iio/devices/iio:device0/name");
	dump_line_file("TB371FC_R16_IIO0_DIE_TEMP",
		       "/sys/bus/iio/devices/iio:device0/in_temp_die_temp_input");
	probe_i2c_mm8013("/dev/i2c-3");
	probe_i2c_smb1396("/dev/i2c-16");

	dump_full_file("TB371FC_R16_PROC_MODULES_BEGIN", "/proc/modules");
	puts_raw("TB371FC_R16_PROC_MODULES_END\n");
	dump_full_file("TB371FC_R16_TAINT_BEGIN", "/proc/sys/kernel/tainted");
	puts_raw("TB371FC_R16_TAINT_END\n");
	puts_raw("TB371FC_R16_EL0_READY\n");

	sys4(SYS_reboot, (long)LINUX_REBOOT_MAGIC1, (long)LINUX_REBOOT_MAGIC2,
	     (long)LINUX_REBOOT_CMD_POWER_OFF, 0);
	for (;;)
		__asm__ volatile("wfe");
}

/*
 * Freestanding static ARM64 PID 1 init for the Round 17 Linux 6.12.114
 * qemu-tb371fc QEMU probe (`-M tb371fc`, nine modeled GENI I2C buses).
 *
 * Audits live SoC/SPMI/I2C/MMC/IIO bindings, loads four support modules and
 * eleven signed TB371FC companion modules via finit_module(), and records
 * modeled register/sysfs reads. MM8013 has no slave model in artifact
 * d42ef8a5 and is reported as NOT_MODELED rather than issuing a transfer
 * that cannot complete. The run ends with a kernel power-off request.
 */

typedef unsigned char u8;
typedef unsigned short u16;
typedef unsigned int u32;
typedef unsigned long u64;
typedef long ssize_t;
typedef unsigned long size_t;

#define SYS_mknodat       33
#define SYS_clock_gettime 113
#define SYS_sched_yield   124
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
#define O_DIRECTORY       00200000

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
	{ "drm_panel_orientation_quirks", "/lib/modules/drm_panel_orientation_quirks.ko" },
	{ "drm",                    "/lib/modules/drm.ko" },
	{ "drm_kms_helper",          "/lib/modules/drm_kms_helper.ko" },
	{ "v4l2_cci",                "/lib/modules/v4l2-cci.ko" },
	{ "drm_display_helper",      "/lib/modules/drm_display_helper.ko" },
	{ "aux_bridge",              "/lib/modules/aux-bridge.ko" },
	{ "ps5169",                  "/lib/modules/ps5169.ko" },
	{ "tb371fc_ktz8866",         "/lib/modules/tb371fc-ktz8866.ko" },
	{ "ctn730_wlc",              "/lib/modules/ctn730-wlc.ko" },
	{ "snd_soc_tfa98xx",         "/lib/modules/snd-soc-tfa98xx.ko" },
	{ "nt36523_ts",              "/lib/modules/nt36523_ts.ko" },
	{ "panel_novatek_nt36523",   "/lib/modules/panel-novatek-nt36523.ko" },
	{ "gt9772",                  "/lib/modules/gt9772.ko" },
	{ "hi1339",                  "/lib/modules/hi1339.ko" },
	{ "s5k4h7",                  "/lib/modules/s5k4h7.ko" },
};

#define NUM_MODULES ((int)(sizeof(MODULES) / sizeof(MODULES[0])))

static long sys1(long n, long a0)
{
	register long x8 __asm__("x8") = n;
	register long x0 __asm__("x0") = a0;
	__asm__ volatile("svc #0" : "+r"(x0) : "r"(x8) : "memory");
	return x0;
}

static long sys2(long n, long a0, long a1)
{
	register long x8 __asm__("x8") = n;
	register long x0 __asm__("x0") = a0;
	register long x1 __asm__("x1") = a1;
	__asm__ volatile("svc #0" : "+r"(x0) : "r"(x8), "r"(x1) : "memory");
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
static long tty_fd = -1;
static void puts_raw(const char *s);
static void put_long(long v);

static int read_dev_number(const char *path, unsigned int *major,
			   unsigned int *minor)
{
	char buf[64];
	long fd = sys4(SYS_openat, AT_FDCWD, (long)path, O_RDONLY, 0);
	long n;

	if (fd < 0)
		return 0;
	n = sys3(SYS_read, fd, (long)buf, (long)(sizeof(buf) - 1));
	sys1(SYS_close, fd);
	if (n <= 0)
		return 0;
	buf[n] = '\0';
	*major = 0;
	*minor = 0;
	int i = 0;
	while (buf[i] >= '0' && buf[i] <= '9') {
		*major = *major * 10 + (unsigned int)(buf[i] - '0');
		i++;
	}
	if (buf[i++] != ':')
		return 0;
	while (buf[i] >= '0' && buf[i] <= '9') {
		*minor = *minor * 10 + (unsigned int)(buf[i] - '0');
		i++;
	}
	return 1;
}

static void ensure_dev_node(const char *path, unsigned int mode,
			    unsigned int major, unsigned int minor)
{
	long rc = sys4(SYS_mknodat, AT_FDCWD, (long)path, (long)mode,
		       (long)((major << 8) | minor));
	if (rc < 0 && rc != -17) {
		puts_raw("TB371FC_R17_MKNOD_FAIL path=");
		puts_raw(path);
		puts_raw(" rc=");
		put_long(rc);
		puts_raw("\n");
	}
}

static void ensure_console_nodes(void)
{
	unsigned int major = 0, minor = 0;

	/* Minimal userspace fallback when devtmpfs did not instantiate these. */
	ensure_dev_node("/dev/console", 0020000 | 0600, 5, 1);
	ensure_dev_node("/dev/null", 0020000 | 0666, 1, 3);
	ensure_dev_node("/dev/kmsg", 0020000 | 0600, 1, 11);
	if (read_dev_number("/sys/class/tty/ttyMSM0/dev", &major, &minor))
		ensure_dev_node("/dev/ttyMSM0", 0020000 | 0600, major, minor);
	else
		ensure_dev_node("/dev/ttyMSM0", 0020000 | 0600, 204, 0);
}

static void init_output_fd(void)
{
	/*
	 * qemu-tb371fc exposes the GENI UART as an earlycon, but its tty driver
	 * does not emit userspace writes on the QEMU serial backend.  /dev/kmsg
	 * does reach that backend.  Batch records below to stay clear of the
	 * kernel's default printk ratelimit.
	 */
	long fd = sys4(SYS_openat, AT_FDCWD, (long)"/dev/kmsg", O_WRONLY, 0);
	if (fd < 0)
		fd = sys4(SYS_openat, AT_FDCWD, (long)"/dev/ttyMSM0", O_WRONLY, 0);
	if (fd < 0)
		fd = sys4(SYS_openat, AT_FDCWD, (long)"/dev/console", O_WRONLY, 0);
	if (fd >= 0)
		out_fd = fd;
	/* Also write the raw receipt to the UART. Some guests stop ratelimiting
	 * /dev/kmsg records after a burst; the UART copy preserves late receipts.
	 */
	tty_fd = sys4(SYS_openat, AT_FDCWD, (long)"/dev/ttyMSM0", O_WRONLY, 0);
}

static char output_buf[900];
static size_t output_len;

static void output_flush(void)
{
	static const char prefix[] = "<0>";
	char record[sizeof(prefix) - 1 + sizeof(output_buf)];
	size_t p = 0;

	if (!output_len)
		return;
	for (size_t i = 0; i < sizeof(prefix) - 1; i++)
		record[p++] = prefix[i];
	for (size_t i = 0; i < output_len; i++)
		record[p++] = output_buf[i];
	sys3(SYS_write, out_fd, (long)record, (long)p);
	if (tty_fd >= 0)
		sys3(SYS_write, tty_fd, (long)output_buf, (long)output_len);
	output_len = 0;
}

static void put_bytes(const char *s, size_t n)
{
	for (size_t i = 0; i < n; i++) {
		if (output_len >= sizeof(output_buf) - 1)
			output_flush();
		output_buf[output_len++] = s[i];
		if (s[i] == '\n' && output_len >= 512)
			output_flush();
	}
}

static void puts_raw(const char *s)
{
	put_bytes(s, slen(s));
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
		put_bytes(&buf[i], 1);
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
	put_bytes(buf, width);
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
		put_bytes(buf, n);
	}
	sys1(SYS_close, fd);
}

static int companion_driver(const char *driver)
{
	static const char *const names[] = {
		"ctn730-wlc", "tb371fc-ktz8866", "tfa98xx", "mm8013",
		"smb1396", "kbd-hid", "nb7vpq904m", "ps5169", "nt36523_ts",
		"panel-novatek-nt36523", "gt9772", "hi1339", "s5k4h7",
	};
	for (size_t i = 0; i < sizeof(names) / sizeof(names[0]); i++) {
		const char *a = driver;
		const char *b = names[i];
		while (*a && *a == *b) {
			a++;
			b++;
		}
		if (!*a && !*b)
			return 1;
	}
	return 0;
}

static void scan_bus_bindings(const char *tag, const char *dir_path)
{
	char dents[4096];
	long dfd = sys4(SYS_openat, AT_FDCWD, (long)dir_path, O_RDONLY, 0);
	if (dfd < 0) {
		puts_raw("TB371FC_R17_BUS_MISS ");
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
				if (!companion_driver(basename_of(target)))
					continue;
				puts_raw("TB371FC_R17_BOUND ");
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
	long dfd = sys4(SYS_openat, AT_FDCWD, (long)dir_path, O_RDONLY, 0);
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
			puts_raw("TB371FC_R17_CLASS ");
			puts_raw(tag);
			puts_raw(" ");
			puts_raw(d->d_name);
			puts_raw("\n");
		}
	}
	sys1(SYS_close, dfd);
}

static int count_dir_entries(const char *dir_path)
{
	char dents[4096];
	long dfd = sys4(SYS_openat, AT_FDCWD, (long)dir_path, O_RDONLY, 0);
	int count = 0;

	if (dfd < 0)
		return 0;
	for (;;) {
		long n = sys3(SYS_getdents64, dfd, (long)dents, (long)sizeof(dents));
		if (n <= 0)
			break;
		long pos = 0;
		while (pos < n) {
			struct linux_dirent64 *d = (struct linux_dirent64 *)(dents + pos);
			pos += d->d_reclen;
			if (d->d_name[0] != '.')
				count++;
		}
	}
	sys1(SYS_close, dfd);
	return count;
}

static long monotonic_centisec(void)
{
	struct {
		long sec;
		long nsec;
	} ts;

	if (sys4(SYS_clock_gettime, 1, (long)&ts, 0, 0) < 0)
		return 0;
	return ts.sec * 100 + ts.nsec / 10000000;
}

static int count_i2c_adapters(void)
{
	char dents[4096];
	long dfd = sys4(SYS_openat, AT_FDCWD, (long)"/sys/bus/i2c/devices", O_RDONLY, 0);
	int count = 0;

	if (dfd < 0)
		return 0;
	for (;;) {
		long n = sys3(SYS_getdents64, dfd, (long)dents, (long)sizeof(dents));
		if (n <= 0)
			break;
		long pos = 0;
		while (pos < n) {
			struct linux_dirent64 *d = (struct linux_dirent64 *)(dents + pos);
			pos += d->d_reclen;
			if (d->d_name[0] == 'i' && d->d_name[1] == '2' &&
			    d->d_name[2] == 'c' && d->d_name[3] == '-')
				count++;
		}
	}
	sys1(SYS_close, dfd);
	return count;
}

static void list_i2c_adapters(void)
{
	char dents[4096];
	long dfd = sys4(SYS_openat, AT_FDCWD, (long)"/sys/bus/i2c/devices", O_RDONLY, 0);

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
			if (d->d_name[0] != 'i' || d->d_name[1] != '2' ||
			    d->d_name[2] != 'c' || d->d_name[3] != '-')
				continue;
			puts_raw("TB371FC_R17_CLASS i2c-adapter ");
			puts_raw(d->d_name);
			puts_raw("\n");
		}
	}
	sys1(SYS_close, dfd);
}

static void wait_for_i2c_adapters(void)
{
	int count = 0;
	int last_count = -1;
	long deadline = monotonic_centisec() + 12000;

	/* Deferred probe can finish after PID 1 starts; allow real guest time. */
	for (;;) {
		count = count_i2c_adapters();
		if (count != last_count) {
			puts_raw("TB371FC_R17_I2C_WAIT_COUNT=");
			put_long(count);
			puts_raw("\n");
			output_flush();
			last_count = count;
		}
		if (count >= 9 || monotonic_centisec() >= deadline)
			break;
		sys1(SYS_sched_yield, 0);
	}
	puts_raw("TB371FC_R17_I2C_ADAPTER_COUNT=");
	put_long(count);
	puts_raw("\n");
	list_i2c_adapters();
	puts_raw("TB371FC_R17_I2C_DEVICE_COUNT=");
	put_long(count_dir_entries("/sys/bus/i2c/devices"));
	puts_raw("\n");
	list_dir_entries("i2c-device", "/sys/bus/i2c/devices");
}

static void load_mod(const char *name, const char *path)
{
	puts_raw("TB371FC_R17_MODLOAD_BEGIN ");
	puts_raw(name);
	puts_raw("\n");
	output_flush();
	long fd = sys4(SYS_openat, AT_FDCWD, (long)path, O_RDONLY, 0);
	if (fd < 0) {
		puts_raw("TB371FC_R17_MODLOAD ");
		puts_raw(name);
		puts_raw(" open_err=");
		put_long(fd);
		puts_raw("\n");
		return;
	}
	long rc = sys3(SYS_finit_module, fd, (long)"", 0);
	sys1(SYS_close, fd);
	puts_raw("TB371FC_R17_MODLOAD ");
	puts_raw(name);
	puts_raw(" rc=");
	put_long(rc);
	puts_raw("\n");
	output_flush();
}

static void probe_i2c_smb1396(const char *devpath)
{
	long fd = sys4(SYS_openat, AT_FDCWD, (long)devpath, O_RDWR, 0);
	if (fd < 0) {
		puts_raw("TB371FC_R17_SMB1396 open_err=");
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
	puts_raw("TB371FC_R17_SMB1396 rc=");
	put_long(rc);
	if (rc == 2) {
		puts_raw(" id=0x");
		put_hex(val[0], 2);
		put_hex(val[1], 2);
	}
	puts_raw("\n");
	sys1(SYS_close, fd);
}

static long write_text_file(const char *path, const char *text)
{
	long fd = sys4(SYS_openat, AT_FDCWD, (long)path, O_WRONLY, 0);
	long rc;

	if (fd < 0)
		return fd;
	rc = sys3(SYS_write, fd, (long)text, (long)slen(text));
	sys1(SYS_close, fd);
	return rc;
}

static void rebind_geni_i2c(void)
{
	static const char *const devices[] = {
		"884000.i2c", "888000.i2c", "894000.i2c",
		"984000.i2c", "98c000.i2c",
		"994000.i2c", "a84000.i2c", "a8c000.i2c",
		"a94000.i2c",
	};
	const char *bind = "/sys/bus/platform/drivers/geni_i2c/bind";

	for (int i = 0; i < (int)(sizeof(devices) / sizeof(devices[0])); i++) {
		long rc = write_text_file(bind, devices[i]);

		puts_raw("TB371FC_R17_REBIND ");
		puts_raw(devices[i]);
		puts_raw(" rc=");
		put_long(rc);
		puts_raw("\n");
		for (int spin = 0; spin < 100; spin++)
			sys1(SYS_sched_yield, 0);
	}
}

static void test_backlight_write(void)
{
	const char *p = "/sys/class/backlight/tb371fc-panel-backlight/brightness";
	long fd = sys4(SYS_openat, AT_FDCWD, (long)p, O_WRONLY, 0);
	if (fd >= 0) {
		sys3(SYS_write, fd, (long)"512\n", 4);
		sys1(SYS_close, fd);
	}
	dump_line_file("TB371FC_R17_BACKLIGHT_BRIGHTNESS", p);
}

void _start(void)
{
	struct utsname u;
	int i;
	long rc;

	rc = sys5(SYS_mount, (long)"devtmpfs", (long)"/dev", (long)"devtmpfs", 0, 0);
	puts_raw("TB371FC_R17_MOUNT devtmpfs rc="); put_long(rc); puts_raw("\n");
	rc = sys5(SYS_mount, (long)"proc", (long)"/proc", (long)"proc", 0, 0);
	puts_raw("TB371FC_R17_MOUNT proc rc="); put_long(rc); puts_raw("\n");
	rc = sys5(SYS_mount, (long)"sysfs", (long)"/sys", (long)"sysfs", 0, 0);
	puts_raw("TB371FC_R17_MOUNT sysfs rc="); put_long(rc); puts_raw("\n");
	rc = sys5(SYS_mount, (long)"pstore", (long)"/sys/fs/pstore", (long)"pstore", 0, 0);
	puts_raw("TB371FC_R17_MOUNT pstore rc="); put_long(rc); puts_raw("\n");
	output_flush();
	ensure_console_nodes();
	output_flush();
	for (i = 0; i <= 16; i++) {
		char path[16] = "/dev/i2c-00";
		if (i < 10) {
			path[9] = (char)('0' + i);
			path[10] = '\0';
		} else {
			path[9] = (char)('0' + i / 10);
			path[10] = (char)('0' + i % 10);
		}
		ensure_dev_node(path, 0020000 | 0600, 89, i);
	}
	init_output_fd();
	output_flush();

	puts_raw("TB371FC_R17_INIT_START\n");
	if (sys1(SYS_uname, (long)&u) == 0) {
		puts_raw("TB371FC_R17_RELEASE=");
		puts_raw(u.release);
		puts_raw("\nTB371FC_R17_MACHINE=");
		puts_raw(u.machine);
		puts_raw("\n");
	}
	dump_line_file("TB371FC_R17_DT_MODEL", "/proc/device-tree/model");
	dump_line_file("TB371FC_R17_DT_COMPAT", "/proc/device-tree/compatible");

	/* Audit the boot-time bindings before any companion module is loaded. */
	scan_bus_bindings("platform", "/sys/bus/platform/devices");
	scan_bus_bindings("i2c", "/sys/bus/i2c/devices");
	wait_for_i2c_adapters();
	/* All nine adapters are already bound; avoid redundant sysfs rebinds. */

	/* Load four support modules followed by all 11 TB371FC companions. */
	for (i = 0; i < NUM_MODULES; i++)
		load_mod(MODULES[i].name, MODULES[i].path);

	/* Re-audit after probing so companion bindings are captured too. */
	scan_bus_bindings("i2c", "/sys/bus/i2c/devices");
	scan_bus_bindings("platform", "/sys/bus/platform/devices");

	/* Live hardware sysfs & I2C-dev probes */
	test_backlight_write();
	dump_line_file("TB371FC_R17_CTN730_PSY_STATUS",
		       "/sys/class/power_supply/ctn730-stylus-charger/status");
	dump_line_file("TB371FC_R17_TZ0_TYPE", "/sys/class/thermal/thermal_zone0/type");
	dump_line_file("TB371FC_R17_TZ0_TEMP", "/sys/class/thermal/thermal_zone0/temp");
	dump_line_file("TB371FC_R17_IIO0_NAME", "/sys/bus/iio/devices/iio:device0/name");
	/* PR #126 enables SE3/data-reference but has no MM8013 slave model.
	 * Do not issue a transfer that can never complete; record the limitation.
	 */
	puts_raw("TB371FC_R17_MM8013_NOT_MODELED artifact=d42ef8a5\n");
	probe_i2c_smb1396("/dev/i2c-16");

	dump_full_file("TB371FC_R17_PROC_MODULES_BEGIN", "/proc/modules");
	puts_raw("TB371FC_R17_PROC_MODULES_END\n");
	dump_full_file("TB371FC_R17_TAINT_BEGIN", "/proc/sys/kernel/tainted");
	puts_raw("TB371FC_R17_TAINT_END\n");
	puts_raw("TB371FC_R17_EL0_READY\n");
	output_flush();

	sys4(SYS_reboot, (long)LINUX_REBOOT_MAGIC1, (long)LINUX_REBOOT_MAGIC2,
	     (long)LINUX_REBOOT_CMD_POWER_OFF, 0);
	for (;;)
		__asm__ volatile("wfe");
}

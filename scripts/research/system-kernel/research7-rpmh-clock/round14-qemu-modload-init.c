/*
 * Freestanding static ARM64 PID 1 init for Round 14 live QEMU `-M virt`
 * verification of all 9 RSA-SHA512 signed TB371FC Linux 6.12.114 kernel
 * modules: load via `finit_module()`, audit `/proc/modules` and zero taint
 * (`/proc/sys/kernel/tainted == 0`), cleanly unload all 9 in reverse order
 * via `delete_module()`, re-audit empty `/proc/modules` + zero taint, and
 * execute clean PSCI power-off.
 */

typedef long ssize_t;
typedef unsigned long size_t;

#define SYS_openat        56
#define SYS_close         57
#define SYS_read          63
#define SYS_write         64
#define SYS_mount         40
#define SYS_delete_module 106
#define SYS_reboot        142
#define SYS_uname         160
#define SYS_finit_module  273

#define AT_FDCWD          (-100)
#define O_RDONLY          0
#define O_NONBLOCK        04000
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

struct mod_entry {
	const char *name;
	const char *path;
};

static const struct mod_entry MODULES[] = {
	/* Signed upstream core helper dependencies */
	{ "aux_bridge",            "/lib/modules/aux-bridge.ko" },
	{ "drm_display_helper",    "/lib/modules/drm_display_helper.ko" },
	{ "v4l2_cci",              "/lib/modules/v4l2-cci.ko" },
	/* All 9 signed TB371FC drivers (Round 11 core 5 + Round 12/13 closure 4) */
	{ "ps5169",                "/lib/modules/ps5169.ko" },
	{ "panel_novatek_nt36523", "/lib/modules/panel-novatek-nt36523.ko" },
	{ "tb371fc_ktz8866",       "/lib/modules/tb371fc-ktz8866.ko" },
	{ "nt36523_ts",            "/lib/modules/nt36523_ts.ko" },
	{ "snd_soc_tfa98xx",       "/lib/modules/snd-soc-tfa98xx.ko" },
	{ "ctn730_wlc",            "/lib/modules/ctn730-wlc.ko" },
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

static void puts_raw(const char *s)
{
	sys3(SYS_write, 1, (long)s, (long)slen(s));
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
		sys3(SYS_write, 1, (long)&buf[i], 1);
	}
}

static void load_mod(const char *name, const char *path)
{
	long fd = sys4(SYS_openat, AT_FDCWD, (long)path, O_RDONLY, 0);
	if (fd < 0) {
		puts_raw("TB371FC_R14_MODLOAD ");
		puts_raw(name);
		puts_raw(" open_err=");
		put_long(fd);
		puts_raw("\n");
		return;
	}
	long rc = sys3(SYS_finit_module, fd, (long)"", 0);
	sys1(SYS_close, fd);
	puts_raw("TB371FC_R14_MODLOAD ");
	puts_raw(name);
	puts_raw(" rc=");
	put_long(rc);
	puts_raw("\n");
}

static void unload_mod(const char *name)
{
	long rc = sys2(SYS_delete_module, (long)name, O_NONBLOCK);
	puts_raw("TB371FC_R14_MODUNLOAD ");
	puts_raw(name);
	puts_raw(" rc=");
	put_long(rc);
	puts_raw("\n");
}

static void dump_file(const char *tag, const char *path)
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
		sys3(SYS_write, 1, (long)buf, n);
	}
	sys1(SYS_close, fd);
}

void _start(void)
{
	struct utsname u;
	int i;

	sys5(SYS_mount, (long)"proc", (long)"/proc", (long)"proc", 0, 0);
	sys5(SYS_mount, (long)"sysfs", (long)"/sys", (long)"sysfs", 0, 0);

	puts_raw("TB371FC_R14_INIT_START\n");
	if (sys1(SYS_uname, (long)&u) == 0) {
		puts_raw("TB371FC_R14_RELEASE=");
		puts_raw(u.release);
		puts_raw("\nTB371FC_R14_MACHINE=");
		puts_raw(u.machine);
		puts_raw("\n");
	}

	for (i = 0; i < NUM_MODULES; i++)
		load_mod(MODULES[i].name, MODULES[i].path);

	dump_file("TB371FC_R14_PROC_MODULES_LOADED_BEGIN", "/proc/modules");
	puts_raw("TB371FC_R14_PROC_MODULES_LOADED_END\n");
	dump_file("TB371FC_R14_TAINT_LOADED_BEGIN", "/proc/sys/kernel/tainted");
	puts_raw("TB371FC_R14_TAINT_LOADED_END\n");

	for (i = NUM_MODULES - 1; i >= 0; i--)
		unload_mod(MODULES[i].name);

	dump_file("TB371FC_R14_PROC_MODULES_UNLOADED_BEGIN", "/proc/modules");
	puts_raw("TB371FC_R14_PROC_MODULES_UNLOADED_END\n");
	dump_file("TB371FC_R14_TAINT_FINAL_BEGIN", "/proc/sys/kernel/tainted");
	puts_raw("TB371FC_R14_TAINT_FINAL_END\n");
	puts_raw("TB371FC_R14_EL0_READY\n");

	sys4(SYS_reboot, (long)LINUX_REBOOT_MAGIC1, (long)LINUX_REBOOT_MAGIC2,
	     (long)LINUX_REBOOT_CMD_POWER_OFF, 0);
	for (;;)
		__asm__ volatile("wfe");
}

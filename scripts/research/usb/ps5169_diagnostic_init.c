// SPDX-License-Identifier: GPL-2.0-only
/*
 * Finite PS5169 native-kernel diagnostic. This is an initramfs experiment,
 * not the Fedora production init or a physical-device deployment helper.
 */
#define _GNU_SOURCE
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <stdarg.h>
#include <stdio.h>
#include <string.h>
#include <sys/mount.h>
#include <sys/syscall.h>
#include <sys/utsname.h>
#include <time.h>
#include <unistd.h>

#define RELEASE "6.12.114-tb371fc-research7-rpmh-clock"
#define MODULES "/lib/modules/" RELEASE "/"
static int log_fd = -1;

static void report(const char *format, ...)
{
    char text[1024];
    va_list ap;
    va_start(ap, format);
    vsnprintf(text, sizeof(text), format, ap);
    va_end(ap);
    if (log_fd >= 0)
        dprintf(log_fd, "<6>tb371fc-ps5169: %s\n", text);
    else
        dprintf(2, "tb371fc-ps5169: %s\n", text);
}

static void show_file(const char *path)
{
    char line[512];
    FILE *file = fopen(path, "r");
    if (!file) {
        report("read %s errno=%d", path, errno);
        return;
    }
    for (unsigned count = 0; count < 32 && fgets(line, sizeof(line), file); count++) {
        line[strcspn(line, "\n")] = 0;
        report("%s: %s", path, line);
    }
    fclose(file);
}

static int load_module(const char *name)
{
    char path[512];
    snprintf(path, sizeof(path), "%s%s", MODULES, name);
    int fd = open(path, O_RDONLY | O_CLOEXEC);
    if (fd < 0) {
        report("open module %s errno=%d", name, errno);
        return -errno;
    }
    int result = syscall(SYS_finit_module, fd, "", 0);
    int error = result ? errno : 0;
    close(fd);
    report("finit_module %s result=%d errno=%d", name, result, error);
    return error ? -error : 0;
}

static unsigned show_i2c(void)
{
    DIR *directory = opendir("/sys/bus/i2c/devices");
    unsigned bound = 0;
    struct dirent *entry;
    if (!directory) {
        report("i2c directory errno=%d", errno);
        return 0;
    }
    while ((entry = readdir(directory))) {
        char path[512], target[512], name[128] = "";
        if (entry->d_name[0] == '.')
            continue;
        snprintf(path, sizeof(path), "/sys/bus/i2c/devices/%s/name", entry->d_name);
        FILE *file = fopen(path, "r");
        if (file) {
            if (fgets(name, sizeof(name), file))
                name[strcspn(name, "\n")] = 0;
            fclose(file);
        }
        snprintf(path, sizeof(path), "/sys/bus/i2c/devices/%s/driver", entry->d_name);
        ssize_t size = readlink(path, target, sizeof(target) - 1);
        if (size >= 0)
            target[size] = 0;
        else
            snprintf(target, sizeof(target), "(unbound,errno=%d)", errno);
        if (strstr(target, "/ps5169"))
            bound++;
        report("i2c %s name=%s driver=%s", entry->d_name, name, target);
    }
    closedir(directory);
    return bound;
}

int main(void)
{
    struct utsname info;
    static const char *suppliers[] = {
        "kernel/drivers/regulator/qcom-rpmh-regulator.ko",
        "kernel/drivers/interconnect/qcom/icc-bcm-voter.ko",
        "kernel/drivers/interconnect/qcom/interconnect_qcom.ko",
        "kernel/drivers/interconnect/qcom/icc-rpmh.ko",
        "kernel/drivers/interconnect/qcom/qnoc-sm8250.ko",
    };
    mount("devtmpfs", "/dev", "devtmpfs", 0, "");
    log_fd = open("/dev/kmsg", O_WRONLY | O_CLOEXEC);
    report("diagnostic init entered");
    if (mount("proc", "/proc", "proc", 0, ""))
        report("proc mount errno=%d", errno);
    if (mount("sysfs", "/sys", "sysfs", 0, ""))
        report("sysfs mount errno=%d", errno);
    if (uname(&info) == 0)
        report("kernel_release=%s", info.release);
    show_file("/proc/cmdline");
    unsigned supplier_errors = 0;
    for (unsigned i = 0; i < sizeof(suppliers) / sizeof(suppliers[0]); i++)
        supplier_errors += load_module(suppliers[i]) != 0;
    int ps_result = load_module("extra/ps5169.ko");
    struct timespec delay = { .tv_sec = 1 };
    for (unsigned i = 0; i < 20; i++)
        nanosleep(&delay, NULL);
    unsigned bound = show_i2c();
    if (mount("debugfs", "/sys/kernel/debug", "debugfs", 0, ""))
        report("debugfs mount errno=%d", errno);
    show_file("/sys/kernel/debug/devices_deferred");
    show_file("/proc/modules");
    report("PS5169_NATIVE_DIAGNOSTIC_DONE bound=%u module_result=%d supplier_errors=%u",
           bound, ps_result, supplier_errors);
    for (;;)
        nanosleep(&delay, NULL);
}

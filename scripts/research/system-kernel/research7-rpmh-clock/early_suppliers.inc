/* SPDX-License-Identifier: GPL-2.0-only */
/* Normal signed-module loading after policy/relabel and before systemd. */
#include <signal.h>
#include <sys/utsname.h>
#include <sys/wait.h>
#include <time.h>

#define SUPPLIER_MARKER "TB371FC_EARLY_SUPPLIERS_V1"
#define KMOD "/usr/bin/kmod"

static double supplier_seconds(void)
{
        struct timespec now;
        if (clock_gettime(CLOCK_MONOTONIC, &now) != 0)
                fail("supplier-clock");
        return now.tv_sec + now.tv_nsec / 1000000000.0;
}

static void supplier_report(const char *message)
{
        int saved = errno;
        fputs(message, stderr);
        /* The early console may not have a UART yet. This extra evidence sink
         * is best-effort and must not decide whether loading succeeded. */
        int fd = open("/dev/kmsg", O_WRONLY | O_CLOEXEC | O_NOFOLLOW | O_NONBLOCK);
        if (fd >= 0) {
                int written = dprintf(fd, "<6>%s", message);
                (void)written;
                (void)close(fd);
        }
        errno = saved;
}

static void load_early_suppliers(struct selinux_api *api,
                                 struct selabel_handle *labels)
{
        static const char native[] = "lenovo,tb371fc\0qcom,sm8250\0";
        static const char virt[] = "linux,dummy-virt\0";
        char compatible[sizeof(native) + sizeof(virt)] = {0};
        char message[256];
        struct utsname uts;
        struct stat st;
        int fd, status;
        ssize_t length;
        pid_t child, result;
        double started;
        struct timespec pause = { .tv_sec = 0, .tv_nsec = 10000000 };

        phase = "early-suppliers-board";
        fd = open("/sys/firmware/devicetree/base/compatible",
                  O_RDONLY | O_CLOEXEC | O_NOFOLLOW);
        if (fd < 0)
                fail("supplier-compatible-open");
        do {
                length = read(fd, compatible, sizeof(compatible));
        } while (length < 0 && errno == EINTR);
        if (close(fd) != 0)
                fail("supplier-compatible-close");
        if (length == (ssize_t)(sizeof(virt) - 1) &&
            memcmp(compatible, virt, sizeof(virt) - 1) == 0) {
                fprintf(stderr, SUPPLIER_MARKER " SKIP compatible=linux,dummy-virt\n");
                return;
        }
        if (length != (ssize_t)(sizeof(native) - 1) ||
            memcmp(compatible, native, sizeof(native) - 1) != 0)
                fail("supplier-compatible-mismatch");
        if (uname(&uts) != 0 ||
            strcmp(uts.release, "6.12.114-tb371fc-research7-rpmh-clock") != 0 ||
            strcmp(uts.machine, "aarch64") != 0)
                fail("supplier-kernel-mismatch");
        if (lstat(KMOD, &st) != 0 || !S_ISREG(st.st_mode) ||
            (st.st_mode & 0111) == 0 || api->getenforce() != 1)
                fail("supplier-kmod-or-enforcing");
        check_file_label(api, labels, KMOD, "kmod_exec_t", true);
        phase = "early-suppliers-load";
        started = supplier_seconds();
        snprintf(message, sizeof(message),
                 SUPPLIER_MARKER " BEGIN uptime=%.6f enforcing=1\n", started);
        supplier_report(message);
        fflush(NULL);
        child = fork();
        if (child < 0)
                fail("supplier-fork");
        if (child == 0) {
                /* No shell, force flag, or install-command substitution. Kmod
                 * resolves the actual signed modules.dep/modules.builtin set.
                 * qnoc_sm8250 is builtin in the 80-module console kernel. */
                /* Kmod selects the compatibility applet from argv[0];
                 * 'kmod modprobe' is not a supported subcommand. */
                char *const args[] = {"modprobe", "--ignore-install", "--all",
                        "qcom_rpmh_regulator", "qnoc_sm8250", "dispcc_sm8250", NULL};
                execv(KMOD, args);
                _exit(127);
        }
        for (;;) {
                result = waitpid(child, &status, WNOHANG);
                if (result == child)
                        break;
                if (result < 0 && errno != EINTR)
                        fail("supplier-wait");
                if (supplier_seconds() - started >= 20.0) {
                        if (kill(child, SIGKILL) != 0 && errno != ESRCH)
                                fail("supplier-timeout-kill");
                        do {
                                result = waitpid(child, &status, 0);
                        } while (result < 0 && errno == EINTR);
                        fail("supplier-timeout");
                }
                nanosleep(&pause, NULL);
        }
        if (!WIFEXITED(status) || WEXITSTATUS(status) != 0) {
                snprintf(message, sizeof(message), SUPPLIER_MARKER
                         " CHILD_FAILED wait_status=%d exit_code=%d signal=%d\n",
                         status, WIFEXITED(status) ? WEXITSTATUS(status) : -1,
                         WIFSIGNALED(status) ? WTERMSIG(status) : 0);
                supplier_report(message);
                fail("supplier-kmod-failed");
        }
        if (api->getenforce() != 1)
                fail("supplier-enforcing-changed");
        snprintf(message, sizeof(message),
                 SUPPLIER_MARKER " COMPLETE uptime=%.6f kmod_exit=0 enforcing=1\n",
                 supplier_seconds());
        supplier_report(message);
}

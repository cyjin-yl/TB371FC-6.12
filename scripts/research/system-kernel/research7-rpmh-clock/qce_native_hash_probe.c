/* SPDX-License-Identifier: GPL-2.0-only */
/*
 * Standalone AArch64 native QCE AF_ALG probe. Not called by the old PID1.
 * Fixed Linux v6.12.114 contracts and limits are in README-qce-native-hash-probe.md.
 * No module loader, software algorithm fallback, MMIO, or guest deadline claim.
 */
typedef unsigned char u8;
typedef unsigned short u16;
typedef unsigned int u32;
typedef unsigned long u64;
typedef unsigned long usize;
_Static_assert(sizeof(long) == 8 && sizeof(void *) == 8, "AArch64 LP64 required");

#define AT_FDCWD (-100)
#define O_CLOEXEC 02000000
#define AF_ALG 38
#define SOCK_SEQPACKET 5
#define SOL_ALG 279
#define ALG_SET_KEY 1
#define DRIVER_ONLY 0x1000
#define EINTR 4
#define MARKER "TB371FC_QCE_NATIVE_HASH_V1 "
#define PROC_LIMIT (256 * 1024)

enum {
    NR_OPENAT = 56, NR_CLOSE = 57, NR_READ = 63, NR_WRITE = 64,
    NR_READLINKAT = 78, NR_EXIT_GROUP = 94, NR_CLOCK_GETTIME = 113,
    NR_GETPID = 172, NR_GETPPID = 173, NR_SOCKET = 198, NR_BIND = 200,
    NR_ACCEPT = 202, NR_SENDTO = 206, NR_RECVFROM = 207,
    NR_SETSOCKOPT = 208, NR_CLONE = 220, NR_WAIT4 = 260
};

static long syscall6(long n, long a, long b, long c, long d, long e, long f)
{
    register long x0 __asm__("x0") = a;
    register long x1 __asm__("x1") = b;
    register long x2 __asm__("x2") = c;
    register long x3 __asm__("x3") = d;
    register long x4 __asm__("x4") = e;
    register long x5 __asm__("x5") = f;
    register long x8 __asm__("x8") = n;
    __asm__ volatile("svc 0" : "+r"(x0) : "r"(x1), "r"(x2), "r"(x3),
                     "r"(x4), "r"(x5), "r"(x8) : "memory", "cc");
    return x0;
}

__attribute__((noreturn)) static void exit_now(long status)
{
    syscall6(NR_EXIT_GROUP, status, 0, 0, 0, 0, 0);
    for (;;) { }
}

static usize length(const char *s)
{
    usize n = 0;
    while (s[n]) {
        n++;
    }
    return n;
}

static int equal_n(const char *a, usize na, const char *b, usize nb)
{
    if (na != nb) {
        return 0;
    }
    for (usize i = 0; i < na; i++) {
        if (a[i] != b[i]) {
            return 0;
        }
    }
    return 1;
}

static int equal(const char *a, const char *b)
{
    return equal_n(a, length(a), b, length(b));
}

static int copy_string(char *out, usize cap, const char *s)
{
    usize n = length(s);
    if (n >= cap) {
        return 0;
    }
    for (usize i = 0; i <= n; i++) {
        out[i] = s[i];
    }
    return 1;
}

/* Single complete write, under 768 bytes, preserves one /dev/kmsg record. */
static long log_fd = -1;
static char line[768];
static usize used;
static int line_ok;

static void append(const char *s)
{
    usize n = length(s);
    if (!line_ok || used + n >= sizeof(line)) {
        line_ok = 0;
        return;
    }
    for (usize i = 0; i < n; i++) {
        line[used++] = s[i];
    }
    line[used] = 0;
}

static void number(u64 n)
{
    char digits[24];
    unsigned count = 0;
    do {
        digits[count++] = (char)('0' + n % 10);
        n /= 10;
    } while (n);
    while (count) {
        char one[2];
        one[0] = digits[--count];
        one[1] = 0;
        append(one);
    }
}

static void signed_number(long n)
{
    if (n < 0) {
        append("-");
        number((u64)(-(n + 1)) + 1);
    } else {
        number((u64)n);
    }
}

static void start(const char *record)
{
    used = 0;
    line_ok = 1;
    append(MARKER "record=");
    append(record);
}

static void field(const char *key, const char *value)
{
    append(" ");
    append(key);
    append("=");
    append(value);
}

static void integer(const char *key, long n)
{
    append(" ");
    append(key);
    append("=");
    signed_number(n);
}

static void unsigned_integer(const char *key, u64 n)
{
    append(" ");
    append(key);
    append("=");
    number(n);
}

static void emit(void)
{
    append("\n");
    if (!line_ok || syscall6(NR_WRITE, log_fd, (long)line, (long)used, 0, 0, 0) !=
                    (long)used) {
        exit_now(2);
    }
}

static int failed(const char *stage, long rc)
{
    start("failure");
    field("stage", stage);
    integer("rc", rc);
    integer("errno", rc < 0 && rc >= -4095 ? -rc : 0);
    emit();
    return 0;
}

static int read_all(const char *path, char *out, usize capacity, usize *size,
                    const char *stage)
{
    long fd = syscall6(NR_OPENAT, AT_FDCWD, (long)path, O_CLOEXEC, 0, 0, 0);
    usize n = 0;
    long error = 0;
    int over_budget = 0;
    if (fd < 0) {
        return failed(stage, fd);
    }
    while (n <= capacity) {
        long rc = syscall6(NR_READ, fd, (long)(out + n),
                           (long)(capacity + 1 - n), 0, 0, 0);
        if (rc == -EINTR) {
            continue;
        }
        if (rc < 0) {
            error = rc;
            break;
        }
        if (!rc) {
            break;
        }
        n += (usize)rc;
        if (n > capacity) {
            over_budget = 1;
            break;
        }
    }
    long closed = syscall6(NR_CLOSE, fd, 0, 0, 0, 0, 0);
    if (error) {
        return failed(stage, error);
    }
    if (closed) {
        return failed("identity_close", closed);
    }
    if (over_budget) {
        return failed("identity_budget", 0);
    }
    out[n] = 0;
    *size = n;
    return 1;
}

/* Resolve one sysfs link against its already resolved physical parent. */
static int resolve_link(const char *path, char *out, const char *stage)
{
    char target[512], joined[1024];
    usize cuts[128], levels = 0, j = 0, n;
    long rc = syscall6(NR_READLINKAT, AT_FDCWD, (long)path, (long)target,
                       sizeof(target) - 1, 0, 0);
    if (rc < 0) {
        return failed(stage, rc);
    }
    if (!rc || rc >= (long)sizeof(target) - 1) {
        return failed(stage, 0);
    }
    target[rc] = 0;
    if (target[0] != '/') {
        n = length(path);
        while (n && path[n - 1] != '/') {
            n--;
        }
        if (!n || n + (usize)rc >= sizeof(joined)) {
            return failed(stage, 0);
        }
        for (usize i = 0; i < n; i++) {
            joined[j++] = path[i];
        }
    }
    for (usize i = 0; i < (usize)rc; i++) {
        joined[j++] = target[i];
    }
    joined[j] = 0;
    if (joined[0] != '/') {
        return failed(stage, 0);
    }
    n = 1;
    out[0] = '/';
    for (usize i = 1; i < j;) {
        usize begin = i;
        while (i < j && joined[i] != '/') {
            i++;
        }
        usize width = i - begin;
        if (!width || (width == 1 && joined[begin] == '.')) {
            i++;
            continue;
        }
        if (width == 2 && joined[begin] == '.' && joined[begin + 1] == '.') {
            if (!levels) {
                return failed(stage, 0);
            }
            n = cuts[--levels];
        } else {
            if (levels == 128 || n + width + 1 >= 512) {
                return failed(stage, 0);
            }
            cuts[levels++] = n;
            if (n > 1) {
                out[n++] = '/';
            }
            for (usize k = 0; k < width; k++) {
                out[n++] = joined[begin + k];
            }
        }
        i++;
    }
    out[n] = 0;
    return 1;
}

static int join_path(char *out, const char *base, const char *suffix)
{
    usize a = length(base), b = length(suffix);
    if (a + b >= 512) {
        return failed("identity_path", 0);
    }
    for (usize i = 0; i < a; i++) {
        out[i] = base[i];
    }
    for (usize i = 0; i <= b; i++) {
        out[a + i] = suffix[i];
    }
    return 1;
}

static int module_identity(void)
{
    static const char compatible[] =
        "qcom,sm8250-qce\0qcom,sm8150-qce\0qcom,qce\0";
    char physical[512], path[512], resolved[512], data[257];
    usize bytes;
    if (!read_all("/sys/module/qcrypto/initstate", data, 256, &bytes, "module_live")) {
        return 0;
    }
    if (!equal_n(data, bytes, "live\n", 5)) {
        return failed("module_live_value", 0);
    }
    if (!resolve_link("/sys/bus/platform/devices/1dfa000.crypto", physical,
                      "device_link")) {
        return 0;
    }
    usize n = length(physical);
    if (n < 26 || !equal_n(physical, 13, "/sys/devices/", 13) ||
        !equal_n(physical + n - 15, 15, "/1dfa000.crypto", 15)) {
        return failed("device_parent", 0);
    }
    if (!join_path(path, physical, "/driver") ||
        !resolve_link(path, resolved, "driver_link")) {
        return 0;
    }
    if (!equal(resolved, "/sys/bus/platform/drivers/qcrypto")) {
        return failed("driver_value", 0);
    }
    if (!resolve_link("/sys/bus/platform/drivers/qcrypto/module", resolved,
                      "driver_module")) {
        return 0;
    }
    if (!equal(resolved, "/sys/module/qcrypto")) {
        return failed("module_owner", 0);
    }
    if (!join_path(path, physical, "/of_node") ||
        !resolve_link(path, resolved, "of_link")) {
        return 0;
    }
    if (!equal(resolved, "/sys/firmware/devicetree/base/soc@0/crypto@1dfa000")) {
        return failed("of_value", 0);
    }
    if (!join_path(path, resolved, "/compatible") ||
        !read_all(path, data, 256, &bytes, "of_compatible")) {
        return 0;
    }
    if (!equal_n(data, bytes, compatible, sizeof(compatible) - 1)) {
        return failed("of_compatible_value", 0);
    }
    start("module");
    field("name", "qcrypto");
    field("state", "live");
    field("driver", "qcrypto");
    field("device", "1dfa000.crypto");
    field("of", "/soc@0/crypto@1dfa000");
    emit();
    return 1;
}

static char proc_bytes[PROC_LIMIT + 2];
static const char *const proc_keys[7] = {
    "name", "driver", "module", "type", "async", "blocksize", "digestsize"
};
static const char *const driver_names[3] = {
    "sha256-qce", "hmac-sha256-qce", "hmac-sha256-qce"
};

struct proc_field {
    unsigned count;
    unsigned oversized;
    char value[96];
};

static struct proc_field proc_fields[7];
static unsigned proc_selected;

static void reset_proc_fields(void)
{
    proc_selected = 0;
    for (unsigned i = 0; i < 7; i++) {
        proc_fields[i].count = 0;
        proc_fields[i].oversized = 0;
        proc_fields[i].value[0] = 0;
    }
}

static int inspect_proc_record(unsigned found[2])
{
    int selected = proc_selected == 1 ? 0 : proc_selected == 2 ? 1 : -1;
    if (!proc_selected) {
        return 1;
    }
    if (selected < 0) {
        return failed("algorithm_driver_duplicate", 0);
    }
    for (unsigned i = 0; i < 7; i++) {
        if (proc_fields[i].count != 1 || proc_fields[i].oversized) {
            return failed("algorithm_fields", 0);
        }
    }
    if (!equal(proc_fields[0].value, selected ? "hmac(sha256)" : "sha256") ||
        !equal(proc_fields[2].value, "qcrypto") ||
        !equal(proc_fields[3].value, "ahash") ||
        !equal(proc_fields[4].value, "yes") ||
        !equal(proc_fields[5].value, "64") ||
        !equal(proc_fields[6].value, "32") || ++found[selected] != 1) {
        return failed("algorithm_identity", 0);
    }
    return 1;
}

static int algorithm_identity(void)
{
    usize bytes;
    unsigned found[2];
    found[0] = found[1] = 0;
    if (!read_all("/proc/crypto", proc_bytes, PROC_LIMIT, &bytes, "proc_crypto")) {
        return 0;
    }
    if (!bytes || proc_bytes[bytes - 1] != '\n') {
        return failed("proc_crypto_complete", 0);
    }
    reset_proc_fields();
    for (usize p = 0; p < bytes;) {
        usize begin = p;
        while (p < bytes && proc_bytes[p] != '\n') {
            p++;
        }
        usize end = p++;
        if (end == begin) {
            if (!inspect_proc_record(found)) {
                return 0;
            }
            reset_proc_fields();
            continue;
        }
        usize colon = begin;
        while (colon < end && proc_bytes[colon] != ':') {
            colon++;
        }
        if (colon == end) {
            continue;
        }
        usize key_end = colon, value_begin = colon + 1, value_end = end;
        while (key_end > begin && (proc_bytes[key_end - 1] == ' ' ||
                                  proc_bytes[key_end - 1] == '\t')) {
            key_end--;
        }
        while (value_begin < end && (proc_bytes[value_begin] == ' ' ||
                                    proc_bytes[value_begin] == '\t')) {
            value_begin++;
        }
        while (value_end > value_begin && (proc_bytes[value_end - 1] == ' ' ||
                                           proc_bytes[value_end - 1] == '\t')) {
            value_end--;
        }
        for (unsigned i = 0; i < 7; i++) {
            if (!equal_n(proc_bytes + begin, key_end - begin,
                         proc_keys[i], length(proc_keys[i]))) {
                continue;
            }
            struct proc_field *f = &proc_fields[i];
            usize size = value_end - value_begin;
            f->count++;
            if (size >= sizeof(f->value)) {
                f->oversized = 1;
                continue;
            }
            for (usize k = 0; k < size; k++) {
                f->value[k] = proc_bytes[value_begin + k];
            }
            f->value[size] = 0;
            if (i == 1) {
                if (equal(f->value, driver_names[0])) {
                    proc_selected |= 1;
                } else if (equal(f->value, driver_names[1])) {
                    proc_selected |= 2;
                }
            }
        }
    }
    if (!inspect_proc_record(found)) {
        return 0;
    }
    if (found[0] != 1 || found[1] != 1) {
        return failed("algorithm_inventory", 0);
    }
    for (unsigned i = 0; i < 2; i++) {
        start("algorithm");
        unsigned_integer("index", i);
        field("driver", driver_names[i]);
        field("name", i ? "hmac(sha256)" : "sha256");
        field("module", "qcrypto");
        field("type", "ahash");
        integer("async", 1);
        integer("digest_bytes", 32);
        integer("block_bytes", 64);
        emit();
    }
    return 1;
}

struct timespec64 { long sec, nsec; };
static int monotonic(u64 *value)
{
    struct timespec64 t;
    long rc = syscall6(NR_CLOCK_GETTIME, 1, (long)&t, 0, 0, 0, 0);
    if (rc || t.sec < 0 || t.nsec < 0 || t.nsec >= 1000000000L ||
        (u64)t.sec > (~(u64)0 - (u64)t.nsec) / 1000000000UL) {
        return failed("clock_monotonic", rc);
    }
    *value = (u64)t.sec * 1000000000UL + (u64)t.nsec;
    return 1;
}

static int invoke(unsigned index, const char *stage, long nr,
                  long a, long b, long c, long d, long e, long f, long *result)
{
    u64 before, after;
    if (!monotonic(&before)) {
        return 0;
    }
    start("syscall_begin");
    unsigned_integer("case", index);
    field("stage", stage);
    unsigned_integer("at_ns", before);
    emit();
    *result = syscall6(nr, a, b, c, d, e, f);
    if (!monotonic(&after)) {
        return 0;
    }
    if (after < before) {
        return failed("clock_backwards", 0);
    }
    start("syscall_end");
    unsigned_integer("case", index);
    field("stage", stage);
    integer("rc", *result);
    integer("errno", *result < 0 && *result >= -4095 ? -*result : 0);
    unsigned_integer("elapsed_ns", after - before);
    emit();
    return 1;
}

struct sockaddr_alg {
    u16 family;
    u8 type[14];
    u32 feature;
    u32 mask;
    u8 name[64];
};
_Static_assert(sizeof(struct sockaddr_alg) == 88, "fixed if_alg ABI");

static struct sockaddr_alg address;
static u8 message_buffer[4096] __attribute__((aligned(4096)));
static u8 key_buffer[131];
static u8 digest_buffer[32];
static const char *const messages[3] = {
    "abc", "what do ya want for nothing?",
    "Test Using Larger Than Block-Size Key - Hash Key First"
};
static const char *const expected_hex[3] = {
    "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad",
    "5bdcc146bf60754e6a042426089575c75a003f089d2739839dec58b964ec3843",
    "60e431591ee0b67f0d8a26aacbf5b77f8e0bc6213728c5140546040f0ee37f54"
};

static void cleanup_fd(long *fd, const char *role)
{
    if (*fd >= 0) {
        long rc = syscall6(NR_CLOSE, *fd, 0, 0, 0, 0, 0);
        *fd = -1;
        start("cleanup");
        field("role", role);
        integer("rc", rc);
        integer("errno", rc < 0 && rc >= -4095 ? -rc : 0);
        emit();
    }
}

static int one_case(unsigned index)
{
    static const char digits[] = "0123456789abcdef";
    char hex[65];
    long transform = -1, operation = -1, rc;
    usize bytes = length(messages[index]);
    unsigned key_bytes = index == 0 ? 0 : index == 1 ? 4 : 131;
    int ok = 0;
    volatile u8 *clear = (volatile u8 *)&address;
    for (usize i = 0; i < sizeof(address); i++) {
        clear[i] = 0;
    }
    address.family = AF_ALG;
    address.feature = address.mask = DRIVER_ONLY;
    copy_string((char *)address.type, sizeof(address.type), "hash");
    copy_string((char *)address.name, sizeof(address.name), driver_names[index]);
    for (usize i = 0; i < bytes; i++) {
        message_buffer[i] = (u8)messages[index][i];
    }
    for (usize i = 0; i < key_bytes; i++) {
        key_buffer[i] = index == 1 ? (u8)"Jefe"[i] : 0xaa;
    }
    start("case");
    unsigned_integer("index", index);
    field("driver", driver_names[index]);
    unsigned_integer("key_bytes", key_bytes);
    unsigned_integer("message_bytes", bytes);
    integer("salg_feature", DRIVER_ONLY);
    integer("salg_mask", DRIVER_ONLY);
    integer("send_flags", 0);
    emit();
    if (!invoke(index, "socket", NR_SOCKET, AF_ALG,
                SOCK_SEQPACKET | O_CLOEXEC, 0, 0, 0, 0, &rc)) {
        goto out;
    }
    if (rc < 0) {
        failed("socket", rc);
        goto out;
    }
    transform = rc;
    if (!invoke(index, "bind", NR_BIND, transform, (long)&address,
                sizeof(address), 0, 0, 0, &rc)) {
        goto out;
    }
    if (rc != 0) {
        failed("bind", rc);
        goto out;
    }
    if (key_bytes) {
        if (!invoke(index, "setkey", NR_SETSOCKOPT, transform,
                    SOL_ALG, ALG_SET_KEY, (long)key_buffer, key_bytes, 0, &rc)) {
            goto out;
        }
        if (rc != 0) {
            failed("setkey", rc);
            goto out;
        }
    }
    if (!invoke(index, "accept", NR_ACCEPT, transform, 0, 0, 0, 0, 0, &rc)) {
        goto out;
    }
    if (rc < 0) {
        failed("accept", rc);
        goto out;
    }
    operation = rc;
    /* Exactly one small, page-contained send, no MSG_MORE and no send retry. */
    if (!invoke(index, "send", NR_SENDTO, operation, (long)message_buffer,
                bytes, 0, 0, 0, &rc)) {
        goto out;
    }
    if (rc != (long)bytes) {
        failed("send", rc);
        goto out;
    }
    if (!invoke(index, "recv", NR_RECVFROM, operation, (long)digest_buffer,
                sizeof(digest_buffer), 0, 0, 0, &rc)) {
        goto out;
    }
    if (rc != 32) {
        failed("recv", rc);
        goto out;
    }
    for (unsigned i = 0; i < 32; i++) {
        hex[i * 2] = digits[digest_buffer[i] >> 4];
        hex[i * 2 + 1] = digits[digest_buffer[i] & 15];
    }
    hex[64] = 0;
    int match = equal(hex, expected_hex[index]);
    start("digest");
    unsigned_integer("case", index);
    field("actual", hex);
    field("expected", expected_hex[index]);
    integer("match", match);
    emit();
    if (!match) {
        failed("digest_mismatch", 0);
        goto out;
    }
    long closing = operation;
    operation = -1;
    if (!invoke(index, "close_operation", NR_CLOSE, closing, 0, 0, 0, 0, 0, &rc)) {
        goto out;
    }
    if (rc != 0) {
        failed("close_operation", rc);
        goto out;
    }
    closing = transform;
    transform = -1;
    if (!invoke(index, "close_transform", NR_CLOSE, closing, 0, 0, 0, 0, 0, &rc)) {
        goto out;
    }
    if (rc != 0) {
        failed("close_transform", rc);
        goto out;
    }
    ok = 1;
out:
    cleanup_fd(&operation, "operation");
    cleanup_fd(&transform, "transform");
    return ok;
}

static int worker(void)
{
    long pid = syscall6(NR_GETPID, 0, 0, 0, 0, 0, 0);
    long parent = syscall6(NR_GETPPID, 0, 0, 0, 0, 0, 0);
    if (pid <= 0 || parent <= 0) {
        failed("worker_pid", pid <= 0 ? pid : parent);
        return 1;
    }
    start("worker");
    integer("pid", pid);
    integer("parent_pid", parent);
    emit();
    start("phase");
    field("stage", "identity");
    emit();
    if (!module_identity() || !algorithm_identity()) {
        return 1;
    }
    for (unsigned i = 0; i < 3; i++) {
        if (!one_case(i)) {
            return 1;
        }
    }
    return 0;
}

__attribute__((noreturn)) void _start(void)
{
    long parent = syscall6(NR_GETPID, 0, 0, 0, 0, 0, 0);
    log_fd = syscall6(NR_OPENAT, AT_FDCWD, (long)"/dev/kmsg",
                      1 | O_CLOEXEC, 0, 0, 0);
    if (log_fd < 0 || parent <= 0) {
        long actual_error = log_fd < 0 ? log_fd : parent;
        log_fd = 2;
        failed("start", actual_error);
        exit_now(2);
    }
    start("start");
    integer("parent_pid", parent);
    integer("cases", 3);
    integer("required_outer_qemu_timeout_seconds", 600);
    integer("local_deadline_enforced", 0);
    emit();
    /* One owned process, fork semantics: SIGCHLD, no shared VM or stack. */
    long child = syscall6(NR_CLONE, 17, 0, 0, 0, 0, 0);
    if (child < 0) {
        failed("clone", child);
        exit_now(1);
    }
    if (!child) {
        int code = worker();
        start("worker_end");
        integer("exit_code", code);
        emit();
        exit_now(code);
    }
    int status;
    long waited;
    unsigned interruptions = 0;
    do {
        waited = syscall6(NR_WAIT4, child, (long)&status, 0, 0, 0, 0);
        if (waited == -EINTR) {
            interruptions++;
        }
    } while (waited == -EINTR);
    if (waited != child) {
        failed("wait4", waited);
        exit_now(1);
    }
    int exited = (status & 0x7f) == 0;
    int code = exited ? (status >> 8) & 0xff : -1;
    int signal = exited ? 0 : status & 0x7f;
    start("process");
    integer("pid", child);
    integer("wait_result", waited);
    integer("wait_status", status);
    integer("exited", exited);
    integer("exit_code", code);
    integer("signal", signal);
    unsigned_integer("wait_eintr_retries", interruptions);
    emit();
    start("end");
    integer("exit_code", exited && code == 0 ? 0 : 1);
    emit();
    exit_now(exited && code == 0 ? 0 : 1);
}

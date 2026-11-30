/* SPDX-License-Identifier: GPL-2.0-only */
/* Actual driver functions below; GPIO/regulator, regmap and devres are mocks. */
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <errno.h>
#include <stdarg.h>
#define BIT(n) (1U << (n))
#define GENMASK(h, l) (((1U << ((h) + 1)) - 1) & ~((1U << (l)) - 1))
#define GFP_KERNEL 0
#define BACKLIGHT_RAW 0
#define BACKLIGHT_SCALE_LINEAR 0
#define BL_CORE_SUSPENDRESUME 1
#define EPROBE_DEFER 517
#define ERR_PTR(n) ((void *)(intptr_t)(n))
#define PTR_ERR(p) ((int)(intptr_t)(p))
#define IS_ERR(p) ((uintptr_t)(p) >= (uintptr_t)-4095)
struct i2c_client;
struct backlight_device;
struct device {
    struct device *parent;
    struct i2c_client *client;
    void *allocation;
    struct backlight_device *backlight;
    bool primary, supplier_present, held;
    int supplier_error, registration_error, reports, last_error, enables;
    unsigned long acquired_at, first_write_at;
};
struct regmap { struct device *dev; int attempts, writes, fail_at; unsigned int regs[256]; };
struct i2c_client { struct device dev; struct regmap map; void *data; };
struct regmap_config { int reg_bits, val_bits, max_register; };
struct backlight_properties { int type; unsigned int max_brightness, brightness; int scale; };
struct backlight_device { struct device dev; struct backlight_properties props; };
struct backlight_ops { int options; int (*update_status)(struct backlight_device *); };
struct list_head { struct list_head *next, *prev; };
#define LIST_HEAD(name) struct list_head name = { &(name), &(name) }
#define DEFINE_MUTEX(name) int name
#define list_for_each_entry(pos, head, member) \
    for (struct list_head *it = (head)->next; \
         it != (head) && ((pos) = (void *)((char *)it - offsetof(__typeof__(*(pos)), member)), 1); \
         it = it->next)
static int errors, scenarios, refs, locks, waits, publications;
static bool gate_high;
static unsigned long now_us;
static void check(bool value, const char *message) {
    if (!value) { fprintf(stderr, "FAIL: %s\n", message); errors++; }
}
static void list_add_tail(struct list_head *n, struct list_head *h) {
    n->next = h; n->prev = h->prev; h->prev->next = n; h->prev = n;
}
static void list_del(struct list_head *n) {
    n->prev->next = n->next; n->next->prev = n->prev;
    n->next = n->prev = NULL;
}
static void mutex_lock(int *m) { check(!*m && !locks, "lock once"); *m = 1; locks++; }
static void mutex_unlock(int *m) { check(*m == 1 && locks == 1, "unlock once"); *m = 0; locks--; }
static void *devm_kzalloc(struct device *d, size_t n, int flags) {
    (void)flags; d->allocation = calloc(1, n); return d->allocation;
}
static struct regmap *devm_regmap_init_i2c(struct i2c_client *c, const struct regmap_config *cfg) {
    check(cfg->reg_bits == 8 && cfg->val_bits == 8, "8-bit regmap");
    return &c->map;
}
static int devm_regulator_get_enable_optional(struct device *d, const char *id) {
    check(!strcmp(id, "hwen"), "real HWEN supplier requested");
    if (!d->supplier_present) return -ENODEV;
    if (d->supplier_error) return d->supplier_error;
    check(!d->held, "one enable reference per probe");
    refs++; gate_high = true; d->held = true; d->enables++; d->acquired_at = now_us;
    /* Deliberately no framework delay: boot-on/already-enabled branch. */
    return 0;
}
static void usleep_range(unsigned long low, unsigned long high) {
    check(low >= 150 && high >= low && high <= 200, "150-200us startup wait");
    check(gate_high && refs > 0, "wait follows a live enable reference");
    waits++; now_us += low;
}
static bool device_property_read_bool(struct device *d, const char *name) {
    check(!strcmp(name, "lenovo,primary-backlight"), "primary selector");
    return d->primary;
}
static int regmap_write(struct regmap *m, unsigned int reg, unsigned int value) {
    struct device *d = m->dev;
    check(locks == 1, "write under pair lock");
    check(d->held && gate_high && now_us >= d->acquired_at + 150,
          "I2C must follow acquired HWEN and startup wait");
    if (!d->held || !gate_high || now_us < d->acquired_at + 150) return -ENXIO;
    if (!m->attempts) d->first_write_at = now_us;
    m->attempts++;
    if (m->fail_at && m->attempts == m->fail_at) return -EIO;
    check(reg == 4 || reg == 5 || reg == 8, "finite initialization registers");
    check(reg < 256 && value <= 255, "byte write");
    m->regs[reg] = value; m->writes++;
    return 0;
}
static void i2c_set_clientdata(struct i2c_client *c, void *p) { c->data = p; }
static void *i2c_get_clientdata(struct i2c_client *c) { return c->data; }
static unsigned int backlight_get_brightness(struct backlight_device *b) { return b->props.brightness; }
static struct backlight_device *devm_backlight_device_register(
    struct device *d, const char *name, struct device *parent, void *data,
    const struct backlight_ops *ops, const struct backlight_properties *props) {
    (void)name; (void)data; (void)ops;
    check(d->client->map.writes >= 3, "publication follows real initial writes");
    if (d->registration_error) return ERR_PTR(d->registration_error);
    struct backlight_device *b = calloc(1, sizeof(*b));
    if (!b) abort();
    b->dev.parent = parent; b->props = *props; d->backlight = b; publications++;
    return b;
}
static int dev_err_probe(struct device *d, int error, const char *format, ...) {
    (void)format; d->last_error = error; return error;
}
static void dev_info(struct device *d, const char *format, ...) {
    (void)format; d->reports++;
}

/* ACTUAL_DRIVER_FUNCTIONS */

static void init_client(struct i2c_client *c, bool primary) {
    memset(c, 0, sizeof(*c)); c->dev.primary = primary;
    c->dev.supplier_present = true; c->dev.client = c; c->map.dev = &c->dev;
}
static int members(void) {
    int n = 0;
    for (struct list_head *it = tb371fc_ktz8866_devices.next;
         it != &tb371fc_ktz8866_devices; it = it->next) n++;
    return n;
}
static void release_devres(struct i2c_client *c) {
    if (c->dev.backlight) { free(c->dev.backlight); c->dev.backlight = NULL; }
    if (c->dev.held) {
        check(refs > 0, "balanced gate reference"); refs--; c->dev.held = false;
        if (!refs) gate_high = false;
    }
    free(c->dev.allocation); c->dev.allocation = NULL;
}
static int probe(struct i2c_client *c) {
    int ret = tb371fc_ktz8866_probe(c);
    check(!locks, "probe releases lock");
    if (ret) release_devres(c);
    return ret;
}
static void remove_client(struct i2c_client *c) {
    tb371fc_ktz8866_remove(c);
    check(c->dev.held, "remove writes before devres disables gate");
    release_devres(c); c->data = NULL;
    check(!locks, "remove releases lock");
}
static void fresh(bool boot_on) {
    check(!members() && !tb371fc_backlight && !refs && !locks, "no state leaked across cases");
    gate_high = boot_on; now_us = waits = publications = 0; scenarios++;
}
static void level(struct i2c_client *c, unsigned int brightness) {
    check(c->map.regs[4] == (brightness & 7) &&
          c->map.regs[5] == (brightness >> 3) &&
          c->map.regs[8] == (brightness ? 0x7f : 0), "committed brightness/enable");
}
static void order_case(bool secondary_first, bool boot_on) {
    struct i2c_client a, b; init_client(&a, true); init_client(&b, false); fresh(boot_on);
    struct i2c_client *first = secondary_first ? &b : &a;
    struct i2c_client *second = secondary_first ? &a : &b;
    check(probe(first) == 0, "first half initializes");
    check(first->map.writes == 3 && first->dev.reports == 1, "first probe really writes");
    check(!!tb371fc_backlight == !secondary_first, "secondary cannot publish primary backlight");
    check(probe(second) == 0, "second half initializes");
    check(refs == 2 && waits == 2 && members() == 2 && publications == 1, "pair ownership");
    level(&a, 128); level(&b, 128);
    check(a.dev.first_write_at >= a.dev.acquired_at + 150 &&
          b.dev.first_write_at >= b.dev.acquired_at + 150, "both startup deadlines");
    tb371fc_backlight->props.brightness = 321;
    check(tb371fc_ktz8866_update_status(tb371fc_backlight) == 0, "pair update succeeds");
    level(&a, 321); level(&b, 321);
    remove_client(&a);
    check(refs == 1 && gate_high && members() == 1 && !tb371fc_backlight,
          "primary removal retains peer power and clears only its global");
    remove_client(&b);
    check(refs == 0 && !gate_high && !members(), "last reference disables gate");
}
static void supplier_case(int err, bool missing) {
    struct i2c_client a; init_client(&a, true); fresh(true);
    a.dev.supplier_present = !missing; a.dev.supplier_error = err;
    int expected = missing ? -ENODEV : err;
    check(probe(&a) == expected && a.dev.last_error == expected, "supplier error is preserved");
    check(!a.map.attempts && !a.dev.reports && !members() && !tb371fc_backlight &&
          !waits && !refs, "unavailable supplier has no I2C or publication");
}
static void failure_case(bool primary, int write_failure, bool register_failure) {
    struct i2c_client peer, bad; init_client(&peer, !primary); init_client(&bad, primary);
    fresh(false); check(probe(&peer) == 0, "peer initialized before fault");
    struct backlight_device *existing = tb371fc_backlight;
    bad.map.fail_at = write_failure; bad.dev.registration_error = register_failure ? -ENOMEM : 0;
    int want = register_failure ? -ENOMEM : -EIO;
    check(probe(&bad) == want, "fault is returned");
    check(members() == 1 && refs == 1 && gate_high && !bad.data &&
          tb371fc_backlight == existing, "fault preserves peer and unwinds only failed half");
    check(!bad.dev.reports, "failed half never claims readiness");
    remove_client(&peer);
}
int main(void) {
#ifdef ORIGINAL_SOURCE
    /* The retained post-0014 driver fails the new power/publication contract. */
    struct i2c_client a; init_client(&a, true); fresh(true);
    check(probe(&a) == 0, "original primary cannot qualify without HWEN ownership");
    if (a.dev.allocation) { tb371fc_backlight = NULL; release_devres(&a); }
#else
    order_case(false, false); order_case(false, true);
    order_case(true, false); order_case(true, true);
    supplier_case(-EPROBE_DEFER, false); supplier_case(-EIO, false);
    supplier_case(0, true);
    for (int phase = 1; phase <= 3; phase++) {
        failure_case(true, phase, false); failure_case(false, phase, false);
    }
    failure_case(true, 0, true);
#endif
    if (errors) { fprintf(stderr, "%d failed predicates\n", errors); return 1; }
    printf("PASS: %d actual-driver scenarios (mocked supplier/devres/transport)\n", scenarios);
    return 0;
}

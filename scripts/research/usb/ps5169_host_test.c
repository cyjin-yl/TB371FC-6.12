/* SPDX-License-Identifier: GPL-2.0-only */
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <errno.h>
#include <limits.h>

#define BIT(n) (1U << (n))
#define ARRAY_SIZE(a) (sizeof(a) / sizeof((a)[0]))
#define U32_MAX UINT32_MAX
#define USB_TYPEC_DP_SID 0xff01
typedef uint32_t u32;
enum typec_orientation { TYPEC_ORIENTATION_NONE, TYPEC_ORIENTATION_NORMAL,
                         TYPEC_ORIENTATION_REVERSE };
enum { TYPEC_STATE_SAFE, TYPEC_STATE_USB, TYPEC_DP_STATE_C = 4,
       TYPEC_DP_STATE_D, TYPEC_DP_STATE_E };
struct regulator;
struct gpio_desc;
struct typec_switch;
struct typec_mux;
struct mutex { int locked; };
struct typec_switch_dev { void *data; };
struct typec_retimer { void *data; };
struct typec_altmode { unsigned int svid; };
struct typec_retimer_state { struct typec_altmode *alt; unsigned long mode; void *data; };
struct typec_mux_state { struct typec_altmode *alt; unsigned long mode; void *data; };
struct regmap { unsigned int regs[256]; int calls, fail_at; };
struct device { bool present; int count, error; u32 values[2]; };
static int switch_error, mux_error, switch_calls, mux_calls;

static int regmap_write(struct regmap *map, unsigned int reg, unsigned int value)
{
    if (++map->calls == map->fail_at)
        return -EREMOTEIO;
    assert(reg < 256);
    map->regs[reg] = value;
    return 0;
}

static int regmap_update_bits(struct regmap *map, unsigned int reg,
                              unsigned int mask, unsigned int value)
{
    return regmap_write(map, reg, (map->regs[reg] & ~mask) | (value & mask));
}

static void mutex_lock(struct mutex *lock) { assert(!lock->locked); lock->locked = 1; }
static void mutex_unlock(struct mutex *lock) { assert(lock->locked); lock->locked = 0; }
static void *typec_switch_get_drvdata(struct typec_switch_dev *sw) { return sw->data; }
static void *typec_retimer_get_drvdata(struct typec_retimer *retimer) { return retimer->data; }
static int typec_switch_set(struct typec_switch *sw, enum typec_orientation orientation)
{
    (void)sw; (void)orientation; switch_calls++; return switch_error;
}
static int typec_mux_set(struct typec_mux *mux, struct typec_mux_state *state)
{
    (void)mux; (void)state; mux_calls++; return mux_error;
}
static bool device_property_present(const struct device *dev, const char *name)
{ (void)name; return dev->present; }
static int device_property_count_u32(const struct device *dev, const char *name)
{ (void)name; return dev->count; }
static int device_property_read_u32_array(const struct device *dev, const char *name,
                                         u32 *value, size_t count)
{
    (void)name;
    assert(count == 2);
    if (dev->error) return dev->error;
    memcpy(value, dev->values, sizeof(dev->values));
    return 0;
}
#define dev_err(dev, ...) ((void)(dev))
#define dev_warn(dev, ...) ((void)(dev))

/* ACTUAL_DRIVER_FUNCTIONS */

static void reset(struct redriver *driver, struct regmap *map)
{
    memset(driver, 0, sizeof(*driver));
    memset(map, 0, sizeof(*map));
    for (int i = 0; i < 256; i++) map->regs[i] = 0xff;
    driver->regmap = map;
    driver->tune_lfps = true;
    driver->dp_eq_level = driver->usb_rx_eq_level = driver->usb_tx_eq_level = U32_MAX;
    switch_error = mux_error = switch_calls = mux_calls = 0;
}

int main(void)
{
    struct redriver driver;
    struct regmap map;
    struct typec_switch_dev sw = { .data = &driver };
    struct typec_retimer retimer = { .data = &driver };
    struct typec_altmode dp = { .svid = 0xff01 }, other = { .svid = 0x1234 };
    struct typec_retimer_state state = { .alt = &dp, .mode = TYPEC_DP_STATE_D };
    const unsigned long modes[] = { TYPEC_STATE_SAFE, TYPEC_STATE_USB,
                                    TYPEC_DP_STATE_C, TYPEC_DP_STATE_D, TYPEC_DP_STATE_E };
    const unsigned int normal[] = { 0x80, 0xc0, 0xa0, 0xe0, 0xa0 };
    const unsigned int reverse[] = { 0x80, 0xd0, 0xb0, 0xf0, 0xb0 };
    unsigned int val;
    int cases = 0;

    for (int orientation = 0; orientation < 3; orientation++) {
        for (size_t i = 0; i < ARRAY_SIZE(modes); i++) {
            reset(&driver, &map);
            assert(ps5169_set(&driver, orientation, modes[i], 0xff01) == 0);
            val = orientation == 0 ? 0x80 : orientation == 1 ? normal[i] : reverse[i];
            assert(map.regs[0x40] == val);
            assert(map.regs[0xa0] == ((val & 0x20) ? 0xfd : 0xff));
            assert(map.regs[0xa1] == ((val & 0x20) ? 0xff : 0xfb));
            assert(map.regs[0x8d] == ((val & 0x40) ? 0xff : 0xfe));
            assert(map.regs[0x90] == map.regs[0x8d]);
            assert(map.calls == 5);
            cases++;
        }
    }
    reset(&driver, &map);
    assert(ps5169_set(&driver, 77, TYPEC_STATE_USB, 0) == -EINVAL);
    assert(ps5169_set(&driver, 1, TYPEC_DP_STATE_C, 0) == -EINVAL);
    assert(ps5169_set(&driver, 1, 999, 0xff01) == -EOPNOTSUPP);
    assert(map.calls == 0);
    cases += 3;

    assert(ps5169_switch_set(&sw, 77) == -EINVAL);
    assert(map.calls == 0 && switch_calls == 0);
    cases++;

    driver.tune_lfps = false;
    assert(ps5169_set(&driver, 1, TYPEC_STATE_SAFE, 0) == 0);
    assert(map.calls == 3 && map.regs[0x8d] == 0xff && map.regs[0x90] == 0xff);
    cases++;

    for (int fail = 1; fail <= 5; fail++) {
        reset(&driver, &map);
        driver.orientation = TYPEC_ORIENTATION_NORMAL;
        driver.mode = TYPEC_STATE_USB;
        map.fail_at = fail;
        assert(ps5169_retimer_set(&retimer, &state) == -EREMOTEIO);
        assert(map.calls == fail && mux_calls == 0);
        assert(driver.mode == TYPEC_STATE_USB && driver.svid == 0);
        map.fail_at = map.calls = 0;
        assert(ps5169_retimer_set(&retimer, &state) == 0);
        assert(map.regs[0x40] == 0xe0 && map.calls == 5 && mux_calls == 1);
        assert(driver.mode == TYPEC_DP_STATE_D && driver.svid == 0xff01);
        cases++;
    }
    state.alt = &other;
    map.calls = 0;
    assert(ps5169_retimer_set(&retimer, &state) == -EINVAL);
    assert(map.calls == 0 && driver.svid == 0xff01);
    cases++;
    state.alt = &dp;

    reset(&driver, &map);
    driver.orientation = TYPEC_ORIENTATION_NORMAL;
    driver.mode = TYPEC_STATE_USB;
    mux_error = -EIO;
    assert(ps5169_retimer_set(&retimer, &state) == -EIO);
    assert(driver.mode == TYPEC_STATE_USB);
    mux_error = 0;
    assert(ps5169_retimer_set(&retimer, &state) == 0 && map.calls == 10);
    cases++;

    map.calls = 0;
    map.fail_at = 2;
    assert(ps5169_switch_set(&sw, TYPEC_ORIENTATION_REVERSE) == -EREMOTEIO);
    assert(driver.orientation == TYPEC_ORIENTATION_NORMAL);
    map.fail_at = 0;
    assert(ps5169_switch_set(&sw, TYPEC_ORIENTATION_REVERSE) == 0);
    assert(map.regs[0x40] == 0xf0);
    assert(ps5169_switch_set(&sw, TYPEC_ORIENTATION_NONE) == 0);
    assert(map.regs[0x40] == 0x80 && driver.mode == TYPEC_STATE_SAFE && driver.svid == 0);
    assert(ps5169_switch_set(&sw, TYPEC_ORIENTATION_NORMAL) == 0);
    assert(map.regs[0x40] == 0x80);
    switch_error = -EIO;
    assert(ps5169_switch_set(&sw, TYPEC_ORIENTATION_REVERSE) == -EIO);
    assert(driver.orientation == TYPEC_ORIENTATION_NORMAL);
    cases += 4;

    switch_error = 0;
    assert(ps5169_retimer_set(&retimer, &state) == 0);
    switch_error = -EIO;
    assert(ps5169_switch_set(&sw, TYPEC_ORIENTATION_NONE) == -EIO);
    assert(map.regs[0x40] == 0x80 && driver.orientation == TYPEC_ORIENTATION_NONE);
    cases++;

    for (int fail = 1; fail <= 10; fail++) {
        reset(&driver, &map);
        driver.dp_eq_level = 2; driver.usb_rx_eq_level = 3; driver.usb_tx_eq_level = 5;
        map.fail_at = fail;
        assert(ps5169_init(&driver) == -EREMOTEIO && map.calls == fail);
        cases++;
    }
    map.fail_at = map.calls = 0;
    driver.dp_set_gain = driver.usb_tx_set_gain = true;
    assert(ps5169_init(&driver) == 0 && map.calls == 10);
    assert(map.regs[0x54] == 0x55);
    assert(map.regs[0x5c] == 0xfb);
    cases++;
    reset(&driver, &map);
    assert(ps5169_init(&driver) == 0 && map.calls == 1 && map.regs[0x54] == 0xff);
    cases++;

    /* Board handoff changes routing without erasing firmware signal tuning. */
    for (int orientation = 0; orientation < 3; orientation++) {
        for (size_t mode = 0; mode < ARRAY_SIZE(modes); mode++) {
            unsigned int original[256];
            reset(&driver, &map);
            for (size_t reg = 0; reg < ARRAY_SIZE(map.regs); reg++)
                map.regs[reg] = (reg * 37 + 19) & 0xff;
            memcpy(original, map.regs, sizeof(original));
            driver.firmware_handoff = true;
            driver.tune_lfps = false;
            /* Even nondefault cached EQ/gain must not become I2C writes. */
            driver.dp_eq_level = 2;
            driver.usb_rx_eq_level = 3;
            driver.usb_tx_eq_level = 5;
            driver.dp_set_gain = driver.usb_tx_set_gain = true;
            assert(ps5169_init(&driver) == 0 && map.calls == 0);
            assert(memcmp(original, map.regs, sizeof(original)) == 0);
            assert(ps5169_set(&driver, orientation, modes[mode], 0xff01) == 0);
            assert(map.calls == 3);
            for (size_t reg = 0; reg < ARRAY_SIZE(map.regs); reg++)
                if (reg != 0x40 && reg != 0xa0 && reg != 0xa1)
                    assert(map.regs[reg] == original[reg]);
            assert((map.regs[0xa0] & ~BIT(1)) == (original[0xa0] & ~BIT(1)));
            assert((map.regs[0xa1] & ~BIT(2)) == (original[0xa1] & ~BIT(2)));
            cases++;
        }
    }

    struct device dev = { .present = true, .count = 2, .values = { 5, 2 } };
    assert(ps5169_eq_from_dt(&dev, &ps5169_usb_rx_eq_data, &val) == 0 && val == 0);
    dev.values[1] = 1;
    assert(ps5169_eq_from_dt(&dev, &ps5169_usb_rx_eq_data, &val) == -EINVAL);
    dev.count = 3;
    assert(ps5169_eq_from_dt(&dev, &ps5169_dp_eq_data, &val) == -EINVAL);
    dev.count = 2; dev.error = -EIO;
    assert(ps5169_eq_from_dt(&dev, &ps5169_usb_tx_eq_data, &val) == -EIO);
    dev.present = false;
    assert(ps5169_eq_from_dt(&dev, &ps5169_usb_rx_eq_data, &val) == 0 && val == U32_MAX);
    cases += 5;
    printf("PS5169: %d actual-source register, failure and retry cases passed\n", cases);
    return 0;
}

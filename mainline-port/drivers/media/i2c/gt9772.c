// SPDX-License-Identifier: GPL-2.0-only
/*
 * Giantec GT9772 10-bit Voice Coil Motor (VCM) lens actuator driver.
 *
 * 7-bit I2C address 0x0c, 10-bit DAC. The address, the write of 0xab to
 * register 0xed and the DAC registers are those of MediaTek's GPL-2.0 driver:
 *   Copyright (C) 2016 MediaTek Inc.
 *   https://github.com/Hadenix/kernel_umidigi_f2_mt6771_4.14
 *   commit e494bc66f92dfacf9494a7ac8a40c225cca87181
 *   drivers/misc/mediatek/lens/main/common/gt9772af/GT9772AF.c
 *
 * The stock settings of the Lenovo TB371FC lens module (how it damps the
 * ringing after a step, and its first position) have no free licence, so they
 * are not here: they are read from gt9772/tb371fc-regs.bin if it exists.
 * tools/camx-init.py of tb371fc-mainline cuts that file from the tablet's own
 * stock camera module; tb371fc-regfile.h has the format. Without it the chip
 * keeps its own defaults, as with MediaTek's driver.
 */

#include <linux/delay.h>
#include <linux/i2c.h>
#include <linux/module.h>
#include <linux/pm_runtime.h>
#include <linux/regulator/consumer.h>

#include <media/v4l2-cci.h>
#include <media/v4l2-ctrls.h>
#include <media/v4l2-device.h>
#include <media/v4l2-event.h>

#include "tb371fc-regfile.h"

#define GT9772_MAX_FOCUS_POS		1023
/* our choice for the first position: a third of the range */
#define GT9772_DEFAULT_FOCUS_POS	(GT9772_MAX_FOCUS_POS / 3)
#define GT9772_FOCUS_STEPS		1
#define GT9772_MOVE_STEPS		16
#define GT9772_MOVE_DELAY_US		1000
#define GT9772_POWER_UP_DELAY_US	1000

#define GT9772_REG_CONTROL		CCI_REG8(0x02)
#define GT9772_CONTROL_ACTIVE		0x00
#define GT9772_CONTROL_PD		0x01

#define GT9772_REG_VCM_DAC		CCI_REG16(0x03)
#define GT9772_REG_ADV_UNLOCK		CCI_REG8(0xed)
#define GT9772_ADV_UNLOCK_MAGIC		0xab

#define GT9772_REGS_FW			"gt9772/tb371fc-regs.bin"

struct gt9772_device {
	struct regmap *regmap;
	struct regulator *vdd;
	struct v4l2_ctrl_handler ctrls;
	struct v4l2_ctrl *focus;
	struct v4l2_subdev sd;
	struct tb_regfile stock_regs;
	u16 default_pos;
};

static inline struct gt9772_device *ctrl_to_gt9772(struct v4l2_ctrl *ctrl)
{
	return container_of(ctrl->handler, struct gt9772_device, ctrls);
}

static inline struct gt9772_device *sd_to_gt9772(struct v4l2_subdev *sd)
{
	return container_of(sd, struct gt9772_device, sd);
}

static int gt9772_set_dac(struct gt9772_device *dev, u16 pos)
{
	return cci_write(dev->regmap, GT9772_REG_VCM_DAC,
			 pos & GT9772_MAX_FOCUS_POS, NULL);
}

/* The DAC writes in the file are the first position, not settings. */
static bool gt9772_is_dac(u32 reg)
{
	u16 addr = CCI_REG_ADDR(reg);

	return addr == 0x03 || addr == 0x04;
}

static int gt9772_load_regs(struct device *dev, struct gt9772_device *gt)
{
	const struct tb_regtable *table;
	unsigned int i;
	int ret;

	gt->default_pos = GT9772_DEFAULT_FOCUS_POS;
	ret = tb_regfile_load(dev, GT9772_REGS_FW, 1, &gt->stock_regs);
	if (ret == -ENOMEM)
		return ret;
	if (ret) {
		dev_info(dev, "no %s (%d), using the chip's defaults\n",
			 GT9772_REGS_FW, ret);
		return 0;
	}

	table = &gt->stock_regs.tables[0];
	for (i = 0; i < table->num_regs; i++) {
		u16 addr = CCI_REG_ADDR(table->regs[i].reg);
		u16 val = table->regs[i].val;

		if (addr == 0x03)
			gt->default_pos = (gt->default_pos & 0xff) |
					  (val & 0x03) << 8;
		else if (addr == 0x04)
			gt->default_pos = (gt->default_pos & 0x300) | val;
	}
	return 0;
}

static int gt9772_init_chip(struct gt9772_device *dev)
{
	const struct tb_regtable *table = &dev->stock_regs.tables[0];
	unsigned int i;
	int ret = 0;

	cci_write(dev->regmap, GT9772_REG_ADV_UNLOCK,
		  GT9772_ADV_UNLOCK_MAGIC, &ret);
	if (ret)
		return ret;
	usleep_range(1000, 1500);

	for (i = 0; i < table->num_regs; i++)
		if (!gt9772_is_dac(table->regs[i].reg) &&
		    table->regs[i].reg != GT9772_REG_ADV_UNLOCK)
			cci_write(dev->regmap, table->regs[i].reg,
				  table->regs[i].val, &ret);
	if (ret)
		return ret;
	usleep_range(300, 500);

	return gt9772_set_dac(dev, dev->default_pos);
}

static int gt9772_power_up(struct gt9772_device *dev)
{
	int ret;

	ret = regulator_enable(dev->vdd);
	if (ret)
		return ret;
	usleep_range(GT9772_POWER_UP_DELAY_US, GT9772_POWER_UP_DELAY_US + 500);

	ret = gt9772_init_chip(dev);
	if (ret)
		regulator_disable(dev->vdd);
	return ret;
}

static int gt9772_power_down(struct gt9772_device *dev)
{
	int pos;

	for (pos = dev->focus ? dev->focus->val : 0; pos >= 0; pos -= GT9772_MOVE_STEPS) {
		gt9772_set_dac(dev, (u16)pos);
		usleep_range(GT9772_MOVE_DELAY_US, GT9772_MOVE_DELAY_US + 200);
	}
	cci_write(dev->regmap, GT9772_REG_CONTROL, GT9772_CONTROL_PD, NULL);
	return regulator_disable(dev->vdd);
}

static int gt9772_set_ctrl(struct v4l2_ctrl *ctrl)
{
	struct gt9772_device *dev = ctrl_to_gt9772(ctrl);
	int ret;

	if (ctrl->id != V4L2_CID_FOCUS_ABSOLUTE)
		return -EINVAL;

	if (!pm_runtime_get_if_in_use(dev->sd.dev))
		return 0;

	ret = gt9772_set_dac(dev, (u16)ctrl->val);
	pm_runtime_put(dev->sd.dev);
	return ret;
}

static const struct v4l2_ctrl_ops gt9772_ctrl_ops = {
	.s_ctrl = gt9772_set_ctrl,
};

static int gt9772_open(struct v4l2_subdev *sd, struct v4l2_subdev_fh *fh)
{
	return pm_runtime_resume_and_get(sd->dev);
}

static int gt9772_close(struct v4l2_subdev *sd, struct v4l2_subdev_fh *fh)
{
	pm_runtime_put(sd->dev);
	return 0;
}

static const struct v4l2_subdev_internal_ops gt9772_int_ops = {
	.open = gt9772_open,
	.close = gt9772_close,
};

static const struct v4l2_subdev_core_ops gt9772_core_ops = {
	.log_status = v4l2_ctrl_subdev_log_status,
	.subscribe_event = v4l2_ctrl_subdev_subscribe_event,
	.unsubscribe_event = v4l2_event_subdev_unsubscribe,
};

static const struct v4l2_subdev_ops gt9772_ops = {
	.core = &gt9772_core_ops,
};

static int gt9772_runtime_suspend(struct device *dev)
{
	struct v4l2_subdev *sd = dev_get_drvdata(dev);
	struct gt9772_device *gt = sd_to_gt9772(sd);

	return gt9772_power_down(gt);
}

static int gt9772_runtime_resume(struct device *dev)
{
	struct v4l2_subdev *sd = dev_get_drvdata(dev);
	struct gt9772_device *gt = sd_to_gt9772(sd);
	int ret;

	ret = gt9772_power_up(gt);
	if (ret)
		return ret;
	return v4l2_ctrl_handler_setup(&gt->ctrls);
}

static int gt9772_probe(struct i2c_client *client)
{
	struct gt9772_device *gt;
	int ret;

	gt = devm_kzalloc(&client->dev, sizeof(*gt), GFP_KERNEL);
	if (!gt)
		return -ENOMEM;

	gt->regmap = devm_cci_regmap_init_i2c(client, 8);
	if (IS_ERR(gt->regmap))
		return dev_err_probe(&client->dev, PTR_ERR(gt->regmap),
				     "failed to init CCI regmap\n");

	ret = gt9772_load_regs(&client->dev, gt);
	if (ret)
		return ret;

	gt->vdd = devm_regulator_get(&client->dev, "vdd");
	if (IS_ERR(gt->vdd))
		return dev_err_probe(&client->dev, PTR_ERR(gt->vdd),
				     "failed to get vdd regulator\n");

	v4l2_i2c_subdev_init(&gt->sd, client, &gt9772_ops);
	gt->sd.flags |= V4L2_SUBDEV_FL_HAS_DEVNODE | V4L2_SUBDEV_FL_HAS_EVENTS;
	gt->sd.internal_ops = &gt9772_int_ops;

	v4l2_ctrl_handler_init(&gt->ctrls, 1);
	gt->focus = v4l2_ctrl_new_std(&gt->ctrls, &gt9772_ctrl_ops,
				      V4L2_CID_FOCUS_ABSOLUTE,
				      0, GT9772_MAX_FOCUS_POS,
				      GT9772_FOCUS_STEPS,
				      gt->default_pos);
	if (gt->ctrls.error) {
		ret = gt->ctrls.error;
		goto err_ctrl;
	}
	gt->sd.ctrl_handler = &gt->ctrls;

	ret = media_entity_pads_init(&gt->sd.entity, 0, NULL);
	if (ret)
		goto err_ctrl;
	gt->sd.entity.function = MEDIA_ENT_F_LENS;

	pm_runtime_set_suspended(&client->dev);
	pm_runtime_enable(&client->dev);

	ret = v4l2_async_register_subdev(&gt->sd);
	if (ret)
		goto err_pm;

	return 0;

err_pm:
	pm_runtime_disable(&client->dev);
	media_entity_cleanup(&gt->sd.entity);
err_ctrl:
	v4l2_ctrl_handler_free(&gt->ctrls);
	return ret;
}

static void gt9772_remove(struct i2c_client *client)
{
	struct v4l2_subdev *sd = i2c_get_clientdata(client);
	struct gt9772_device *gt = sd_to_gt9772(sd);

	v4l2_async_unregister_subdev(&gt->sd);
	v4l2_ctrl_handler_free(&gt->ctrls);
	media_entity_cleanup(&gt->sd.entity);
	pm_runtime_disable(&client->dev);
}

static DEFINE_RUNTIME_DEV_PM_OPS(gt9772_pm_ops, gt9772_runtime_suspend,
				 gt9772_runtime_resume, NULL);

static const struct of_device_id gt9772_of_table[] = {
	{ .compatible = "giantec,gt9772" },
	{ }
};
MODULE_DEVICE_TABLE(of, gt9772_of_table);

static struct i2c_driver gt9772_i2c_driver = {
	.driver = {
		.name = "gt9772",
		.pm = pm_ptr(&gt9772_pm_ops),
		.of_match_table = gt9772_of_table,
	},
	.probe = gt9772_probe,
	.remove = gt9772_remove,
};
module_i2c_driver(gt9772_i2c_driver);

MODULE_FIRMWARE(GT9772_REGS_FW);
MODULE_DESCRIPTION("Giantec GT9772 10-bit VCM lens actuator driver");
MODULE_LICENSE("GPL");

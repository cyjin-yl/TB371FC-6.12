// SPDX-License-Identifier: GPL-2.0-only
/*
 * SK Hynix HI-1339 13 MP (4208x3120) MIPI CSI-2 image sensor probe/subdev skeleton.
 *
 * Verified hardware identity on Lenovo TB371FC (`AX6637_{ofilm,txd}_hi1339_front`):
 *   - Bus: CCI1 master 0 (`ac50000`), 7-bit I2C 0x20 (8-bit 0x40), 16-bit reg/val
 *   - Chip ID: 0x1339 at CCI register 0x0716
 *   - MCLK: 24 MHz (CAM_CC_MCLK1_CLK, TLMM GPIO 95), reset: TLMM GPIO 92
 *   - Supplies: dovdd (L5C 1.8 V), avdd (L4C 2.8 V), dvdd (L2C 1.1 V)
 *   - Active array: 4208 x 3120, 10-bit RAW (max 1023, black level 64), 4 data lanes
 *   - Companion EEPROM: 7-bit I2C 0x51 (8-bit 0xa2)
 *
 * NOTE: Streaming (`set_stream(1)`) intentionally returns `-EOPNOTSUPP` until a
 * verified clean-room PLL and mode register sequence is added; zero proprietary
 * CamX register blobs are embedded here.
 */

#include <linux/clk.h>
#include <linux/delay.h>
#include <linux/gpio/consumer.h>
#include <linux/i2c.h>
#include <linux/module.h>
#include <linux/pm_runtime.h>
#include <linux/regulator/consumer.h>
#include <linux/units.h>

#include <media/v4l2-cci.h>
#include <media/v4l2-device.h>
#include <media/v4l2-fwnode.h>
#include <media/v4l2-subdev.h>

#define HI1339_XCLK_FREQ		(24 * HZ_PER_MHZ)
#define HI1339_REG_CHIP_ID		CCI_REG16(0x0716)
#define HI1339_CHIP_ID			0x1339
#define HI1339_NATIVE_WIDTH		4208
#define HI1339_NATIVE_HEIGHT		3120
#define HI1339_DATA_LANES		4

static const char * const hi1339_supply_names[] = {
	"dovdd",	/* 1.8 V (L5C) */
	"avdd",		/* 2.8 V (L4C) */
	"dvdd",		/* 1.1 V (L2C) */
};

struct hi1339_mode {
	u32 width;
	u32 height;
	u32 code;
};

static const struct hi1339_mode hi1339_supported_modes[] = {
	{
		.width = HI1339_NATIVE_WIDTH,
		.height = HI1339_NATIVE_HEIGHT,
		.code = MEDIA_BUS_FMT_SGBRG10_1X10,
	},
};

struct hi1339 {
	struct device *dev;
	struct regmap *regmap;
	struct clk *xclk;
	struct gpio_desc *reset_gpio;
	struct regulator_bulk_data supplies[ARRAY_SIZE(hi1339_supply_names)];
	struct v4l2_subdev sd;
	struct media_pad pad;
};

static inline struct hi1339 *to_hi1339(struct v4l2_subdev *sd)
{
	return container_of(sd, struct hi1339, sd);
}

static int hi1339_power_on(struct device *dev)
{
	struct v4l2_subdev *sd = dev_get_drvdata(dev);
	struct hi1339 *sensor = to_hi1339(sd);
	int ret;

	gpiod_set_value_cansleep(sensor->reset_gpio, 1);

	ret = regulator_bulk_enable(ARRAY_SIZE(hi1339_supply_names),
				    sensor->supplies);
	if (ret)
		return ret;

	ret = clk_prepare_enable(sensor->xclk);
	if (ret) {
		regulator_bulk_disable(ARRAY_SIZE(hi1339_supply_names),
				       sensor->supplies);
		return ret;
	}

	usleep_range(1000, 1500);
	gpiod_set_value_cansleep(sensor->reset_gpio, 0);
	usleep_range(2000, 3000);
	return 0;
}

static int hi1339_power_off(struct device *dev)
{
	struct v4l2_subdev *sd = dev_get_drvdata(dev);
	struct hi1339 *sensor = to_hi1339(sd);

	gpiod_set_value_cansleep(sensor->reset_gpio, 1);
	clk_disable_unprepare(sensor->xclk);
	regulator_bulk_disable(ARRAY_SIZE(hi1339_supply_names),
			       sensor->supplies);
	return 0;
}

static int hi1339_identify(struct hi1339 *sensor)
{
	u64 val = 0;
	int ret;

	ret = cci_read(sensor->regmap, HI1339_REG_CHIP_ID, &val, NULL);
	if (ret)
		return dev_err_probe(sensor->dev, ret, "failed to read chip id\n");

	if (val != HI1339_CHIP_ID)
		return dev_err_probe(sensor->dev, -ENODEV,
				     "chip id mismatch: expected 0x%04x, got 0x%04llx\n",
				     HI1339_CHIP_ID, val);

	dev_info(sensor->dev, "identified SK Hynix HI-1339 (0x%04x)\n",
		 HI1339_CHIP_ID);
	return 0;
}

static int hi1339_init_state(struct v4l2_subdev *sd,
			     struct v4l2_subdev_state *state)
{
	struct v4l2_mbus_framefmt *fmt =
		v4l2_subdev_state_get_format(state, 0);

	fmt->width = hi1339_supported_modes[0].width;
	fmt->height = hi1339_supported_modes[0].height;
	fmt->code = hi1339_supported_modes[0].code;
	fmt->field = V4L2_FIELD_NONE;
	fmt->colorspace = V4L2_COLORSPACE_RAW;
	return 0;
}

static int hi1339_enum_mbus_code(struct v4l2_subdev *sd,
				 struct v4l2_subdev_state *state,
				 struct v4l2_subdev_mbus_code_enum *code)
{
	if (code->index >= ARRAY_SIZE(hi1339_supported_modes))
		return -EINVAL;
	code->code = hi1339_supported_modes[code->index].code;
	return 0;
}

static int hi1339_enum_frame_size(struct v4l2_subdev *sd,
				  struct v4l2_subdev_state *state,
				  struct v4l2_subdev_frame_size_enum *fse)
{
	if (fse->index >= ARRAY_SIZE(hi1339_supported_modes))
		return -EINVAL;
	fse->min_width = hi1339_supported_modes[fse->index].width;
	fse->max_width = fse->min_width;
	fse->min_height = hi1339_supported_modes[fse->index].height;
	fse->max_height = fse->min_height;
	return 0;
}

static int hi1339_set_stream(struct v4l2_subdev *sd, int enable)
{
	if (!enable)
		return 0;
	dev_warn(sd->dev, "HI-1339 streaming mode tables pending clean-room publication\n");
	return -EOPNOTSUPP;
}

static const struct v4l2_subdev_video_ops hi1339_video_ops = {
	.s_stream = hi1339_set_stream,
};

static const struct v4l2_subdev_pad_ops hi1339_pad_ops = {
	.enum_mbus_code = hi1339_enum_mbus_code,
	.enum_frame_size = hi1339_enum_frame_size,
	.get_fmt = v4l2_subdev_get_fmt,
	.set_fmt = v4l2_subdev_get_fmt,
};

static const struct v4l2_subdev_internal_ops hi1339_internal_ops = {
	.init_state = hi1339_init_state,
};

static const struct v4l2_subdev_ops hi1339_subdev_ops = {
	.video = &hi1339_video_ops,
	.pad = &hi1339_pad_ops,
};

static int hi1339_probe(struct i2c_client *client)
{
	struct v4l2_fwnode_endpoint ep = { .bus_type = V4L2_MBUS_CSI2_DPHY };
	struct fwnode_handle *endpoint;
	struct hi1339 *sensor;
	unsigned int i;
	unsigned long freq;
	int ret;

	sensor = devm_kzalloc(&client->dev, sizeof(*sensor), GFP_KERNEL);
	if (!sensor)
		return -ENOMEM;
	sensor->dev = &client->dev;

	endpoint = fwnode_graph_get_next_endpoint(dev_fwnode(&client->dev), NULL);
	if (!endpoint)
		return dev_err_probe(&client->dev, -EINVAL, "missing CSI-2 endpoint\n");
	ret = v4l2_fwnode_endpoint_parse(endpoint, &ep);
	fwnode_handle_put(endpoint);
	if (ret)
		return ret;
	if (ep.bus.mipi_csi2.num_data_lanes != HI1339_DATA_LANES)
		return dev_err_probe(&client->dev, -EINVAL,
				     "expected %u CSI-2 data lanes, got %u\n",
				     HI1339_DATA_LANES, ep.bus.mipi_csi2.num_data_lanes);

	sensor->regmap = devm_cci_regmap_init_i2c(client, 16);
	if (IS_ERR(sensor->regmap))
		return PTR_ERR(sensor->regmap);

	sensor->xclk = devm_clk_get(&client->dev, NULL);
	if (IS_ERR(sensor->xclk))
		return dev_err_probe(&client->dev, PTR_ERR(sensor->xclk),
				     "failed to get xclk\n");
	freq = clk_get_rate(sensor->xclk);
	if (freq != HI1339_XCLK_FREQ)
		return dev_err_probe(&client->dev, -EINVAL,
				     "xclk rate %lu != %lu Hz\n",
				     freq, HI1339_XCLK_FREQ);

	sensor->reset_gpio = devm_gpiod_get_optional(&client->dev, "reset",
						     GPIOD_OUT_HIGH);
	if (IS_ERR(sensor->reset_gpio))
		return PTR_ERR(sensor->reset_gpio);

	for (i = 0; i < ARRAY_SIZE(hi1339_supply_names); i++)
		sensor->supplies[i].supply = hi1339_supply_names[i];
	ret = devm_regulator_bulk_get(&client->dev, ARRAY_SIZE(hi1339_supply_names),
				      sensor->supplies);
	if (ret)
		return ret;

	v4l2_i2c_subdev_init(&sensor->sd, client, &hi1339_subdev_ops);
	sensor->sd.internal_ops = &hi1339_internal_ops;
	sensor->sd.flags |= V4L2_SUBDEV_FL_HAS_DEVNODE;
	sensor->sd.entity.function = MEDIA_ENT_F_CAM_SENSOR;
	sensor->pad.flags = MEDIA_PAD_FL_SOURCE;

	ret = hi1339_power_on(&client->dev);
	if (ret)
		return ret;

	ret = hi1339_identify(sensor);
	if (ret)
		goto err_power_off;

	ret = media_entity_pads_init(&sensor->sd.entity, 1, &sensor->pad);
	if (ret)
		goto err_power_off;

	ret = v4l2_subdev_init_finalize(&sensor->sd);
	if (ret)
		goto err_entity;

	pm_runtime_set_active(&client->dev);
	pm_runtime_enable(&client->dev);
	pm_runtime_idle(&client->dev);

	ret = v4l2_async_register_subdev_sensor(&sensor->sd);
	if (ret)
		goto err_pm;

	return 0;

err_pm:
	pm_runtime_disable(&client->dev);
	v4l2_subdev_cleanup(&sensor->sd);
err_entity:
	media_entity_cleanup(&sensor->sd.entity);
err_power_off:
	hi1339_power_off(&client->dev);
	return ret;
}

static void hi1339_remove(struct i2c_client *client)
{
	struct v4l2_subdev *sd = i2c_get_clientdata(client);
	struct hi1339 *sensor = to_hi1339(sd);

	v4l2_async_unregister_subdev(&sensor->sd);
	v4l2_subdev_cleanup(&sensor->sd);
	media_entity_cleanup(&sensor->sd.entity);
	pm_runtime_disable(&client->dev);
	if (!pm_runtime_status_suspended(&client->dev))
		hi1339_power_off(&client->dev);
	pm_runtime_set_suspended(&client->dev);
}

static DEFINE_RUNTIME_DEV_PM_OPS(hi1339_pm_ops, hi1339_power_off,
				 hi1339_power_on, NULL);

static const struct of_device_id hi1339_of_match[] = {
	{ .compatible = "hynix,hi1339" },
	{ }
};
MODULE_DEVICE_TABLE(of, hi1339_of_match);

static struct i2c_driver hi1339_i2c_driver = {
	.driver = {
		.name = "hi1339",
		.of_match_table = hi1339_of_match,
		.pm = pm_ptr(&hi1339_pm_ops),
	},
	.probe = hi1339_probe,
	.remove = hi1339_remove,
};
module_i2c_driver(hi1339_i2c_driver);

MODULE_DESCRIPTION("SK Hynix HI-1339 13 MP CSI-2 sensor probe skeleton");
MODULE_LICENSE("GPL");

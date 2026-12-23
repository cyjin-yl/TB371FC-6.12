/* SPDX-License-Identifier: GPL-2.0-only */
/*
 * Register tables for the TB371FC cameras, loaded from a file on the device
 *
 * Some settings of these camera modules are only known from the stock camera
 * files, which have no free licence. The drivers therefore do not contain
 * them. tools/camx-init.py (tb371fc-mainline) cuts them from the stock files
 * of the same tablet into this format, all numbers little-endian:
 *
 *   u8  magic[4]     "TBRT"
 *   u8  version      1
 *   u8  value size   bytes per register value, 1 or 2
 *   u16 tables       1 to TB_REGFILE_TABLES
 *   then for each table:
 *   u16 width, height   the sensor mode; 0, 0 for the common table
 *   u16 count           number of registers, at least 1
 *   u16 reserved        0
 *   count * { u16 address, u16 value }
 */
#ifndef TB371FC_REGFILE_H
#define TB371FC_REGFILE_H

#include <linux/device.h>
#include <linux/firmware.h>
#include <linux/string.h>
#include <linux/unaligned.h>

#include <media/v4l2-cci.h>

#define TB_REGFILE_TABLES	8

struct tb_regtable {
	u32 width;
	u32 height;
	const struct cci_reg_sequence *regs;
	unsigned int num_regs;
};

struct tb_regfile {
	struct tb_regtable tables[TB_REGFILE_TABLES];
	unsigned int num_tables;
};

static inline int tb_regfile_parse(struct device *dev, const u8 *data,
				   size_t size, unsigned int val_bytes,
				   struct tb_regfile *file)
{
	struct tb_regfile f = {};
	struct cci_reg_sequence *regs;
	unsigned int i, j, n, tables;
	size_t pos = 8;

	if (size < 8 || memcmp(data, "TBRT", 4) || data[4] != 1 ||
	    data[5] != val_bytes)
		return -EINVAL;
	tables = get_unaligned_le16(data + 6);
	if (!tables || tables > TB_REGFILE_TABLES)
		return -EINVAL;

	for (i = 0; i < tables; i++) {
		if (size - pos < 8)
			return -EINVAL;
		f.tables[i].width = get_unaligned_le16(data + pos);
		f.tables[i].height = get_unaligned_le16(data + pos + 2);
		n = get_unaligned_le16(data + pos + 4);
		if (!n || get_unaligned_le16(data + pos + 6))
			return -EINVAL;
		pos += 8;
		if ((size - pos) / 4 < n)
			return -EINVAL;

		regs = devm_kcalloc(dev, n, sizeof(*regs), GFP_KERNEL);
		if (!regs)
			return -ENOMEM;
		for (j = 0; j < n; j++, pos += 4) {
			u16 addr = get_unaligned_le16(data + pos);
			u16 val = get_unaligned_le16(data + pos + 2);

			if (val_bytes == 1 && val > 0xff)
				return -EINVAL;
			regs[j].reg = val_bytes == 1 ? CCI_REG8(addr) :
						       CCI_REG16(addr);
			regs[j].val = val;
		}
		f.tables[i].regs = regs;
		f.tables[i].num_regs = n;
	}
	if (pos != size)
		return -EINVAL;

	f.num_tables = tables;
	*file = f;
	return 0;
}

/* Returns -ENOENT without a message when the file does not exist. */
static inline int tb_regfile_load(struct device *dev, const char *name,
				  unsigned int val_bytes,
				  struct tb_regfile *file)
{
	const struct firmware *fw;
	int ret;

	ret = firmware_request_nowarn(&fw, name, dev);
	if (ret)
		return ret;
	ret = tb_regfile_parse(dev, fw->data, fw->size, val_bytes, file);
	if (ret == -EINVAL)
		dev_err(dev, "%s is damaged, make it again with camx-init.py\n",
			name);
	release_firmware(fw);
	return ret;
}

static inline const struct tb_regtable *
tb_regfile_find(const struct tb_regfile *file, u32 width, u32 height)
{
	unsigned int i;

	for (i = 0; i < file->num_tables; i++)
		if (file->tables[i].width == width &&
		    file->tables[i].height == height)
			return &file->tables[i];
	return NULL;
}

#endif

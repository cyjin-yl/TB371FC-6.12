#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Host-only contrast checks for 0034; no modules, firmware, DT boot or device I/O."""
from pathlib import Path
import re
import subprocess
import sys
import tempfile

TAG = "lenovo,tb371fc-audio-diagnostic"


def need(ok, reason):
    if not ok:
        raise ValueError(reason)


def body(source, name):
    start = re.search(r"^static (?:inline )?[^\n]*\b" + name + r"\([^;]*?^\{\n",
                      source, flags=re.M)
    need(start is not None, "missing kernel function: " + name)
    end = source.find("\n}", start.end())
    need(end != -1, "missing end of: " + name)
    return source[start.start():end + 2]


def run(root, dt):
    machine = (root / "sound/soc/qcom/sm8250.c").read_text()
    codec = (root / "sound/soc/codecs/tfa98xx-downstream/tfa98xx.c").read_text()
    params = (root / "include/sound/pcm_params.h").read_text()
    uapi = (root / "include/uapi/sound/asound.h").read_text()
    probe = body(codec, "tfa98xx_i2c_probe")
    enter = probe.split("\n\tpr_info(", 1)[0]
    decision = enter[enter.index("\tret = tfa98xx_probe_safety"):]
    for side_effect in ("i2c_check_functionality(", "devm_regmap_init_i2c(",
                        "devm_gpio_request_one(", "tfa98xx_ext_reset(",
                        "regmap_read("):
        need(probe.index(decision) < probe.index(side_effect), "late probe gate: " + side_effect)

    code = [r'''
#include <stdint.h>
#include <string.h>
#include <errno.h>
#include <stdbool.h>
#include <stdio.h>
#define __force
typedef int snd_pcm_format_t;
struct snd_mask {uint32_t bits[8];};
struct snd_interval {unsigned int min, max;};
struct snd_pcm_hw_params {struct snd_mask mask; struct snd_interval rate, channels;};
struct snd_soc_dai {int id;};
struct snd_soc_pcm_runtime {struct snd_soc_dai cpu;};
#define PRIMARY_TDM_RX_0 24
#define TDM_SLOTS 4
#define SNDRV_PCM_HW_PARAM_RATE 1
#define SNDRV_PCM_HW_PARAM_CHANNELS 2
#define SNDRV_PCM_HW_PARAM_FORMAT 3
#define snd_soc_rtd_to_cpu(rtd, idx) (&(rtd)->cpu)
#define hw_param_mask(params, idx) (&(params)->mask)
static struct snd_interval *hw_param_interval(struct snd_pcm_hw_params *p, int i)
{
    return i == SNDRV_PCM_HW_PARAM_RATE ? &p->rate : &p->channels;
}
static const char *board;
static bool of_machine_is_compatible(const char *name) {return strcmp(name, board) == 0;}
struct device {const char *of_node;};
struct i2c_client {struct device dev;};
static bool of_device_is_compatible(const char *node, const char *name)
{
    return node && strcmp(node, name) == 0;
}
static int dev_err_probe(const struct device *d, int ret, const char *reason)
{
    (void)d; (void)reason; return ret;
}
''']
    code += [re.search(r"^#define[ \t]+" + k + r"(?:\([^\n]+\))?[ \t]+[^\n]+", hdr, re.M).group(0)
             for hdr, keys in ((params, ("SNDRV_MASK_BITS", "SNDRV_MASK_SIZE", "MASK_OFS", "MASK_BIT")),
                               (uapi, ("SNDRV_PCM_FORMAT_S16_LE", "SNDRV_PCM_FORMAT_S24_LE",
                                       "SNDRV_PCM_FORMAT_S32_LE")))
             for k in keys]
    code += [body(params, n) for n in ("snd_mask_none", "snd_mask_empty", "snd_mask_set",
                                     "snd_mask_set_format", "snd_mask_leave",
                                     "snd_mask_test", "snd_mask_single", "snd_mask_refine_set")]
    code.extend((body(machine, "sm8250_be_hw_params_fixup"), body(codec, "tfa98xx_probe_safety")))
    code.append("static int probes;\nstatic int reach_hardware(struct i2c_client *i2c)\n{\n\tint ret;\n"
                + decision + "\n\t++probes;\n\treturn 0;\n}")
    code.append(r'''
#define CHECK(x) do { if (!(x)) {fprintf(stderr,"line %d: %s\n",__LINE__,#x); return 1;} } while (0)
static void fill(struct snd_pcm_hw_params *p, bool s16, bool s24, bool s32)
{
    snd_mask_none(&p->mask);
    if (s16) snd_mask_set_format(&p->mask, SNDRV_PCM_FORMAT_S16_LE);
    if (s24) snd_mask_set_format(&p->mask, SNDRV_PCM_FORMAT_S24_LE);
    if (s32) snd_mask_set_format(&p->mask, SNDRV_PCM_FORMAT_S32_LE);
}
int main(void)
{
    struct snd_soc_pcm_runtime rtd = {.cpu={.id=PRIMARY_TDM_RX_0}};
    struct snd_pcm_hw_params p = {0};
    struct i2c_client codec = {.dev={.of_node="nxp,tfa9894"}};
    board = "lenovo,tb371fc-audio-diagnostic";
    fill(&p,true,true,true);
    CHECK(sm8250_be_hw_params_fixup(&rtd,&p)==0);
    CHECK(p.channels.min==4 && p.channels.max==4 && p.rate.min==48000 && p.rate.max==48000);
    CHECK(snd_mask_single(&p.mask) && snd_mask_test(&p.mask,SNDRV_PCM_FORMAT_S16_LE));
    CHECK(!snd_mask_test(&p.mask,SNDRV_PCM_FORMAT_S24_LE));
    CHECK(!snd_mask_test(&p.mask,SNDRV_PCM_FORMAT_S32_LE));
    fill(&p,false,true,true);
    CHECK(sm8250_be_hw_params_fixup(&rtd,&p)==-EINVAL && snd_mask_empty(&p.mask));
    fill(&p,false,false,false);
    CHECK(sm8250_be_hw_params_fixup(&rtd,&p)==-EINVAL);
    CHECK(reach_hardware(&codec)==-EPERM && probes==0);
    codec.dev.of_node = "nxp,tfa9897";
    CHECK(reach_hardware(&codec)==0 && probes==1);
    codec.dev.of_node = "nxp,tfa9894";
    rtd.cpu.id=0;
    fill(&p,false,true,false);
    CHECK(sm8250_be_hw_params_fixup(&rtd,&p)==0 && p.channels.min==2);
    CHECK(snd_mask_test(&p.mask,SNDRV_PCM_FORMAT_S24_LE)); /* unrelated DAI unchanged */
    rtd.cpu.id=PRIMARY_TDM_RX_0;
    for (int i=0; i<2;i++) {
        board=i ? "lenovo,tb371fc" : "other,sm8250";
        fill(&p,false,true,true);
        CHECK(sm8250_be_hw_params_fixup(&rtd,&p)==0);
        CHECK(snd_mask_test(&p.mask,SNDRV_PCM_FORMAT_S24_LE));
        CHECK(snd_mask_test(&p.mask,SNDRV_PCM_FORMAT_S32_LE));
        CHECK(reach_hardware(&codec)==0);
    }
    puts("PASS: real ALSA mask exclusion, empty intersection, and pre-reset scope");
    return 0;
}
''')
    source = re.sub(r"/\*.*?\*/|//[^\n]*", "", dt.read_text(), flags=re.S)
    need(f'"{TAG}", "lenovo,tb371fc", "qcom,sm8250"' in source, "diagnostic hierarchy")
    for label in ("adsp", "i2c15", "sound", "tfa9894_pri_l", "tfa9894_pri_r",
                  "tfa9894_sec_l", "tfa9894_sec_r"):
        need(re.search(r"&"+label+r'\s*\{[^{}]*?\bstatus\s*=\s*"disabled";', source),
             "not explicitly disabled: " + label)
    need(not re.search(r'status\s*=\s*"okay"', source), "diagnostic must not opt into new nodes")
    print("PASS: diagnostic-only compatible; ADSP, bus, card and four amps disabled", flush=True)
    with tempfile.TemporaryDirectory(prefix="tb371fc-asoc-gates-") as directory:
        tmp = Path(directory)
        (tmp/"gates.c").write_text("\n".join(code))
        subprocess.run(["cc", "-std=c11", "-O2", "-Wall", "-Wextra", "-Werror",
                        "gates.c", "-o", "gates"], cwd=tmp, check=True)
        subprocess.run(["./gates"], cwd=tmp, check=True)


if __name__ == "__main__":
    run(*(Path(s).resolve() for s in sys.argv[1:]))

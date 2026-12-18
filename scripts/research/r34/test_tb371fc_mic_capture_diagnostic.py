#!/usr/bin/env python3
"""Source-only admission and mutation checks; no build or device I/O."""
from hashlib import sha1
from pathlib import Path
import re
import unittest

REPO = Path(__file__).resolve().parents[3]
SOURCE = REPO / "mainline-port/backports/linux-6.12"
HERE = Path(__file__).resolve().parent
PREFIX = "sm8250-lenovo-tb371fc-direct-abl-"
PROFILE = PREFIX + "mic-capture-diag-6.12.dts"
PATCH = "0035-asoc-tb371fc-mic-capture-diagnostic.patch"
# Exact #161 parent inputs. To rebase, requalify and update the pinned parents.
BASE = {
    "adsp-only-diag": "71049ff5c28da750f9b08a502d46a963c52dd4e5",
    "input-safe-diag": "90bf021d9bb41bd211f94247698056ced341a84c",
    "keyboard-diag": "7cc8f2974292a06636b4aaaff913e4209a76258f",
    "platform-diag": "c4a6651fc588544b24faf3141df0bafdf5c3bec1",
    "touch-diag": "6f7abf264d8cbedc1171538e339992a0f983bebf",
    "ufs-diag": "93e2d350c5db1384259fe5e605d55ea63c431d39",
    "display-diag": "df8b2aefe6d4445d3bffd4c7a1d06d60c6685608",
}
OFF = ("swr0", "i2c15", "i2c19", "tfa9894_pri_l", "tfa9894_pri_r",
       "tfa9894_sec_l", "tfa9894_sec_r", "pm8150b_charger")


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def check_profile(dts, patch):
    dts = re.sub(r"/\*.*?\*/|//[^\n]*", "", dts, flags=re.S)
    dts = " ".join(dts.split())
    require(f'#include "{PREFIX}adsp-only-diag-6.12.dts"' in dts,
            "mic does not use isolated ADSP base")
    require('"lenovo,tb371fc-mic-diagnostic", "lenovo,tb371fc", "qcom,sm8250"' in dts,
            "missing diagnostic root identity")
    for node in OFF:
        expected = f'&{node} {{ status = "disabled"; }};'
        require(dts.count(f"&{node} {{") == 1 and expected in dts,
                f"{node} must stay disabled")
    for token in ("gpio-reserved-ranges", "regulator-fixed", "aux-devs",
                  "playback-dai-link", "PRIMARY_TDM_RX_0", "RX_CODEC_DMA",
                  "ADC4_OUTPUT", "SWR_ADC3", "sidetone", "va-dai-link",
                  "is-compress-dai", "qcom,dout-ports"):
        require(token not in dts, f"unexpected opt-in change: {token}")
    require(re.findall(r'([\w-]+-dai-link)\s*\{', dts) ==
            ["mm2-dai-link", "mic-capture-dai-link"], "unexpected PCM/DAI link")
    required = (
        'reset-gpios = <&tlmm 32 GPIO_ACTIVE_LOW>;',
        'vdd-buck-supply = <&vreg_s4a_1p8>;',
        'vdd-rxtx-supply = <&vreg_s4a_1p8>;',
        'vdd-io-supply = <&vreg_s4a_1p8>;',
        'vdd-mic-bias-supply = <&vreg_bob>;',
        'qcom,rx-device = <&mic_wcd_rx>;',
        'qcom,tx-device = <&mic_wcd_tx>;',
        'audio-routing = "AMIC1", "MIC BIAS1", "TX SWR_ADC0", "ADC1_OUTPUT";',
        'direction = <Q6ASM_DAI_TX>;',
        'sound-dai = <&q6asmdai MSM_FRONTEND_DAI_MULTIMEDIA2>;',
        'sound-dai = <&q6afedai TX_CODEC_DMA_TX_3>;',
        'sound-dai = <&mic_wcd938x 1>, <&swr2 0>, <&txmacro 0>;',
        'qcom,rx-port-mapping = <1 2 3 4 5>;',
        'qcom,tx-port-mapping = <2 3 4 5>;',
        *(f"qcom,micbias{i}-microvolt = <1800000>;" for i in range(1, 5)),
    )
    for token in required:
        require(dts.count(token) == 1, f"missing/duplicate mic contract: {token}")

    additions = "\n".join(line[1:] for line in patch.splitlines()
                          if line.startswith("+") and not line.startswith("+++"))
    for token in ('snd_mask_refine_set', 'SNDRV_PCM_FORMAT_S16_LE',
                  'SNDRV_PCM_STREAM_CAPTURE', 'SNDRV_PCM_FMTBIT_S16_LE',
                  '.min = 48000, .max = 48000', '.min = 1, .max = 1',
                  'snd_pcm_hw_constraint_single', 'card->num_links != 2',
                  'link->id == MSM_FRONTEND_DAI_MULTIMEDIA2',
                  'link->id == TX_CODEC_DMA_TX_3', 'fe->capture_only = 1;',
                  'be->capture_only = 1;', 'be->be_hw_params_fixup = sm8250_mic_be_fixup;',
                  'of_machine_is_compatible("lenovo,tb371fc-mic-diagnostic")',
                  'of_machine_is_compatible("lenovo,tb371fc")',
                  'sm8250_add_be_ops(card);'):
        require(token in additions, f"missing machine-driver guard: {token}")
    for token in ("be->init", "snd_mask_set_format", "TX_CODEC_DMA_TX_0",
                  "PRIMARY_TDM_RX", "snd_soc_component_set_jack"):
        require(token not in additions, f"unexpected machine-driver hook: {token}")


def check_parent(name, data):
    got = sha1(f"blob {len(data)}\x00".encode() + data).hexdigest()
    require(got == BASE[name], f"changed default/parent profile: {name}")


class MicDiagnosticContract(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dts = (SOURCE / PROFILE).read_text()
        cls.patch = (SOURCE / PATCH).read_text()

    def test_actual_profile_and_patch(self):
        check_profile(self.dts, self.patch)

    def test_default_and_parent_profiles_unchanged(self):
        for name in BASE:
            with self.subTest(name=name):
                check_parent(name, (SOURCE / (PREFIX + name + "-6.12.dts")).read_bytes())

    def test_reject_default_change(self):
        changed = b"/ { model = \"wrong\"; };"
        with self.assertRaisesRegex(ValueError, "changed default/parent"):
            check_parent("input-safe-diag", changed)

    def test_reject_amplifier_and_charge_power(self):
        for node in OFF:
            with self.subTest(node=node), self.assertRaisesRegex(ValueError, "must stay disabled"):
                check_profile(self.dts.replace(f'&{node} {{ status = "disabled"; }};',
                                               f'&{node} {{ status = "okay"; }};'), self.patch)

    def test_reject_playback_and_duplex(self):
        for dts in (self.dts.replace("Q6ASM_DAI_TX", "Q6ASM_DAI_TX_RX"),
                    self.dts.replace("mic-capture-dai-link", "speaker-playback-dai-link")):
            with self.assertRaises(ValueError):
                check_profile(dts, self.patch)
        for patch in (self.patch.replace("fe->capture_only = 1", "fe->capture_only = 0"),
                      self.patch.replace("be->ops = &sm8250_be_ops;",
                                         "be->init = sm8250_snd_init;")):
            with self.assertRaises(ValueError):
                check_profile(self.dts, patch)

    def test_reject_unqualified_second_input_and_format(self):
        for dts in (self.dts.replace('"ADC1_OUTPUT"', '"ADC1_OUTPUT", "TX SWR_ADC3", "ADC4_OUTPUT"'),
                    self.dts.replace("<&swr2 0>", "<&swr2 1>")):
            with self.assertRaises(ValueError):
                check_profile(dts, self.patch)
        with self.assertRaises(ValueError):
            check_profile(self.dts, self.patch.replace('.min = 1, .max = 1',
                                                       '.min = 2, .max = 2'))
        with self.assertRaises(ValueError):
            check_profile(self.dts, self.patch.replace("snd_mask_refine_set", "snd_mask_set_format"))

    def test_capture_module_roots_explicit(self):
        names = (HERE / "mic-capture-6.12.roots").read_text()
        roots = {line.partition("#")[0].strip() for line in names.splitlines()} - {""}
        self.assertEqual(roots, {"soundwire_qcom", "snd_soc_lpass_va_macro",
                                 "snd_soc_lpass_rx_macro", "snd_soc_lpass_tx_macro",
                                 "snd_soc_wcd938x_sdw", "snd_soc_wcd938x"})


if __name__ == "__main__":
    unittest.main()

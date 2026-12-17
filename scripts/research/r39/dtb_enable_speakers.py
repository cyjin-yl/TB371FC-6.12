#!/usr/bin/env python3
"""Enable the TB371FC speaker path in a decompiled direct-ABL DTB.

Usage: dtb_enable_speakers.py IN.dts OUT.dts

IN.dts is `dtc -I dtb -O dts` of the DTB inside the mic-capture image
(root compatible "lenovo,tb371fc-mic-diagnostic") after the keyboard rail
edit described in docs/research/peripherals-bringup-20261217.md.  The edit
is textual on purpose: it was the fastest way to test on hardware with the
already signed kernel and modules.  The same content belongs in a DTS layer
once the integrated source build replaces the diagnostic images.

Every replacement asserts that its anchor occurs exactly once, so the script
fails instead of silently producing a different tree on another input.
"""
import re
import sys

src, dst = sys.argv[1], sys.argv[2]
s = open(src).read()


def sub1(a, b):
    global s
    assert s.count(a) == 1, (a, s.count(a))
    s = s.replace(a, b)


# 1. Drop the diagnostic tag: the machine driver then installs the normal
#    back-end ops (Primary TDM included) instead of the capture-only pair.
sub1('compatible = "lenovo,tb371fc-mic-diagnostic", "lenovo,tb371fc", "qcom,sm8250";',
     'compatible = "lenovo,tb371fc", "qcom,sm8250";')

# 2. I2C15 on; the Kona-QRD redriver node at 0x1c stays off (not fitted).
a = '''				status = "disabled";
				clock-frequency = <0x61a80>;
				phandle = <0x180>;

				typec-mux@1c {
'''
sub1(a, a.replace('disabled', 'okay') + '					status = "disabled";\n')

# 3. Amplifiers on, named after the stock container (0x37 pri_r, 0x35 sec_r).
for addr, name in (('34', 'Primary Left'), ('35', 'Secondary Right'),
                   ('36', 'Secondary Left'), ('37', 'Primary Right')):
    blk = re.search(r'amplifier@%s \{.*?\};' % addr, s, re.S).group(0)
    nb = re.sub(r'sound-name-prefix = "[^"]*"', 'sound-name-prefix = "%s"' % name, blk)
    nb = nb.replace('status = "disabled"', 'status = "okay"')
    assert nb != blk
    s = s.replace(blk, nb)

# 4. Primary TDM pins (TLMM 138-141), 8 mA, no pull.
a = '''			gpio-reserved-ranges = <0x1c 0x04>;
			phandle = <0x3c>;
'''
pins = ''
for n, g, f in (('sck', 138, 'mi2s0_sck'), ('data0', 139, 'mi2s0_data0'),
                ('data1', 140, 'mi2s0_data1'), ('ws', 141, 'mi2s0_ws')):
    pins += '''
				%s-pins {
					pins = "gpio%d";
					function = "%s";
					drive-strength = <0x08>;
					bias-disable;
				};
''' % (n, g, f)
sub1(a, a + '\n			pri-tdm-active-state {\n				phandle = <0x2f0>;\n' + pins + '			};\n')

# 5. q6afe PRIMARY_TDM_RX_0 (24) with the stock sync settings.
a = '''							#sound-dai-cells = <0x01>;
							phandle = <0x108>;
'''
sub1(a, a + '''
							dai@18 {
								reg = <0x18>;
								qcom,tdm-sync-mode = <0x01>;
								qcom,tdm-sync-src = <0x01>;
								qcom,tdm-data-out = <0x00>;
								qcom,tdm-invert-sync = <0x01>;
								qcom,tdm-data-delay = <0x01>;
								qcom,tdm-data-align = <0x00>;
							};
''')

# 6. q6asm MultiMedia1 front end.
a = '''							dai@1 {
								reg = <0x01>;
								direction = <0x01>;
							};
'''
sub1(a, '''							dai@0 {
								reg = <0x00>;
							};

''' + a)

# 7. Card: new name, TDM pins, playback front end and the amplifier back end.
#    Codec order is the TDM slot order: 0x34, 0x37, 0x36, 0x35.
sub1('''		model = "TB371FCMic";
''', '''		model = "TB371FC";
		pinctrl-names = "default";
		pinctrl-0 = <0x2f0>;
''')
a = '''		mm2-dai-link {
			link-name = "MultiMedia2";
'''
sub1(a, '''		mm1-dai-link {
			link-name = "MultiMedia1";

			cpu {
				sound-dai = <0x107 0x00>;
			};
		};

		speaker-dai-link {
			link-name = "Speaker Playback";

			cpu {
				sound-dai = <0x108 0x18>;
			};

			platform {
				sound-dai = <0x109>;
			};

			codec {
				sound-dai = <0x181 0x00 0x184 0x00 0x183 0x00 0x182 0x00>;
			};
		};

''' + a)
open(dst, 'w').write(s)

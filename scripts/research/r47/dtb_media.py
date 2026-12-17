#!/usr/bin/env python3
# TB371FC r47/r48: Venus, CCI, camss, rear S5K4H7 + front HI-1339 on a decompiled DTS (r47.dts).
# Phandles 0xd4 (camcc) and 0x3c (tlmm) are those of the r42 DTB. 
import re,sys
s=open('r47.dts').read()
def sub(pat,rep,cnt=1):
    global s
    n=len(re.findall(pat,s,flags=re.S))
    assert n>=1,(pat,n)
    s=re.sub(pat,rep,s,count=cnt,flags=re.S)
# venus: enable, firmware from the device's own modem partition (mounted at boot)
sub(r'(video-codec@aa00000 \{.*?)status = "disabled";',r'\1firmware-name = "qcom/sm8250/lenovo/tb371fc/venus.mdt";\n\t\t\tstatus = "okay";')
# rails: stock camera voltages (rear vana 2.8, vdig 1.2; front vana 2.8, vdig 1.1)
def rail(name,mn,mx):
    sub(r'(regulator-name = "%s";\s*regulator-min-microvolt = )[^;]*;(\s*regulator-max-microvolt = )[^;]*;'%name, r'\g<1><%d>;\g<2><%d>;'%(mn,mx))
rail('vreg_l13a_3p0',2800000,2800000)
rail('vreg_l3c_0p8',1200000,1200000)
rail('vreg_l2c_1p2',1104000,1104000)
rail('vreg_l4c_1p8',2800000,2800000)
rail('vreg_l5c_1p8',1800000,1800000)
# mclk pin states
sub(r'(\t\t\tcci0-default-state \{)', '\t\t\ttb_mclk0: tb-cam-mclk0-state {\n\t\t\t\tpins = "gpio94";\n\t\t\t\tfunction = "cam_mclk";\n\t\t\t\tdrive-strength = <2>;\n\t\t\t\tbias-disable;\n\t\t\t};\n\n\t\t\ttb_mclk1: tb-cam-mclk1-state {\n\t\t\t\tpins = "gpio95";\n\t\t\t\tfunction = "cam_mclk";\n\t\t\t\tdrive-strength = <2>;\n\t\t\t\tbias-disable;\n\t\t\t};\n\n\\1')
CAM=0xd4; TLMM=0x3c
rear='''
				camera@10 {
					compatible = "samsung,s5k4h7";
					reg = <0x10>;
					clocks = <%#x 73>;
					assigned-clocks = <%#x 73>;
					assigned-clock-rates = <24000000>;
					pinctrl-0 = <&tb_mclk0>;
					pinctrl-names = "default";
					reset-gpios = <%#x 93 1>;
					vdda-supply = <&{/soc@0/rsc@18200000/regulators-0/ldo13}>;
					vddio-supply = <&{/soc@0/rsc@18200000/regulators-1/ldo5}>;
					vddd-supply = <&{/soc@0/rsc@18200000/regulators-1/ldo3}>;
					rotation = <90>;
					orientation = <1>;
					port {
						tb_rear_ep: endpoint {
							data-lanes = <1 2 3 4>;
							link-frequencies = /bits/ 64 <366000000>;
							remote-endpoint = <&tb_csiphy0_ep>;
						};
					};
				};
'''%(CAM,CAM,TLMM)
front='''
				camera@20 {
					compatible = "hynix,hi1339";
					reg = <0x20>;
					clocks = <%#x 75>;
					assigned-clocks = <%#x 75>;
					assigned-clock-rates = <24000000>;
					pinctrl-0 = <&tb_mclk1>;
					pinctrl-names = "default";
					reset-gpios = <%#x 92 1>;
					dovdd-supply = <&{/soc@0/rsc@18200000/regulators-1/ldo5}>;
					avdd-supply = <&{/soc@0/rsc@18200000/regulators-1/ldo4}>;
					dvdd-supply = <&{/soc@0/rsc@18200000/regulators-1/ldo2}>;
					rotation = <270>;
					orientation = <0>;
					port {
						tb_front_ep: endpoint {
							data-lanes = <1 2 3 4>;
							link-frequencies = /bits/ 64 <624000000>;
							remote-endpoint = <&tb_csiphy1_ep>;
						};
					};
				};
'''%(CAM,CAM,TLMM)
sub(r'(cci@ac4f000 \{.*?)status = "disabled";(.*?i2c-bus@0 \{.*?phandle = <0x1cb>;)', lambda m: m.group(1)+'status = "okay";'+m.group(2)+rear)
sub(r'(cci@ac50000 \{.*?)status = "disabled";(.*?i2c-bus@0 \{.*?phandle = <0x1ce>;)', lambda m: m.group(1)+'status = "okay";'+m.group(2)+front)
sub(r'(camss@ac6a000 \{.*?)status = "disabled";', r'\1status = "okay";')
# camcc is the power-domain provider for camss and the CCIs (r47 missed it: -517 then -110)
sub(r'(clock-controller@ad00000 \{.*?)status = "disabled";', r'\1status = "okay";')
sub(r'(camss@ac6a000 \{.*?port@0 \{\s*reg = <0x00>;)', r'\1\n\t\t\t\t\ttb_csiphy0_ep: endpoint {\n\t\t\t\t\t\tdata-lanes = <0 1 2 3>;\n\t\t\t\t\t\tremote-endpoint = <&tb_rear_ep>;\n\t\t\t\t\t};')
sub(r'(camss@ac6a000 \{.*?port@1 \{\s*reg = <0x01>;)', r'\1\n\t\t\t\t\ttb_csiphy1_ep: endpoint {\n\t\t\t\t\t\tdata-lanes = <0 1 2 3>;\n\t\t\t\t\t\tremote-endpoint = <&tb_front_ep>;\n\t\t\t\t\t};')
open('r47.dts','w').write(s)
print('ok')

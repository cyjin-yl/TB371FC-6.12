#!/usr/bin/env python3
"""r50 DTB edit: enable the PM8150B charger and give it the USBIN interrupts.

Usage: dtb_charger.py IN.dts OUT.dts   (decompiled with dtc -I dtb -O dts)

Interrupt specifiers come from the stock DT (qcom,usb@1300 under
qcom,qpnp-smb5): usbin-plugin <2 0x13 4 EDGE_BOTH>, usbin-src-change
<2 0x13 6 EDGE_RISING>. Driver side: patches 0030 and 0041.
"""
import re
import sys

src = open(sys.argv[1]).read()
pat = re.compile(r'(charger@1000 \{\s*compatible = "qcom,pm8150b-charger";.*?)'
                 r'status = "disabled";', re.S)
new, n = pat.subn(lambda m: m.group(1) +
                  'interrupts = <0x02 0x13 0x04 0x03 0x02 0x13 0x06 0x01>;\n'
                  '\t\t\t\t\tinterrupt-names = "usbin-plugin", "usbin-src-change";\n'
                  '\t\t\t\t\tstatus = "okay";', src, count=1)
if n != 1:
    sys.exit('charger@1000 node with status "disabled" not found')
open(sys.argv[2], 'w').write(new)

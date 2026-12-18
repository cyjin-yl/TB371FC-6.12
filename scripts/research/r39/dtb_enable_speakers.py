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


def extract_node_block(text: str, node_name: str) -> str:
    """Extract a brace-balanced DTS node block `node_name { ... };` exactly once."""
    pattern = re.compile(rf"(?<![A-Za-z0-9_,-]){re.escape(node_name)}\s*\{{")
    matches = list(pattern.finditer(text))
    assert len(matches) == 1, (node_name, len(matches))
    start = matches[0].start()
    i = matches[0].end() - 1  # points to opening '{'
    depth = 0
    in_string = False
    while i < len(text):
        ch = text[i]
        if in_string:
            if ch == "\\":
                i += 2
                continue
            if ch == '"':
                in_string = False
        else:
            if ch == "/" and text[i : i + 2] == "/*":
                end_c = text.find("*/", i + 2)
                assert end_c != -1, f"unterminated block comment inside {node_name}"
                i = end_c + 2
                continue
            if ch == "/" and text[i : i + 2] == "//":
                end_l = text.find("\n", i + 2)
                i = len(text) if end_l == -1 else end_l + 1
                continue
            if ch == '"':
                in_string = True
            elif ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    j = i + 1
                    while j < len(text) and text[j] in " \t":
                        j += 1
                    assert j < len(text) and text[j] == ";", f"missing ';' after {node_name}"
                    return text[start : j + 1]
        i += 1
    raise AssertionError(f"unterminated node block: {node_name}")


def transform_dts(s: str) -> str:
    def sub1(a: str, b: str) -> None:
        nonlocal s
        assert s.count(a) == 1, (a, s.count(a))
        s = s.replace(a, b, 1)

    # 1. Drop the diagnostic tag: the machine driver then installs the normal
    #    back-end ops (Primary TDM included) instead of the capture-only pair.
    sub1('compatible = "lenovo,tb371fc-mic-diagnostic", "lenovo,tb371fc", "qcom,sm8250";',
         'compatible = "lenovo,tb371fc", "qcom,sm8250";')

    # 2. I2C15 on; the Kona-QRD redriver node at 0x1c stays off (not fitted).
    a = '''\t\t\t\tstatus = "disabled";
\t\t\t\tclock-frequency = <0x61a80>;
\t\t\t\tphandle = <0x180>;

\t\t\t\ttypec-mux@1c {
'''
    sub1(a, a.replace('disabled', 'okay') + '\t\t\t\t\tstatus = "disabled";\n')

    # 3. Amplifiers on, named after the stock container (0x37 pri_r, 0x35 sec_r).
    for addr, name in (('34', 'Primary Left'), ('35', 'Secondary Right'),
                       ('36', 'Secondary Left'), ('37', 'Primary Right')):
        blk = extract_node_block(s, f'amplifier@{addr}')
        nb = re.sub(r'sound-name-prefix = "[^"]*"', f'sound-name-prefix = "{name}"', blk, count=1)
        nb = nb.replace('status = "disabled"', 'status = "okay"', 1)
        assert nb != blk
        sub1(blk, nb)

    # 4. Primary TDM pins (TLMM 138-141), 8 mA, no pull.
    a = '''\t\t\tgpio-reserved-ranges = <0x1c 0x04>;
\t\t\tphandle = <0x3c>;
'''
    pins = ''
    for n, g, f in (('sck', 138, 'mi2s0_sck'), ('data0', 139, 'mi2s0_data0'),
                    ('data1', 140, 'mi2s0_data1'), ('ws', 141, 'mi2s0_ws')):
        pins += '''
\t\t\t\t%s-pins {
\t\t\t\t\tpins = "gpio%d";
\t\t\t\t\tfunction = "%s";
\t\t\t\t\tdrive-strength = <0x08>;
\t\t\t\t\tbias-disable;
\t\t\t\t};
''' % (n, g, f)
    sub1(a, a + '\n\t\t\tpri-tdm-active-state {\n\t\t\t\tphandle = <0x2f0>;\n' + pins + '\t\t\t};\n')

    # 5. q6afe PRIMARY_TDM_RX_0 (24) with the stock sync settings.
    a = '''\t\t\t\t\t\t\t#sound-dai-cells = <0x01>;
\t\t\t\t\t\t\tphandle = <0x108>;
'''
    sub1(a, a + '''
\t\t\t\t\t\t\tdai@18 {
\t\t\t\t\t\t\t\treg = <0x18>;
\t\t\t\t\t\t\t\tqcom,tdm-sync-mode = <0x01>;
\t\t\t\t\t\t\t\tqcom,tdm-sync-src = <0x01>;
\t\t\t\t\t\t\t\tqcom,tdm-data-out = <0x00>;
\t\t\t\t\t\t\t\tqcom,tdm-invert-sync = <0x01>;
\t\t\t\t\t\t\t\tqcom,tdm-data-delay = <0x01>;
\t\t\t\t\t\t\t\tqcom,tdm-data-align = <0x00>;
\t\t\t\t\t\t\t};
''')

    # 6. q6asm MultiMedia1 front end.
    a = '''\t\t\t\t\t\t\tdai@1 {
\t\t\t\t\t\t\t\treg = <0x01>;
\t\t\t\t\t\t\t\tdirection = <0x01>;
\t\t\t\t\t\t\t};
'''
    sub1(a, '''\t\t\t\t\t\t\tdai@0 {
\t\t\t\t\t\t\t\treg = <0x00>;
\t\t\t\t\t\t\t};

''' + a)

    # 7. Card: new name, TDM pins, playback front end and the amplifier back end.
    #    Codec order is the TDM slot order: 0x34, 0x37, 0x36, 0x35.
    sub1('''\t\tmodel = "TB371FCMic";
''', '''\t\tmodel = "TB371FC";
\t\tpinctrl-names = "default";
\t\tpinctrl-0 = <0x2f0>;
''')
    a = '''\t\tmm2-dai-link {
\t\t\tlink-name = "MultiMedia2";
'''
    sub1(a, '''\t\tmm1-dai-link {
\t\t\tlink-name = "MultiMedia1";

\t\t\tcpu {
\t\t\t\tsound-dai = <0x107 0x00>;
\t\t\t};
\t\t};

\t\tspeaker-dai-link {
\t\t\tlink-name = "Speaker Playback";

\t\t\tcpu {
\t\t\t\tsound-dai = <0x108 0x18>;
\t\t\t};

\t\t\tplatform {
\t\t\t\tsound-dai = <0x109>;
\t\t\t};

\t\t\tcodec {
\t\t\t\tsound-dai = <0x181 0x00 0x184 0x00 0x183 0x00 0x182 0x00>;
\t\t\t};
\t\t};

''' + a)
    return s


def main() -> None:
    src, dst = sys.argv[1], sys.argv[2]
    with open(src, encoding="utf-8") as fh:
        raw = fh.read()
    out = transform_dts(raw)
    with open(dst, "w", encoding="utf-8") as fh:
        fh.write(out)


if __name__ == "__main__":
    main()

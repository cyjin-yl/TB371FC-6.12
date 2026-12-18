#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
# Produce a new DTB from the owner-validated R34 diagnostic baseline. No device I/O.
set -euo pipefail
[[ $# -eq 2 ]] || { echo 'usage: prepare-r34-wifi-dt.sh R34.dtb NEW.dtb' >&2; exit 2; }
src=$1 out=$2
[[ ! -e "$out" && ! -L "$out" ]]
test "$(sha256sum "$src" | cut -d' ' -f1)" = 0bd0b4eb197595ba8de1dfee5f78d68292a85f8da6f4e23d4445a483fa09c60c
pcie=/soc@0/pcie@1c00000
phy=/soc@0/phy@1c06000
pmu=/qca6390-pmu
wifi=$pcie/pcie@0/wifi@0
tmp=$(mktemp -- "${out}.XXXXXX")
trap 'rm -f -- "$tmp"' EXIT
cp -- "$src" "$tmp"
[ "$(fdtget -t s "$tmp" "$pcie" compatible)" = qcom,pcie-sm8250 ]
[ "$(fdtget -t s "$tmp" "$phy" compatible)" = qcom,sm8250-qmp-gen3x1-pcie-phy ]
[ "$(fdtget -t s "$tmp" "$pmu" compatible)" = qcom,qca6390-pmu ]
for n in "$pcie" "$phy" /soc@0/pcie@1c08000 /soc@0/pcie@1c10000; do
    [ "$(fdtget -t s "$tmp" "$n" status)" = disabled ]
done
[ "$(fdtget -t u "$tmp" /soc@0/pinctrl@f100000 gpio-reserved-ranges)" = "28 4" ]
if fdtget -p "$tmp" "$wifi" >/dev/null 2>&1; then
    echo 'Unexpected existing Wi-Fi endpoint' >&2
    exit 1
fi
# Preserve the existing PMU supplies and GPIO allocation. In particular this
# is not the historical R151 recipe that removed native RPMh references.
next=0
while read -r h; do
    (( h <= next )) || next=$h
done < <(dtc -q -I dtb -O dts "$tmp" | sed -nE 's/^[[:space:]]*(linux,)?phandle = <(0x[0-9a-fA-F]+)>;$/\2/p')
(( next > 0 && next <= 0xffffff00 ))
fdtput -c "$tmp" "$wifi"
fdtput -t s "$tmp" "$wifi" compatible pci17cb,1101
fdtput -t x "$tmp" "$wifi" reg 10000 0 0 0 0
for spec in vddrfacmn:0 vddaon:1 vddwlcx:2 vddwlmx:3 vddrfa0p8:5 vddrfa1p2:6 vddrfa1p7:7 vddpcie0p9:8 vddpcie1p8:9; do
    supply=${spec%:*}
    node=$pmu/regulators/ldo${spec#*:}
    fdtget -p "$tmp" "$node" >/dev/null
    if ! ph=$(fdtget -t x "$tmp" "$node" phandle 2>/dev/null); then
        next=$((next + 1))
        ph=$(printf '%x' "$next")
        fdtput -t x "$tmp" "$node" phandle "$ph"
    fi
    fdtput -t x "$tmp" "$wifi" "$supply-supply" "$ph"
    [ "$(fdtget -t x "$tmp" "$wifi" "$supply-supply")" = "$ph" ]
done
fdtput -t s "$tmp" "$phy" status okay
fdtput -t s "$tmp" "$pcie" status okay
[ "$(fdtget -t s "$tmp" "$wifi" compatible)" = pci17cb,1101 ]
for n in /soc@0/pcie@1c08000 /soc@0/pcie@1c10000; do
    [ "$(fdtget -t s "$tmp" "$n" status)" = disabled ]
done
ln -T -- "$tmp" "$out"
sha256sum "$out"

# TB371FC driver roadmap: reuse upstream code, close board gaps

## 2026-12-11：以完整硬件模型支撑 Linux 与 macOS 并行适配

三个仓库共用 [QEMU 硬件契约](https://github.com/cyjin-yl/qemu-tb371fc/blob/14fbe6dbd583f208ddc7d881ef53d72dfa2fd538/tb371fc/docs/cross-project-hardware-contract.md)
作为硬件语义、资料来源和跨系统验证的规范入口（固定草案版本；[QEMU #145](https://github.com/cyjin-yl/qemu-tb371fc/pull/145) 尚未合并，默认分支仍是旧合同）。
本仓库负责 Linux 的 DTS、binding、驱动接入和发行版集成；
QEMU 负责板上设备的软件模型；UniXNU 负责 XNU/IOKit 与 macOS 的系统集成。
共享硬件事实和可重复输入，各系统分别提供自己的运行结果。
本节更新后续执行方向；下文旧日期、旧构建位置和既有验收均保留为历史。

### 完整模拟的实现目标

“完整”指逐步覆盖目标板软件可观察的硬件行为：寄存器访问、状态转换、
clock/reset/power 依赖、总线字节、DMA/IOMMU、IRQ、固件交互和恢复语义。
每个设备明确已实现的范围、仍未知的行为和依据；尚未覆盖的部分仍是缺口。
只有完成实际状态转换才能产生数据、完成位、fence 或中断。
对当前模型不支持的操作明确报错或保留未完成状态，禁止构造正常结果。
板级运行使用专用 TB371FC 构建、TCG 和仓库规定的启动 guard。
图形与其他外设均由软件模拟；不得接入宿主 GPU/Vulkan、VFIO、host USB、
宿主物理磁盘或其他硬件转发作为通过路径。
数字时序假设须单列；完成这一目标不自动证明周期精确、模拟电路或真实功耗。

### Linux 下一段接入：复用 MM8013 与双 KTZ8866

[Round 17](research/2026-12-09/README-round17-pm-domains-and-full-9-bus-qemu-probe.md)
固定了当时的 QEMU artifact、overlay、内核和回执，其 MM8013 未建模、
KTZ8866 未绑定结论继续有效，不能用后来新增的模型追认该轮通过。
后续应选择包含下列既有实现的明确 QEMU revision，再生成独立的 Linux 集成结果。

| 接入项 | 应复用的模型契约 | Linux 需要完成的对应工作 |
| --- | --- | --- |
| MM8013 / GENI SE3 | [GENI SE3 与 MM8013](https://github.com/cyjin-yl/qemu-tb371fc/blob/tb371fc/tb371fc/docs/geni-i2c-mm8013.md)：真实 I2C 字节、little-endian word、repeated START、FIFO/SE-DMA 与 SMMU | 核对板级节点、实际 binding、寄存器读取与错误传播；验证 Linux 单位/符号转换与模型原始字的对应 |
| 双 KTZ8866 / SE5、SE11 | [KTZ8866 数字端点](https://github.com/cyjin-yl/qemu-tb371fc/blob/tb371fc/tb371fc/docs/ktz8866-reference.md)：两个独立端点、共享 GPIO54 HWEN、寄存器锁存与复位 | 接好真实 pinctrl/supply 依赖，分别证明两端绑定、写入、readback 与亮度码锁存，继续检查 panel 的后续依赖 |

这两个 profile 均按各自契约显式启用；它们的默认关闭行为保持独立可辨认。
MM8013 未提供的 raw sample 必须保留 NACK，不能填入看似合理的 SOC、温度或电压。
控制读回 UNKNOWN 与总线读取失败是两种结果，驱动不得将后者包装成有效测量。
合成样本只验证转换与传输；真实采样仅对其采集时刻和条件有效。
电量计能被读取，不等于充电器、热保护或电池动态已建模。

KTZ8866 必须由 guest 的有效 GPIO54 输出、OE/mux 与 VIN 条件共同取得 HWEN。
遵守契约的 150 微秒上电稳定时间，不能由 observer 提前置 ready 或补写寄存器。
当前 profile 的虚拟 VIN 是显式数字供电假设；Linux supply graph 仍须独立解决。
不得为消除 probe defer 填入 dummy supply 或悬空 phandle。
两颗芯片的寄存器银行与已确认写入分别核对，不能将一端结果镜像成另一端通过。
readback、锁存亮度码、backlight 注册和 panel probe 分开记录；
它们均不能替代 DSI 包、DSC、实际 scanout、物理亮度或 LCD bias 的验证。

### 接入验证顺序与错误边界

1. 固定 QEMU source/binary、Linux Image/config/modules、DTB、initramfs/rootfs 与固件身份，
   检查所选 profile 实际存在，并核对可复现的构建与启动命令。
2. 先验证 adapter、端点与 driver binding，再验证端到端传输和消费端 readback。
   模块加载成功、设备节点存在和 probe 返回成功分别保留其有限含义。
3. 对已定义的缺失样本、错误地址、传输取消、clock loss 与 reset，
   核对 Linux 错误返回、GENI 状态和端点状态；失败不能产生伪造的成功数据或完成 IRQ，
   错误 IRQ 按各自硬件合同验证。
4. 区分控制器复位、端点掉电、软件复位和整机复位：
   按各模型契约保留已确认写入或恢复默认值，不能统一清零后宣称一致。
5. 新运行记录实际覆盖项、失败项与未运行项；通过条件由独立来源或真机观察支持。
   Linux 与测试同时复制同一张模型常量表，只能证明内部一致。

同一套正常事务和生命周期向量可供 XNU 复用，Linux 与 XNU 各自提供消费端结果。
QEMU 组件测试、Linux guest 集成、XNU guest 集成和物理平板验证分别计数。
Android dump 中的 driver binding 是来源证据，不是 Linux/macOS 功能验收。
本节没有新增运行，也不向 [native acceptance ledger](research/2026-11-23/acceptance.md)
增加 passed；Round 17 和旧 ledger 的状态及证据边界均保持原样。

### 板级身份与二进制来源

对照以设备路径、MMIO 窗口、控制器实例、总线地址及父级连接为主键。
DT phandle 是当前编译产物内的引用编号，不能跨 DTB 按数字直接配对。
I2C adapter 编号随系统枚举变化，同地址的双背光也必须按所属 SE 区分。
GIC SPI/硬件中断号与 Linux 分配的虚拟 IRQ 分开记录，并保留 interrupt-parent、
trigger 和路由；数字不相等本身不能证明硬件接错。

datasheet、Lenovo 公开包、上游/下游源码、近缘 SoC 和真机二进制分别标注来源。
反汇编结论绑定设备/build、文件摘要、符号或偏移、读取范围与推导过程；
同厂、同 SoC、相似函数或字符串不能自动升级为本机硬件事实。
遵守 [SOURCE_PROVENANCE](SOURCE_PROVENANCE.md)，保留冲突与不确定项，
确认权限与来源后再采集所需驱动、内核或固件，避免无关个人数据。
原厂/Apple 二进制、私有 dump、反编译数据库、原始日志和运行回执放在仓库外。
仓库保留源码、接口说明、可复现测试及公开资料引用；历史归档继续按原边界解读。

### 云端执行与协同交付

开发、交叉编译、镜像组装和 QEMU 测试均在已授权云端或 CI 执行。
PVE 及其 VM/容器只承担薄层基础设施，不作为替代开发、构建或仿真环境。
平板承担经授权的资料采集和物理对照验证；云端结果不自动触发刷写或重启。
每个切片通过既有协调入口登记 owner、修改文件、依赖 revision 与验收范围，
先复用其他 owner 已完成的模型，再提交 Linux binding/driver 的最小接入改动。
PR 列出依赖、实际验证和剩余阻塞；统一协调入口使用相关 PR 的讨论。


## 历史快照（2026-11-24）

Original roadmap record: **2026-11-24, Asia/Shanghai**. Project evidence baseline:
`ec42c48405eb3966ca2539e53d96d02a5e725059`.

This roadmap implements the direction in [MAINLINE_STRATEGY](MAINLINE_STRATEGY.md).
It does not label every driver missing and does not award new hardware passes.
Use the existing [44-case owner ledger](research/2026-11-23/acceptance.md) for
results. The classifications below describe engineering work, not readiness
to flash or a percentage of completed hardware.

## Historical continuation — 2026-11-26 (Asia/Shanghai; superseded for next-work scheduling)

This checkpoint uses `main` at
`5c9431bb28327d41948049911cf8c13cb03264bb`. The original device matrix
below preserves its 2026-11-24 evidence. This checkpoint and the linked later
receipts are historical evidence only; the 2026-12-11 section governs next work.

Merged [PR19](https://github.com/cyjin-yl/TB371FC-6.12/pull/19) now includes
[actual Nura R5 direct-root startup](research/2026-11-26/nura-r5-vm-result.md)
through the original BusyBox/OpenRC chain, 15 passing core checks and clean
shutdown. Its guest reports SELinux `enforce=0`, and no dedicated
root-loader/initramfs or board-DT execution is claimed.
[Fedora R5 run04](research/2026-11-24/r5-runtime.md) already completed its
initrd/switch-root path with SELinux Enforcing. These are separate completed
generic-VM results, not outstanding attempts to repeat.

Merged [PR18](https://github.com/cyjin-yl/TB371FC-6.12/pull/18) has 34
passing host C sequence/lifecycle/legacy cases. Its [fresh R6 ARM64
Image/modules/DTB build](research/2026-11-26/tianma-r6-build.md) completed,
and all 84 installed modules passed offline signature verification against
the new public certificate. R6 has not been booted; runtime signing trust
and actual module loading remain unverified. The native ledger is unchanged:
**44 cases, 12 blocked, 32 not run, zero native runs and zero passes**.

### Three entry contracts still to close

| Contract | Established input | Missing proof |
| --- | --- | --- |
| Physical load layout and memory ownership | [PR16's retained second-stage DTB](research/2026-11-24/r5-second-stage-dtb.md) already supplies both observed RAM banks and preserves the intended board compatible. [Android memory accounting](research/2026-11-24/android-memory-topology.md) also resolves the resource-tree totals and aggregate CMA geometry | Individual ownership of 12 dynamic reservations, the remaining mainline/Android reservation differences, firmware/loader exclusions and DMA quiescence. Aggregate size matches are not permission to place the Image, DTB or initrd in those ranges |
| Reachable entry and recovery | [Current-partition backups and the entry audit](research/2026-11-23/boot-readiness.md) exist; [the fixed primary-UDC rescue selector](research/2026-11-23/first-stage-owner-udc.md) was qualified in mocks/reference-kernel execution | Actual ABL/temporary-entry acceptance, the conflicting lock-state observations, physical rescue transport and return to the known baseline. The retained shipping-kernel capture has `CONFIG_KEXEC=n`; the public 4.19 bridge still has no published successful board-entry result |
| One identified board handoff | R5 kernels and both successful distribution VM routes are available; Fedora's root loader already ran, while Nura currently uses direct-root boot | Execute the final Lenovo DT with one exact Image/initrd/root/module/firmware contract and verify the entry state and resulting PID1. Nura's dedicated root-loader remains a separate route-specific task; generic `virt` success cannot qualify the board path |

These are **SYS-01 / SYS-04** dependencies. They build on the completed R5
runtime results and R6 construction. A coherent R6 runtime still needs its
own matching root, module set and signing acceptance. The [acceptance ledger](research/2026-11-23/acceptance.json)
continues to require owner-native evidence for physical passes.

### Next executable simulation step

Add a second-stage load-layout verifier that the board-model QEMU launcher
actually consumes. Reuse the Image/FDT parsers in
[`boot_formats.py`](../scripts/research/boot_formats.py), the pinned
[DTB derivation contract](../scripts/research/derive_second_stage_dtb.py)
and the recorded memory observations. Bind the selected completed kernel
build and root artifacts by their own identities. Carry one matching release
and certificate through the Image, installed module tree and selected root;
R6 construction alone does not qualify an R6 runtime.

For an explicitly chosen **simulated** layout, check the ARM64 header's
`image_size` and `text_offset` separately from file length, address bounds
and alignment, Image/DTB/initrd overlap, known reserved ranges, final board
compatible and the unique effective `module.sig_enforce=1` argument.
Keep structural layout validity separate from physical ownership:
unresolved firmware/loader/DMA conditions must leave native load readiness
blocked.

Then coordinate the existing QEMU owner to consume that checked layout in a
Lenovo board-DT second-stage experiment, retaining the final FDT identity,
entry parameters, early memory/console observations and intended PID1 result.
This is new simulated handoff work, not another Nura staging or direct-root
run, and not a physical boot acceptance result.

For this continuation, stay in isolated host/VM environments: **do not flash,
change partitions or boot slots, alter the boot chain, or reboot the physical
tablet**.

## Evidence to use first

| Evidence | Identity and permitted conclusion |
| --- | --- |
| [Current owner Android baseline](evidence/2026-11-24-live-android-baseline.json) | TB371FC / spinel / ZUI16.0.474 / 4.19.157-perf+; current config, registered input interfaces and driver bindings. No physical Linux or functional input test |
| [Owner research captures](research/2026-11-23/README.md) | Exact panel selection, GPU numeric ID, HID descriptor, peripheral inventories, firmware records and bounded source/binary interpretations |
| [Pinned upstream inventory](evidence/2026-11-24-upstream-source-audit.json) | `torvalds/linux@b6a9fa34ce4187cb69d3c588a4bbffc31ce5db8f`; selected upstream source/match tables. No promise that every path is present in an older stable kernel |
| [R5 construction](research/2026-11-23/research5-services-kernel.md) | Actual Image, joint DT and 84 signed ARM64 modules, with offline signature/CRC checks. No owner native-Linux run |
| [R226 and handoff](../experimental/community-handoff/README.md) | An independent author's bounded hardware results and later failed/unrun experiments. Different unit/card/stack; not transferable owner acceptance |

The vendor DT model string is generic `kona QRD`; product properties identify
this unit as TB371FC. A DT declaration alone is weaker than an observed driver
binding, and neither proves all physical functions work. Keep those distinctions
when the vendor tree contains generic reference-board nodes.

## Platform, graphics and input

| Area / owner evidence | Existing implementation to reuse | Board-specific work and acceptance |
| --- | --- | --- |
| **Boot, CPU, memory, clocks, interconnect, interrupt and IOMMU.** Owner kernel is ARM64 SM8250; shipping kexec is disabled | Upstream `arch/arm64/boot/dts/qcom/sm8250.dtsi`, Qualcomm clocks/pinctrl/RPMh/interconnect, ARM GIC and SMMU infrastructure; the reproduced R5 source and initramfs experiments | Resolve actual loader entry and recovery; preserve correct reservations, DMA ownership, DT and early CPU state. Audit each inherited early-MMU/capability workaround before rebasing. **SYS-01, SYS-04** |
| **GPU Adreno 650.** Owner numeric chip ID is `0x06050002`; `Adreno650v3` is the vendor display name | MSM A6xx kernel catalogue and Mesa Freedreno/Turnip. That exact chip ID already exists upstream; no invented `650.3` compatible is needed | GMU/ZAP/SQE firmware, OPPs, standard Adreno SMMU, real API submission/readback, isolation, recovery and thermal behavior. R5 retains the intended SMMU references. Render-node existence or software Mesa execution is insufficient. **GPU-01–05, THERM-01** |
| **Internal panel and backlight.** Owner selected Tianma NT36532 dual-DSI; stock declares 30/60/120/144 Hz. Two KTZ8866 driver bindings were observed | Upstream SM8250 DPU/DSI, NT36523 panel-family infrastructure; the repository's exact TB371FC panel/dual-backlight implementation, board DTS and display review | Full-frame cold scanout, matching DSC/PPS and packetization, CTL ownership, both links, panel/PHY power sequence, symmetric brightness and actual transitions through every verified mode. 144 Hz is a declared mode, not measured refresh. simpledrm handoff does not complete native DSI. **DISP-01–03** |
| **Touch and native pen.** `NVTCapacitiveTouchScreen` and `NVTCapacitivePen`, SPI bus `001c`; owner capability capture records ten contacts, pressure 0–4095, tilt ±60, hover and two stylus buttons | Existing out-of-tree Novatek SPI/pen code plus compiled 0018/0019 corrections. Upstream `novatek-nvt-ts.c` instead matches I2C NT11205/NT36672A, so a same-vendor filename is not a drop-in driver | Keep the successful error/resource fixes; audit firmware bounds and WDT/ESD paths; implement/review panel-before-touch sequencing and shared mode/pen commands. Test real geometry, physical dimensions, rotations, pen latency and palm rejection. **TOUCH-01, PEN-01–02** |
| **Keyboard and touchpad.** I2C `0018`, HID `17ef:6175`, Lenovo Keyboard Pack for Spinel; 604-byte descriptor already captured | Generic `i2c-hid-of`, HID and `hid-multitouch`; existing wake-GPIO patch and joint input DT | Validate reset/wake/IRQ semantics, actual physical layout, LEDs, gestures, cold attachment, hotplug and wake/resume. Do not import the unrelated `17ef:6127` cover's report protocol. **KEY-01, PAD-01** |
| **Bluetooth pen auxiliary functions.** Current endpoints identify Lenovo Precision Pen 3 on Bluetooth `0005`, `17ef:612b` | Bluetooth/HID userspace and kernel paths once the controller works | Resolve actual auxiliary reports and controls. Keep this transport separate from NVT screen inking and magnetic charging; a Bluetooth endpoint proves neither. **PEN-04** |
| **Magnetic pen charging.** Existing owner records contain the CTN730-related board path, with no charging acceptance | Retained CTN730/stock protocol clues and existing power/input frameworks | Confirm device identity and power/IRQ/firmware contracts, define attachment/charge-state behavior and protection, then implement or adapt the exact driver. No exact upstream CTN730 implementation was established by this review. **PEN-03** |

Detailed source/evidence links:
[GPU identity](research/2026-11-23/gpu-chipid.md),
[graphics audit](research/2026-11-23/gpu-acceleration.md),
[display](research/2026-11-23/display.md),
[input/pen](research/2026-11-23/input-and-pen.md), and
[already built input fixes](research/2026-11-23/input-integration.md).

The panel and input review has already identified concrete integration work;
starting another wholesale touchscreen or GPU implementation would discard that
progress. Conversely, a successful compile of those drivers does not resolve
the full-panel, pen or suspend contracts.

## Connectivity, storage and audio

| Area / owner evidence | Existing implementation to reuse | Board-specific work and acceptance |
| --- | --- | --- |
| **Wi-Fi QCA6390.** Owner PCI `17cb:1101`, subsystem `17cb:0108`; vendor CNSS binding and cached FW `1.0.1.0.1596.0` | Upstream `ath11k/pci.c` has QCA6390 hw2.0; Qualcomm PCIe/MHI/QMI and existing stock-firmware staging | Resolve the actual board-data selector and the mainline loader's board key/API. Cached BDF version/customer/project fields are not `board_id`; do not rename an arbitrary `bdwlan.*` into `board-2.bin`. Test association, throughput, latency, reconnect, power save and coexistence. **WIFI-01–02** |
| **Bluetooth QCA6390.** Stock family and UART path already mapped; current pen endpoints are separately enumerated | `hci_qca.c`/`btqca.c` contain QCA6390 support and `qcom,qca6390-bt`; reuse the declared transport | Match controller ROM and firmware suffix, rails, enable/wake and serial flow control. Test BLE/HID/audio, reconnect and Wi-Fi coexistence. A copied firmware set is not accepted firmware. **BT-01** |
| **USB data and docking.** Owner has a known primary DWC3 controller; current transport/recovery evidence is still limited | DWC3, SM8250 QMP USB3/DP PHY and generic USB classes; existing R226/R209 board PHY/PS5169 work as a scoped reference | Both connector orientations, gadget/host roles, replug, hubs and integrity. Author R226 is peripheral/fixed orientation and only ~3–6 MB/s NCM; SuperSpeed link state is not application throughput. Keep the actual PS5169 separate from older NB7VPQ904M assumptions. **USB-01–02** |
| **DP Alt Mode and Type-C analog audio.** FSA4480 is actually bound; existing DP/redriver descriptions are source clues | MSM DP, QMP combo PHY and upstream FSA4480 mux support | Exact Type-C/mux/redriver topology, orientation and ownership; establish actual PD/alt-mode exchanges before claiming external output. The [optional PS5169 Linux 6.12 backport](research/2026-11-29/ps5169-backport.md) now reuses the Linux-USB v3 submission; exact board power, reset and signal tuning remain to be integrated. PS8830/NB7 are not interchangeable identities. **DISP-04, AUDIO-03** |
| **UFS and microSD.** `ufshcd-qcom` is bound on Android; owner card has its own three-partition layout | Qualcomm UFS and SDHCI; board redriver/timing work and the preserved conservative profiles | Begin with matched board/clock/voltage settings and read-only diagnostics. Do not apply the author's card-identity-specific 150 MHz transition to another card. Check owned-file integrity and recovery before throughput; keep raw partition writes outside performance tests. **STOR-01–02** |
| **Speakers.** Four actual `tfa98xx` I2C bindings at `0x34–0x37`; shared cached request slot says `tfa98xx_QS.cnt` | Upstream SM8250 ASoC/DSP infrastructure plus the already built separate TFA98xx/TFA9894 prototype | Resolve exact silicon/acoustic variant, four independent container choices, TDM slots, DSP routing and full persistent-write/calibration behavior. The prototype is unsigned, unexecuted, has 35 retained warnings and is not in R5's signed runtime. The upstream `tfa989x.c` table matches 9890/9895/9897, not 9894. **AUDIO-01** |
| **Microphones and sound routing.** Owner exposes a kona sound card; WCD938x/SoundWire appear in DT and sound infrastructure | Existing upstream SM8250 machine, codec/SoundWire/Q6 paths and PipeWire/ALSA userspace | Confirm actual codec binding, physical microphone count and routing; then test every microphone, duplex/echo behavior and route changes. Generic WSA881x DT declarations do not override the four bound TFA amplifier observations. **AUDIO-02–03** |
| **FM receiver.** Earlier owner capture bound `rtc6226` and exposed `radio0` | V4L2 radio and audio frameworks, plus exact stock RTC6226 protocol evidence when available | No RTC6226-named driver appears in the inspected upstream radio directory. Determine tuning/control/audio/antenna behavior and implement the specific missing path; test reception and coexistence. Do not silently omit the fitted receiver from completion. **FM-01** |

Detailed sources:
[firmware loader contract](research/2026-11-23/firmware-kernel-contract.md),
[radio board selector](research/2026-11-23/radio-board-selection.md),
[owner USB/entry readiness](research/2026-11-23/boot-readiness.md),
[current peripheral inventory](research/2026-11-23/android-peripheral-inventory.md),
[TFA cached metadata](research/2026-11-23/tfa9894-cached-metadata.md), and
[TFA prototype](research/2026-11-23/tfa-module-prototype.md).

The shared QS slot is registered before asynchronous firmware-load completion.
It is useful request-selection evidence, not proof of all four amplifiers'
successful load, calibration or physical supplier. Preserve both its positive
observation and those limits when preparing an audio candidate.

## Power, cameras, sensors and newly observed functions

| Area / owner evidence | Existing implementation to reuse | Board-specific work and acceptance |
| --- | --- | --- |
| **Fuel gauge.** Current I2C device `mm8013c06` is bound to `mm8013` at `0x55` | Upstream MM8013 power-supply driver and the existing board integration | Confirm binding differences, units, signs, counter semantics and trends against controlled stock measurements. Gauge telemetry does not implement a charger. **PWR-01** |
| **Charging, Type-C/PD and charge pump.** PM8150B/SMB5 configuration; current `smb1396` child is bound under the name `qcom,smb1398-charger` | Upstream PM8150B TCPM/Type-C support, power-supply framework and retained R227–R241 observations | Establish the exact charger/charge-pump variant and registers, input policy, thermal/JEITA/watchdog behavior and one owner for each control path. Inspected `qcom_smbx.c` matches PMI8998/PM660; it does not prove PM8150B/SMB5 or SMB1396 support. Existing polling helpers are reference code, not a complete charger. **PWR-02–03** |
| **Suspend, runtime power and thermal.** Owner Android advertises idle/sleep states and has bounded CPU/GPU power traces | RPMh, cpuidle/cpufreq/devfreq, thermal, remoteproc and per-device runtime/system PM | Measure actual sleep residency, wake sources and rail/device restoration. Test with display/pen/keyboard/radios attached, and match Android conditions. A blank screen or successful suspend callback does not prove whole-system low power. **PM-01–02, THERM-01** |
| **Cameras.** This owner's passive inventory confirms rear/front roles and limited metadata; silicon/module variants remain unresolved | Upstream SM8250 CAMSS/CCI, V4L2 and libcamera; repository S5K4H7 prototype only if the exact fitted module is confirmed | Determine exact sensors, actuator, flash, EEPROM/calibration, clocks, rails and CSI topology. Earlier author's S5K4H7/HI1339 names and generic `cam-sensor` nodes are not sufficient. Validate streaming and image quality, not merely sensor-ID/driver probe. **CAM-01–02** |
| **Video codec.** Android exposes vendor `msm_vidc` interfaces | Existing upstream `qcom,sm8250-venus` implementation and recorded firmware staging | Match firmware/secure-memory/power dependencies, enable the intended DT and test native decode/encode formats through actual applications. GPU-rendered 1080p playback is not hardware decode. **VIDEO-01–02** |
| **Motion, magnetic, ambient/RGB and Hall.** Owner HAL names `icm4x6xx`, QMC630x, TCS3408 and BU52053NVX; current PMIC ADC IIO entries are separate | Existing IIO/input frameworks, relevant ICM-family candidate drivers and Qualcomm DSP/remoteproc infrastructure | Verify exact part revisions and whether access is direct or through the sensor DSP; determine calibration, orientation, timestamp and wake semantics. The author's BMI3x0 inventory must not replace this unit's `icm4x6xx` evidence. A family driver on another bus cannot bypass unimplemented SSC transport. **SENS-01–02, SWITCH-01** |
| **Fingerprint and haptics: new platform leads.** Current Android capture shows `soc:goodix_fp` bound to `goodix_fp` and an input named `qti-haptics` | Existing input/haptic and platform frameworks; exact-device code/protocol must be identified | Registration alone does not establish physical sensor revision, secure-world transport or usable functions. Extend **SYS-02** inventory and add dedicated acceptance cases when the fitted functions are confirmed; do not collect biometric templates or assume these are already covered by the older 44 cases |

The [owner power report](research/2026-11-23/power-management.md) recorded
`real_type=USB_HVDCP_3` with **`pd_active=0`**, despite abstract `USB_PD`
labels. Preserve that difference. A working fixed 5 V sink, a USB PD contract,
HVDCP fast charging and a switched charge pump are different capabilities.
Changing a displayed type string or repeatedly servicing a watchdog is not
equivalent to reproducing the stock charging stack.

R231 and TCPM must not concurrently own charging/Type-C registers. Integrate
policy through normal kernel subsystems, with explicit ownership of limits,
reconnect and fault handling. Keep stock protections while measuring the
actual negotiated protocol and battery/input behavior; disabling protections
or forcing a requested rate cannot satisfy the existing acceptance target.

## How to turn this matrix into focused changes

### 1. Preserve existing work and identify the smallest missing contract

Before coding, name the exact source/config/DT/firmware version and the
observed gap. Choose among:

- **Board integration:** DT graph, regulators, pinctrl, clocks, firmware path
  or calibration mapping for an already supported controller.
- **Driver correction or extension:** a specific callback, match entry,
  protocol feature or failure path missing from an existing implementation.
- **New device implementation:** only where an exact protocol/device still
  lacks a usable implementation, such as an unresolved charging or accessory
  path. Reuse the relevant standard kernel subsystem.
- **Evidence gap:** identify the part, transport or real failure before
  inventing a driver requirement.

Do not classify a device as unsupported merely because its node is disabled
in a diagnostic DT. Do not classify it as supported merely because a module
or matching family exists. Keep disabled nodes, firmware presence and runtime
results in separate fields.

### 2. Keep one reviewable unit per dependency

For a board description, submit its binding and DTS with verified electrical
properties. For a framework fix, explain why it belongs in that framework
and test other affected paths. For a new driver, document protocol, firmware,
power/IRQ lifecycle, error handling, recovery and concurrency. Keep temporary
instrumentation separable from the proposed production path.

The [pinned upstream inventory](evidence/2026-11-24-upstream-source-audit.json)
is a starting point for that review. Its filename/match-table negative results
are deliberately bounded; inspect relevant mailing-list series and newer
source revisions before starting a replacement implementation. Preserve
third-party copyright/license information and follow
[SOURCE_PROVENANCE](SOURCE_PROVENANCE.md) for donor source status.

### 3. Validate one physical stack, then combinations

Use the existing ledger's source/config/DT/Image/module/firmware/userspace
manifest and its Android comparison profiles. First prove the specific driver
behavior on the owner's tablet, then repeat across cold start, runtime idle,
hotplug, screen mode changes and system sleep. Finish with the daily-use,
high-refresh/pen, media and connected-sleep combination tests.

Numeric goals already belong to the ledger; do not replace them with generic
claims such as “smooth”, “USB3” or “GPU enabled”. Record errors and unmeasured
combinations. A firmware-file hash or an enumerated input endpoint is useful
identity evidence but cannot close a functional, quality or energy case.

## Share hardware evidence without conflating operating systems

The canonical owner observations and tested protocol vectors should be linked
from [QEMU's hardware contract](https://github.com/cyjin-yl/qemu-tb371fc/blob/docs/mainline-hardware-contract-20261124/tb371fc/docs/cross-project-hardware-contract.md)
and [UniXNU's hardware contract](https://github.com/cyjin-yl/UniXNU-tb371fc/blob/docs/mainline-hardware-contract-20261124/docs/CROSS_PROJECT_HARDWARE.md).
Keep each consumer's limitations explicit. QEMU implements a model; Linux
implements its own kernel/device APIs; XNU needs its own platform and IOKit
integration. Shared register facts, firmware protocols, HID descriptions and
test expectations reduce duplicated reverse engineering. They do not make
Linux modules directly usable in macOS 27 or prove that a model matches all
physical timing, power and security behavior.

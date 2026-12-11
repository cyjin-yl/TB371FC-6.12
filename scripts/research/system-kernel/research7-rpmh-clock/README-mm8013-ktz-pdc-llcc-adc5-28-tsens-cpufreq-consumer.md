# CPUFreq 第九个独立消费者：SO01、DF01 与新 icc1 bundle

本 profile 在 ADC28/TSENS 消费者之上增加三条 CPUFreq policy 的库存、六次频率请求、实际驱动 getter 和 L3 ICC 请求的联合验收。它是显式 synthetic QEMU reference。频率来自固定公开主线 DTS 与合成 ROM 的交集；这些频率、ROM 电压、时钟反馈和 ICC 状态都不是本台平板的物理校准或测量结果。

入口是 [mm8013_ktz_consumer.py](mm8013_ktz_consumer.py) 的 --cpufreq-reference。八个既有 selector、原 DTS 文件、原 R17 Image/15 模块输入和各自判断继续保留。新 profile 不能回退到旧 Image 或旧签名模块。

## 两个独立的输入资格

第九个 profile 同时要求以下两类已经实际生成、核验并由调用方固定 SHA256 的输入。源码存在或普通测试成功不能代替它们。

| 输入 | 必需合同 | 本消费者核对的内容 |
| --- | --- | --- |
| 新 Linux public bundle | schema 为 tb371fc-icc-kernel-bundle-v1，qualified_bundle=true，release 为 6.12.114-tb371fc-icc1；physical_or_guest_qualification=false | 外部 bundle.json SHA；Image、config、证书、Module.symvers、modules.builtin、modules.order 和全部 15 模块的精确 bytes/SHA/mode；Image 内 IKCONFIG 和证书；模块 ABI、PKCS#7 尾部和生产者签名资格 |
| 实际 QEMU ELF/source/guard | 现有显式 QEMU artifact contract，另核 SO01、DF01 和 TSENS VERSION 实现的源码 SHA | 使用已核 ELF 的私有副本和描述符启动；运行前后 ELF/launch inputs 身份保持；原 canonical model-only guard |

bundle.json 自身不在 public_files 内，因此其 SHA 必须作为独立参数提供。没有默认 artifact ID、下载 URL、占位 SHA 或自动选取“最新”产物。目录必须恰好含上述 21 个 public payload 和 bundle.json；根路径本身必须是直接目录，读取与保留复核两入口都先拒绝根符号链接，不调用 resolve() 将它转换为已接受路径。未知文件、子项符号链接、缺项或文件变化均拒绝。私钥不属于输入。

配置必须明确保持 MODULE_COMPRESS=n，缺少该项也拒绝。Linux 6.12.114 没有 MODULE_COMPRESS_NONE 这个配置符号，不能拿它代替真实开关。还要求 MODULE_SIG、MODULE_SIG_ALL、MODULE_SIG_FORCE、SHA512/RSA、MODULES、ARM_QCOM_CPUFREQ_HW、CPU_FREQ、CPU_FREQ_GOV_PERFORMANCE 和 INTERCONNECT_QCOM_OSM_L3 为内建的相应配置，保留独立 icc1 release。模块禁止使用旧 R17 字节；所有 15 个模块必须属于与新 Image 相同的构建/签名 cohort。

生产者用该次生成的公钥证书实际验证模块签名。接收端重算签名载荷身份、ABI、证书与 Image 的绑定，并明确记录 consumer_cryptographic_reverification=false；它没有另行执行密码学签名验算。真正 guest 中仍由 MODULE_SIG_FORCE 执行内核模块加载检查。沿用的 184 项只实际加载 KTZ 模块，不能把它推广为另外 14 个模块全部运行成功。

生产者的 dependency_closure.modules_dep 是原 modules.dep 文件的 {bytes, sha256, mode} 身份，接收端严格检查这三个字段的类型、正有界长度、完整 SHA256 和权限格式；它不是逐模块依赖表。固定 [f280 生产器](https://github.com/cyjin-yl/TB371FC-6.12/blob/f280a8b3623825d2dd8fe3aaf7930613cce697c7/scripts/research/build/icc_kernel_bundle.py) 在返回这份身份前，分别检查 modinfo 的 depends 名称和 modules.dep 的路径都限于选定 cohort。公开的 21 个 payload 没有原始 modules.dep，因此接收端不能独立重算该文件 SHA 或重做 depmod 图比较，也不宣称两种依赖表示逐边完全相等。摘要明确记录 producer_dependency_closure_verification=true、consumer_dependency_graph_reverification=false；依赖资格仍绑定外部固定 manifest 与 producer，不能由身份字典本身替代原始图证据。

构建工具只替换旧 initramfs 中的 init 和全部 15 个模块，其他 archive entry、权限和内容保持。新 Image 从已资格 bundle 复制。这里的 kernel_rebuilt=false / modules_rebuilt=false 表示本输入工具没有再编译或重签；新内核及模块的生产资格属于独立 bundle producer。构建记录和运行记录都保留该 producer commit/tree、source_commit 和 public_files 身份。

## 精确 DTS 差分

新 DTS 是 [sm8250-lenovo-tb371fc-mm8013-ktz-pdc-llcc-adc5-28-tsens-cpufreq-qemu-6.12.dts](../../../../mainline-port/arch/arm64/boot/dts/qcom/sm8250-lenovo-tb371fc-mm8013-ktz-pdc-llcc-adc5-28-tsens-cpufreq-qemu-6.12.dts)。它继承第八个 TSENS DTS。

相对第八个 profile，仅改变 model、consumer-profile，增加五个显式 synthetic CPUFreq/L3 chosen 属性，将 /soc@0/interconnect@18590000 的 status 从 disabled 改为 okay，并在本 overlay 内精确禁用 crypto@1dfa000、pmu@9091000、pmu@90b6400、usb@a6f8800、video-codec@aa00000、display-subsystem@ae00000 六个非必要 ICC consumer。UFS 节点 /soc@0/ufshc@1d84000 保持 okay。该 L3 节点的 reg 仍是 0x18590000/0x1000。CPU/OPP/ICC/IRQ 的边、单元和 phandle 均不另造。

旧禁用来自固定 62405dd 的 [R16 QEMU full-probe DTS](https://github.com/cyjin-yl/TB371FC-6.12/blob/62405dd519b2fffc7e9b5db1d90227a67990ff42/mainline-port/arch/arm64/boot/dts/qcom/sm8250-lenovo-tb371fc-round16-qemu-full-probe-6.12.dts)：第 84 行开始的注释说明历史 QEMU #123 尚未映射 L3 MMIO，因而规避外部 abort。该文件为 2,333 B，SHA256 为 5591fb9ad75d49834c6fc0010e0b35cefddebf77594bc6a85877155a389267e8。新门严格要求这一 disabled→okay 变化；八个旧 DTS 仍保留原禁用。

CPU0、CPU4、CPU7（以及各自相关 CPU）原有的两个 interconnect path 保持：

1. GEM_NOC MASTER_AMPSS_M0 → MC_VIRT SLAVE_EBI_CH0。
2. EPSS_L3 MASTER_OSM_L3_APPS → EPSS_L3 SLAVE_OSM_L3。

主机 DT 检查逐条核对全部八个 CPU 的 domain、clock、OPP 和两条 ICC edge；PID1 再读取 CPU0/4/7 的实际 DT cells、policy symlink 和 provider driver/of_node。观察到绑定不能单独证明 ICC 请求已经到达模型，后者还需要完整 MMIO trace。

CPUFreq 必须保留三个 LMH 中断声明。固定驱动在有 IRQ 时，cpuinfo_cur_freq 才调用 LMH-aware getter 读取 DOMAIN_STATE+0x20；无 IRQ 时会改用 PERF 请求表。L3 必须保留 compatible 的 SM8250 专用匹配顺序，其 performance 寄存器是 +0x320。不能误选通用 EPSS L3 的 +0x90。

## 合成频表与运行顺序

| domain / policy | 相关 CPU mask | SO01 四行 L | 四个可用频率 kHz |
| --- | --- | --- | --- |
| D0 / policy0 | 0x0f | 21、27、32、36 | 403200、518400、614400、691200 |
| D1 / policy4 | 0x70 | 37、43、49、55 | 710400、825600、940800、1056000 |
| D2 / policy7 | 0x80 | 44、50、56、62 | 844800、960000、1075200、1190400 |

名义 XO 为 19.2 MHz；SO01 identity 为 0x534f3031；DCVS control 明确为 shared zero。DF01 identity 为 0x44463031，其四个合成 L3 请求频率为 307.2、614.4、1228.8、1843.2 MHz。原 XO01 四行模型没有被此 Linux profile 改写。

PID1 先核三条实际 policy、related/affected CPU mask、qcom-cpufreq-hw driver、四行 frequency inventory 和 performance governor。在写入 governor 或发起任何频率转换前，它枚举 qnoc-sm8250 的 11 个与 osm-l3 的 1 个 ICC provider，核对各自 DT #interconnect-cells，并有界等待全部 12 个 state_synced 精确等于 1。等待上限为 120 秒 guest monotonic 时间、10ms 轮询；缺项、多项、错误 cell 数、超时或非 1 状态均失败。它把三域都约束在各自最低行，再按以下顺序请求：

D0 高→低，D1 高→低，D2 高→低。

升频先更新 max 再更新 min；降频先更新 min 再更新 max。每次等待都有次数与三秒 guest monotonic 上限，并读回 min、max 和 cpuinfo_cur_freq。随后重新读取三个 domain，核目标状态和 peer 仍处于最低行。scaling_cur_freq 可能来自架构计数或缓存，本片不拿它代替驱动实际 getter。

协议 TB371FC_CPUFREQ_REFERENCE_V1 固定为 56 条记录：1 个 synthetic 配置、2 个 provider、1 个十二 provider ICC sync 摘要、3 个 policy、12 行 frequency、3 个 live ICC edge、3 个最低态准备、6 个请求开始、6 个请求完成、18 个三域反馈、1 个最后完成记录。全部使用继承的整条 /dev/kmsg 输出；非完整写入、短写、错误、重复、顺序变化或缺项拒绝。ICC sync 记录还严格核对 11/1/12 库存、轮询次数、120 秒上限和每次轮询至少 10ms 的间距。最后完成记录在原 184 项结束后发出。

## 请求、ICC 与实际反馈的联合门

固定 qcom_cpufreq_hw_target_index() 先写 PERF+0x320，再调用 dev_pm_opp_set_opp()，而且没有把后者的返回错误传播给 target_index 的调用方。所以一次 sysfs 写成功、min/max 成功读回，甚至 CPU 模型请求值变化，都不能单独证明 ICC 成功。

完整 trace 验收会：

- 消费所有 CPUFreq/DF01 地址范围内的 MMIO，严格匹配 leaf 名、32-bit 宽度、地址、CPU 和只读/可写行为；共享 DCVS 不接受 +0x324 等每核 PERF 写。
- 要求三个 CPUFreq probe 的 ENABLE、已知 DCVS0、FREQ/VOLT 交替读取和重复末行终止，以及 L3 的 ENABLE 和 DF01 末行终止。
- 独立模拟已请求的 SO01 index；每次 DOMAIN_STATE 读都必须报告当前未节流 L 值。PERF 读回不能代替 DOMAIN_STATE。
- 在完整请求序列中寻找唯一的最后六次目标请求，并要求它们开始前三域均在最低态且已读到真实 DOMAIN_STATE。额外、重复或次序错误的末段请求拒绝。
- 对六个选定区间分别要求 OPP peak 经三个域聚合、除以 32-byte bus width，再按 DF01 向上选择的 L3 请求。顺序必须为 index 1、1、2、1、2、1；其后还须读到全部三个域的正确 DOMAIN_STATE。
- 同一 immutable trace snapshot 同时供应 PDC、LLCC、ADC5、TSENS 和 CPUFreq 域，最后重新比较具名原件。唯一 reason=6 必须位于实际 EOF。改变或遗失原件不能换成失败时的新快照来取得资格。

Linux interconnect/core.c 在 provider 没有 get_bw 时把初始 peak 设成 INT_MAX，直到所有 ICC provider 完成 icc_sync_state 才解除初始下限。osm-l3 没有 get_bw，因此前缀可能合法写 DF01 index3。本 profile 在转换前禁用上述六个非必要 consumer，并等待全部 12 个 provider 的 state_synced=1，避免 strict fw_devlink barrier 长期保留该 floor。接收端记录这些非选定写入，不把它们算成六次目标 ICC 请求，也不仅凭该数值就宣称它一定来自 boot。若选定转换仍只得到 index3，新门明确失败并指出可能尚未解除的 ICC sync floor；不会禁用其他依赖、改数据表或放宽这个门。

串口 monotonic 时间限定 guest 等待顺序；通用 MMIO trace 没有对应的串口时间戳。本片以唯一完整末段状态序列关联同一次 guest，并保留每条相关原始行号，不宣称串口时间戳与每条跨 CPU MMIO 有一对一时间因果。通用 write trace 出现在设备 callback 完成之前，必须结合后续实际状态读与成功完成的 guest 一起解释。

L3 MMIO 证明请求被模型消费，不能证明物理 L3 时钟、缓存性能、DDR 实际流量或电压已经改变。此 profile 不刺激 LMH 中断，也不测试 CPUFreq reset/suspend。相关 LMH IAR 出现会使这个未节流 reference 合同失败。

## 构建、运行和 CI 边界

先取得并独立核实真正 qualified 的 public icc1 bundle 和合格 QEMU artifact，再设置下面的路径与完整 SHA 环境值。下面没有提供任何假定的 bundle hash。

~~~sh
python3 -B scripts/research/system-kernel/research7-rpmh-clock/mm8013_ktz_consumer.py build \
  --linux-source "$CPUFREQ_LINUX_6_12_114_SOURCE" --dtc /usr/bin/dtc \
  --cpufreq-reference \
  --icc-kernel-bundle "$CPUFREQ_BUNDLE_DIR" \
  --icc-bundle-sha256 "$CPUFREQ_BUNDLE_SHA256" \
  --tsens-reference-version 0x20030000 \
  --tsens-reference-temperature-millicelsius 25000 \
  --tsens-reference-boot-enable-mask 0xffff \
  --output "$CPUFREQ_NEW_INPUTS"

python3 -B scripts/research/system-kernel/research7-rpmh-clock/mm8013_ktz_consumer.py run \
  --qemu "$CPUFREQ_QEMU_ELF" --qemu-source "$CPUFREQ_QEMU_SOURCE" \
  --qemu-contract "$CPUFREQ_QEMU_CONTRACT" \
  --qemu-contract-sha256 "$CPUFREQ_QEMU_CONTRACT_SHA256" \
  --icc-bundle-sha256 "$CPUFREQ_BUNDLE_SHA256" \
  --artifacts "$CPUFREQ_NEW_INPUTS" --output "$CPUFREQ_NEW_RUN"
~~~

TSENS 的三个值是明确的合成测试输入，包括 minor3 的 watchdog 配置分支，不代表本机版本、真实温度或温控 IRQ。它们继续由原 TSENS 合同验证。

普通 inputs workflow 保留原八个完整 build 命令，新增普通 CPUFreq 合同测试，以及第九个 PID1/DT 的单独源码编译。这个步骤明确输出 qualified_icc1_bundle=false、runnable_inputs_built=false、guest_started=false，且不生成或调用第九个可运行 inputs build。缺 bundle 时不得把旧 Image 套到新 PID1 上，也不得把单纯编译当作 native CPUFreq 成功。

所有输入、完整原始日志与运行回执都留在仓库外。新 build.json 增加 icc_kernel_bundle 与 cpufreq_dt_sources；原五个 artifact 名称保持。run.json 增加同一 bundle 身份、cpufreq_model_sources、cpufreq_mainline_sources，以及仅在全部域和原件检查成功后出现的 cpufreq_reference / cpufreq_reference_trace。后者保留同一 trace 身份、六条请求与 L3 vote/DOMAIN_STATE 行号和未选定记录数量。

## 固定主源与可证明边界

主线版本固定为 Linux v6.12.114。现有 CI 下载 tar 的 SHA256 为 7a8589912bd7a8adb07fed074283652cf482a35facef8954554654f0154b4af3。第九输入构建另核 sm8250.dtsi 和两个 ICC binding header 的固定 SHA，以免借用别的版本的 OPP 或 ID。

- [qcom-cpufreq-hw.c](https://github.com/gregkh/linux/blob/v6.12.114/drivers/cpufreq/qcom-cpufreq-hw.c)：CPU0 ICC probe、OPP 与 LUT 交集、shared DCVS、+0x320 请求和 +0x20 LMH getter。SHA256 10cd5ed4531401700772c7056f8aa095d70621db5c8d70c1953daf3513f7b122。
- [osm-l3.c](https://github.com/gregkh/linux/blob/v6.12.114/drivers/interconnect/qcom/osm-l3.c)：SM8250 +0x320、32-byte bus width 和请求向上选档。SHA256 9c03f32618d72661098a013cac0714afefe7b2ffb73232f13ec3313e9d9781d0。
- [interconnect/core.c](https://github.com/gregkh/linux/blob/v6.12.114/drivers/interconnect/core.c)：peak 聚合、INT_MAX 初始下限和 icc_sync_state。SHA256 f910bf02fbfd335ebb87558c8146c4896abf0d4c056480fd4d182e25ea5336ff。
- [opp/core.c](https://github.com/gregkh/linux/blob/v6.12.114/drivers/opp/core.c)：每个 OPP path 的 ICC 请求顺序及错误返回。SHA256 b35dc32112ae9ea54c231cd56e254ea68d8a89fda95ee1de85ce0bac028655d9。
- [sm8250.dtsi](https://github.com/gregkh/linux/blob/v6.12.114/arch/arm64/boot/dts/qcom/sm8250.dtsi)：三域 17/18/21 OPP 库存与 CPU/ICC/IRQ 声明。SHA256 e3d1dedd45c0c84b84ae11e5b46038f148199d2ec218808c676688a95158d3af。这里是公开主源声明，不能冒称重新读取了当前 sealed DT 或物理 LUT。
- [kernel/module/Kconfig](https://github.com/gregkh/linux/blob/v6.12.114/kernel/module/Kconfig)：真实 MODULE_COMPRESS 布尔项；本片只接受明确不压缩的同批 .ko。
- [SO01 模型源码](https://github.com/cyjin-yl/qemu-tb371fc/blob/d0c26e9c210efe06dc3eb70e9bed8826b731215a/hw/misc/qcom-cpufreq-hw.c) 与 [DF01 模型源码](https://github.com/cyjin-yl/qemu-tb371fc/blob/d0c26e9c210efe06dc3eb70e9bed8826b731215a/hw/misc/qcom-devfreq-fw.c)：仅接受对应固定实现 SHA，分别为 c428fd2085e128915290610d8ce48423066f9e40bf6f364909e029c07d7471ea 和 ce529e9ce637958039c7072512628b1ccd757a5b7aaf80ac59a04edb398d21fe。

统一硬件事实与跨 OS 边界继续遵循 QEMU [cross-project-hardware-contract.md](https://github.com/cyjin-yl/qemu-tb371fc/blob/d0c26e9c210efe06dc3eb70e9bed8826b731215a/tb371fc/docs/cross-project-hardware-contract.md)。继承的 initcall_blacklist 仍覆盖显示/GPU/视频 CC、UFS/USB/SDHCI 等未执行路径；FSA active、原 184、ADC28、TSENS 与本 CPUFreq reference 的联合通过，也不能称整板、物理电源管理或 macOS 启动已经完成。

## 默认关闭的 UFS 原生消费者扩展

UFS 扩展仅接在本 CPUFreq profile 上。输入构建和运行都必须显式添加
`--ufs-reference`；两处开关、build.json 中的
`ufs_reference_configuration` 和编译宏 `CONSUMER_UFS_REFERENCE=1`
必须一致。未启用时原九个 profile、DT、blacklist 和运行参数保持原行为。
它不修改 full DT 的供电、PHY、IOMMU 或两条 ICC 路径；只从启动参数中
移除 `ufs_qcom_pltform_init`。CPUFreq overlay 已精确禁用 USB consumer，UFS
节点保持 okay；显示、SDHCI 等其余限制继续保留。

运行前从同一已验证 bundle 的 config 确认 SCSI、SD、UFS core/platform/QCOM、
QMP 父选项与 UFS PHY、ARM_SMMU 和默认 strict DMA 全为 built-in。
模块形式的 QMP UFS 不能依靠这份只装载既有 KTZ 模块的 PID1 自行闭合；
本扩展不添加或绕过模块签名，也不改变原十五模块集合。
config 声明仅是前置条件，实际 IOMMU group 的 `type` 仍必须读到 `DMA`。
这里观测的是默认 domain 类型；本片未逐笔观测 DMA 交易，不能单凭该字段
证明每笔请求都完成地址转换。对应字段名是 `iommu_default_dma_strict`。

每次运行在新的仓库外运行目录中独占创建 `ufs-reference-lun0.raw`：
64 MiB、全零、LUN0。它是明确的合成存储输入，不含 stock 分区或六 LUN 内容。
现有 model-only guard 验证 file/raw backend 和 ufs-lu；QEMU 通过保留的文件
描述符打开同一 inode。该盘属于可变运行输出，不能放入要求字节不变的
Image、DT、initramfs 或 QEMU ELF 快照集合，也不能用 handoff 或 identity
mapping 代替真实 Linux SMMU 设置。

新 PID1 在核对原 profile/model 后、原 CPUFreq 采样之前执行十四项独立检查：
HCI/PHY binding；由真实 sysfs 链确认 HCI→SCSI LUN0→block 归属；
默认 strict DMA domain 类型；块设备打开；4096-byte 逻辑块与 64 MiB 容量；
32 KiB 对齐 direct write、fsync、direct read，以及 close/reopen 后再次读回。
它通过既有完整 printk record 接口写出四条身份、十四条检查和一条结果。
UFS 失败会输出实际有限结果并继续原设备观测，不把 CPUFreq 失败改成成功。
`fsync_rc` 只记录真实 fsync 系统调用返回值。Linux 可以在无 writeback cache
或设备不支持该操作时把空 flush 完成为成功，因此它不证明已发送
SYNCHRONIZE CACHE，也不证明物理持久性；本片不改变 cache mode 或添加这项资格。

数据通路复用固定 QEMU
[ufs-guest.c](https://github.com/cyjin-yl/qemu-tb371fc/blob/ad2753c6ad799f1f5d6016d0e8b71ac3726a1afa/tb371fc/tests/ufs-guest.c)
的普通测试语义：32 KiB 位于 4 MiB，字节 i 为 `(i * 37 + 0x61) & 255`。
主机从同一个磁盘描述符独立读回完整 64 MiB：指定范围必须等于该 pattern，
其余字节必须仍为零。只比较前后 SHA 不足以通过这项门。
既有 clean smoke kernel／生成 DT 的通过不能代替本 full DT 的真实 probe；
本片也不验证 RPMB、ICE、真实闪存或物理校准。

build.json 的新增字段是 `ufs_reference_configuration` 和
`ufs_kernel_config`。launch.json 还记录不可变的 `ufs_fixture_initial`
与 `ufs_fixture_fd`；run.json 保留这些值，并新增 `ufs_reference` 子结果。
最终磁盘身份只写入 `ufs_reference.final_disk`，不覆盖初始身份。
子结果单独记录原串口快照身份、逐项结果、主机盘内容核验和保留检查。
仅在固定来源/ELF已准入、QEMU 与所有不可变 launch FD 在退出后核验、
原串口 snapshot 与保留文件一致、盘内容独立正确时，UFS 子项才可通过。
超时、异常退出或无法验证的输入不会取得该子项资格。

原 CPUFreq 的 56 records、六次转换、十八条反馈、十二 provider sync 摘要、真实 DOMAIN_STATE 和 L3
逐项判断保持不变。UFS 子项通过可以与原总验收失败同时出现；原 error、三个整体状态 flag
及其他 domain 结果不会由 UFS 子项覆盖。总验收全部通过还必须满足 UFS
子项，因此 UFS 缺失、失败或不完整也不能取得新的整体成功。

正常 source CI 在原八个输入构建和第九项 CPUFreq DT 契约检查之后，复用已经安装的交叉编译器和相同严格 flags，
实际编译一次 UFS 宏开启的 PID1，并保存 ELF/source SHA、尺寸、实际编译参数、
compiler 版本和 checkout commit。仅上传这个编译所得 ELF 与 compile-only.json。
该步骤明确 `qualified_icc1_bundle=false`、`runnable_inputs_built=false`、
`guest_started=false`、`ufs_native_probe_executed=false`。
它只证明新 C 分支编译；真实 probe、完整存储请求和本 profile 的联合验收
仍需后续明确启用后的正常运行。

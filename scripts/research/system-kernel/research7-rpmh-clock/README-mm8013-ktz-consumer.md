# 第九个 CPUFreq reference 入口

新增 [CPUFreq SO01/DF01 消费者](README-mm8013-ktz-pdc-llcc-adc5-28-tsens-cpufreq-consumer.md)。它必须另行提供经过资格确认的 icc1 Image 与同批 15 个签名模块、外部 bundle.json SHA 和支持 SO01/DF01 的实际 QEMU artifact；八个既有输入与运行路径保持。普通 CI 仍完整构建原八个 profile，第九个只做 PID1/DT 源码编译并明确不构成可运行输入或 guest 结果。

# MM8013 / 双 KTZ8866 Linux 消费者切片

本入口把已存在的 QEMU MM8013、GENI I2C、GPIO54 和双 KTZ8866 行为接到
保留的 Linux `6.12.114-tb371fc-round17` 内核与签名模块上。它是独立实验定义，
不修改 Round 17 的 DT 构建器、旧日志、旧 ledger 或历史结论。

共享硬件语义以 QEMU 的
[cross-project-hardware-contract.md](https://github.com/cyjin-yl/qemu-tb371fc/blob/tb371fc/tb371fc/docs/cross-project-hardware-contract.md)、
[MM8013 模型](https://github.com/cyjin-yl/qemu-tb371fc/blob/tb371fc/tb371fc/docs/geni-i2c-mm8013.md) 和
[KTZ8866 模型](https://github.com/cyjin-yl/qemu-tb371fc/blob/tb371fc/tb371fc/docs/ktz8866-reference.md)
为准；Linux 的逻辑适配器编号与 Android 编号分别解释，不把 phandle 数值当硬件事实。

## 本切片检查什么

- MM8013 启动时 `raw-samples` 明确为空。18 个支持但没有提供样本的 word 必须返回
  主线 GENI 的 `-ENXIO`（`-6`），不能将初始化的 RX 缓冲区解释为电压、电量或温度。
  [Linux 6.12.114 的 NACK 映射](https://git.kernel.org/pub/scm/linux/kernel/git/stable/linux.git/tree/drivers/i2c/busses/i2c-qcom-geni.c?h=v6.12.114)
  与下游 Android 的 `-ENOTCONN` 不同；还必须联合 CONTROL 成功和错误后恢复，
  才能排除整个端点缺失，单个 `-6` 不能证明 unknown sample 行为。
- CONTROL `0x0008` 的读取保持 `BATID=UNKNOWN`。上游驱动继续不绑定，
  `power_supply/mm8013` 不出现；这是身份未知的边界，**不是电池驱动适配完成**。
- 非法 CONTROL 返回错误后，正常 CONTROL 仍能完成。`0x30` 仅在 guest 显式写入后
  验证 writable latch 的回读；该测试值不代表真机充电电压，也不是注入的采样值。
- 两片 KTZ 使用已有共享 fixed-regulator `hwen-supply`，由 GPIO54 所有者提供
  150 us 启动约束。不得换成 dummy regulator，不猜测 VIN rail 或电压。
- 保留的签名 KTZ 模块必须成功加载，两片必须真实绑定；随后经标准 backlight
  sysfs 写入 0、1、512、1027、2047、128，并分别从两条 I2C 总线回读寄存器
  `0x04/0x05/0x08`。越界 brightness 2048 必须失败且硬件值保持不变。
  初始值按保留的主线驱动与该签名模块校验为 1200；不能套用旧 backports 副本的 128。
  driver binding link 在 probe 完成前就可能存在，因此 PID1 有界轮询两片的
  `0x04/0x05/0x08`，待两组都编码为 1200 后才重新采集一次初始值与寄存器证据。

PID1 在任何 I2C 或 brightness 写入前检查专用 QEMU DT 身份与内核 release。
该身份约束用于防止把诊断 initramfs 误用于保留的真机配置；不声称它是安全隔离机制。
本切片不读取或使用真机私有 dump，不需要重新构建内核、签名模块或取得签名私钥。

独立的 `build --pdc-legacy` profile 进一步消费已有 PDC 软件模型，见
[PDC legacy consumer](README-mm8013-ktz-pdc-consumer.md)。它有自己的 DT 身份、
有界链接观察与 MMIO trace 验收，不改变这里两个历史 profile 或其 184 项序列。
第四个 `build --llcc-reference` profile 在该基础上消费 LLCC 控制初始化，见
[PDC + LLCC consumer](README-mm8013-ktz-pdc-llcc-consumer.md)，旧三个 profile 保持。
第五个 `build --adc5-events` profile 在 LLCC 基础上，通过真实 IIO driver 请求两次
参考 ADC5 转换，并核对独立 IRQ 计数、SPMI 两层 ACK 与 GIC 生命周期，见
[PDC + LLCC + ADC5 events consumer](README-mm8013-ktz-pdc-llcc-adc5-consumer.md)。
它拒绝 STATUS1 轮询或 100 ms 超时回退冒充 IRQ；前四个 profile 的硬件与运行参数保持，
共享日志门一并收紧快照与终点要求。
第六个 `build --adc5-multi-events` profile 消费现有三颗 ADC 的 ref0/ref1，共六次，见
[三端点 ADC5 events consumer](README-mm8013-ktz-pdc-llcc-adc5-multi-consumer.md)。
每次完整 `/proc/interrupts` 读取同时记录三个 child；目标须独立增加1，另外两者的逐 CPU
向量保持。它使用独立 marker、1024行上限与 mode1 trace 合同，保留旧 single ADC 的
512行预算及 mode0/mode1 验收，不增加 DT 通道或执行额外两次 single 请求。
第七个 `build --adc5-28-multi-events` profile 使用独立 DT 身份，观察 28 个 IIO
input 名称及 label metadata，并在同一 trace 核对主线 probe 的 3/4/3 次版本读取，见
[28 通道 metadata 与六 reference consumer](README-mm8013-ktz-pdc-llcc-adc5-28-consumer.md)。
它继续只请求原来的六次 reference 转换；新增 11 个声明不获得模拟量或真机校准资格。
原来的四个 [static-only 声明入口](README.adc5-dt-declarations.md) 文件保持原字节，
其 DT 仍被 runtime helper 拒绝，不能与第七个 profile 的专用 DT 身份互换。

## 可复现构建

在云端隔离目录准备 Linux 6.12.114 的 DTS/include、`dtc`、AArch64 GCC 和 Python 3。
保留内核源 tar 的 SHA256 为
`7a8589912bd7a8adb07fed074283652cf482a35facef8954554654f0154b4af3`，与原 Round 17
[CI 构建入口](../../../../.github/workflows/round17-pm-domains-full-9-bus-qemu-probe.yml)
一致。开发与运行不使用 PVE/doesvm、VM100 或 CT102。

```sh
python3 -B scripts/research/system-kernel/research7-rpmh-clock/mm8013_ktz_consumer.py build \
  --linux-source /cloud/linux-6.12.114 \
  --dtc /cloud/tools/dtc --cc /cloud/tools/aarch64-linux-gnu-gcc \
  --output /cloud/mm8013-ktz-build
```

`build` 校验原 Image/initramfs/module hashes，替换归档中唯一 `/init`，逐项确认
其他文件、设备条目和 15 个模块字节不变。它构建专用 DT，并与现场重建的原 R17 DT
进行完整属性差分，只允许 model、chosen profile、`backlight_hwen.status` 和
`/timer.interrupts` 四项改变；component profile 另允许禁用 FSA4480。
`build.json` 同时记录 `round17-baseline.dtb`，运行时启动前复核其身份。
请求的 profile/model 必须与 DTB 中的实际身份精确一致；主 profile 明确要求 FSA4480
有效状态为 enabled（DT 省略 `status` 即 `okay`），component profile 明确要求
`status = "disabled"`，不额外改变 baseline 的属性集合。
保留的 panel 两组 pinctrl（TE GPIO66 与 BL GPIO33/77/78）也必须不变。
专用 fixture 的 timer 四组中断声明对齐原厂 DT：
`(1,13,0xff08),(1,14,0xff08),(1,11,0xff08),(1,12,0xff08)`。
原厂 48 字节属性的 SHA256 为
`bf9ac0fd504ad3785fd1532d5f0d666bf38a85376bd671d488a6338ee21521bf`。
启动器明确选择与 QEMU 既有默认一致的 `hyp-timer-ppi=12`，并验证全部 cells；
保留的通用主线/R17 DT 第四项 PPI10 不被改写。
当前 R17 输入的 flags 本来就是 `0xff08`，本切片仅改 `cell[10]`（从 0 计数，即第 11 个 cell）的 10→12，
不添加或规范化 CPU-mask 高位；生成属性 hash 与来源声明 hash 分别记录。
这是原厂 DT 声明与软件模型的一致性要求，**不是实测真机 CNTHP IRQ wiring**。
PPI10 曾用于区分 timer 路由问题的显式诊断，其运行记录不能升级为真机修复。
声明来源、VHE 的 CNTHP 路由与诊断 10/stock 12 的区别见 QEMU
[hyp-timer-routing.md](https://github.com/cyjin-yl/qemu-tb371fc/blob/tb371fc/tb371fc/docs/hyp-timer-routing.md)。
本 stdio consumer 不提供 paused-QOM readback，必须与完整 timer component gate 区分。

另外提供 `build --component-only` 作为明确的对照。其 profile 为
`mm8013-ktz-component-v1`，另加一项允许的 DT 差分：禁用非目标的 FSA4480
`typec-mux@42` 探测。该对照不补造 DIO4480 的 VCC/ENN 电源 handoff，不能把跳过
探测当作 Type-C 修复，也不替代保留 FSA 探测的原 profile。两种 profile 的 PID1
编译身份互不匹配，不能互换 initramfs 使身份检查失效。FSA4480 的有效状态沿该节点到根
的全部祖先计算：主 profile 要求整条链均未禁用，component profile 要求链中至少一处
明确 `status = "disabled"`；省略 `status` 仍按 DT 默认 `okay` 处理。

## 固定 QEMU 与 canonical guard 获取

运行固定使用 joint checkpoint `242faf8b00acb1c0b5e07626ce9a6f1bada28e84`（QEMU
[#146](https://github.com/cyjin-yl/qemu-tb371fc/pull/146) 的已发布提交）。
该提交尚未合并到 `tb371fc` 基线，因此不能从基线分支寻找 guard；使用以下精确 checkout：

```sh
git init /cloud/qemu-tb371fc
git -C /cloud/qemu-tb371fc remote add origin https://github.com/cyjin-yl/qemu-tb371fc.git
git -C /cloud/qemu-tb371fc fetch --depth=1 origin 242faf8b00acb1c0b5e07626ce9a6f1bada28e84
git -C /cloud/qemu-tb371fc checkout --detach 242faf8b00acb1c0b5e07626ce9a6f1bada28e84
test "$(git -C /cloud/qemu-tb371fc rev-parse HEAD)" = 242faf8b00acb1c0b5e07626ce9a6f1bada28e84
sha256sum /cloud/qemu-tb371fc/tb371fc/scripts/model_only.py /cloud/qemu-tb371fc/hw/arm/lenovo-tb371fc.c
```

guard 与板级源码 SHA256 分别固定为
`3a4c50d6930712cf544900a7e0a7239d82030436a70c39d39308831d08bb1ecd` 和
`ef7f9e2ce37219bd72ecd701e6fc7e84d5c1b876b201ad107a569cb0ad0d469c`。
将此前已构建、来自该 source commit 的授权 QEMU 二进制复制为
`/cloud/qemu-build/qemu-system-aarch64`，并校验 artifact digest：

```sh
test "$(sha256sum /cloud/qemu-build/qemu-system-aarch64 | cut -d' ' -f1)" = \
  86ea3adb7f0fb07cdc4477f790f895637b244ca1e54cf3ebcaf5d079808f62cc
```

未提供下述显式 artifact 合同时，启动器继续拒绝不同 QEMU digest、source commit、guard
或板级源码。历史固定入口保持原样。

## 选择新的固定 CI 产物

联合 QEMU 的后续构建使用独立的 artifact 合同，不修改上述历史默认值。合同是仓库外的
普通 JSON 文件，最大16KiB，必须同时提供它的 SHA256。文件只读取一次；未知字段、重复
字段、不完整 digest、非整数大小和另一 repository 均被拒绝。所有字段都必须出现：

| 字段 | 含义与格式 |
| --- | --- |
| `schema` | 固定 `tb371fc-qemu-artifact-contract-v1` |
| `repository` | 固定 `cyjin-yl/qemu-tb371fc` |
| `source_commit` | 实际构建 checkout 的40位小写 Git commit SHA；PR CI可能使用合成 merge |
| `source_tree` | 该 checkout 的40位小写 tree SHA |
| `qemu_sha256` / `qemu_bytes` | 选定实际 ELF 的64位 SHA256和正整数文件大小 |
| `board_sha256` | 对应 checkout 的 `hw/arm/lenovo-tb371fc.c` SHA256 |
| `model_only_sha256` | 必须等于上文固定 canonical guard SHA256，合同不能选择另一个 guard |

合同各值来自已经核对的 CI 构建回执和实际 artifact。先核对下载归档及其中 ELF、
`source-commit.txt` 与 `qemu.sha256`，再保存这一明确选择；构建 job 消费自己的 ELF 时，
也应将已核对的构建身份写为合同，并记录该合同的 SHA256。选择合同本身不是编译来源
证明、数字签名或 guest 运行结果，不能把另一提交/二进制的结果沿用到它上面。

```sh
python3 -B scripts/research/system-kernel/research7-rpmh-clock/mm8013_ktz_consumer.py run \
  --qemu /cloud/qemu-build/qemu-system-aarch64 --qemu-source /cloud/qemu-tb371fc \
  --qemu-contract /cloud/qualified/qemu-contract.json \
  --qemu-contract-sha256 "$TB371FC_QEMU_CONTRACT_SHA256" \
  --artifacts /cloud/mm8013-ktz-build --output /cloud/mm8013-ktz-new-artifact-run
```

两个新选项必须成对提供。实际 fd 绑定的 ELF 大小/摘要、板级源码、Git commit与tree
必须全部吻合，canonical guard仍按固定摘要验证并执行原样字节。合同的完整内容、大小、
摘要及实际 source tree会写入新运行回执。现有 Image/模块保留、DT profile、稳定输入fd、
TCG、禁止宿主转发、184条有序输出核验及159/25分类均不因选择新 artifact而改变。

## 运行与判定

```sh
python3 -B scripts/research/system-kernel/research7-rpmh-clock/mm8013_ktz_consumer.py run \
  --qemu /cloud/qemu-build/qemu-system-aarch64 --qemu-source /cloud/qemu-tb371fc \
  --artifacts /cloud/mm8013-ktz-build --output /cloud/mm8013-ktz-run
python3 -B scripts/research/system-kernel/research7-rpmh-clock/test_mm8013_ktz_consumer.py -v
```

启动器必须先执行固定 QEMU canonical `tb371fc/scripts/model_only.py` 的命令校验，
使用 TCG、无默认设备/用户配置、仅 stdio 串口、文件形式的内核/DT/initramfs。
guard 字节只读取一次，校验后直接从同一份内存字节创建 module；校验与导入之间替换源
guard 不会改变实际执行内容。QEMU 与 `Image`、`initramfs.cpio.gz`、`consumer.dtb`、
baseline DTB 的实际执行/读取字节先写入 `os.memfd_create(MFD_ALLOW_SEALING|MFD_CLOEXEC)`，
再添加 `F_SEAL_WRITE|F_SEAL_GROW|F_SEAL_SHRINK|F_SEAL_SEAL`。run 私有目录中的 0500/0400
普通文件只用于 canonical guard 的路径与参数校验，不是 QEMU 的执行对象。guard 先校验这些
普通路径组成的命令，再把 QEMU 可执行文件和三个启动输入等价替换为封封 memfd 的
`/proc/self/fd/<fd>`，并以 `pass_fds` 继承。这样既保留 guard 对普通文件与启动参数的限制，
也使执行 UID 即使以 `O_RDWR` 重新打开 descriptor，也无法原地改写、扩容或缩容执行字节。
运行后再次核对 seals、guard 副本与 memfd 字节。receipt 分别记录 guard 校验命令、实际
descriptor 命令、实际执行字节 digest、fd、`pass_fds` 与 seals；目录项替换或同 inode 原地修改尝试都不能
改变 QEMU 实际使用的内容。
它不请求 QMP/QTest socket；这不是更换某个被拒绝测试的 transport。
若执行环境拒绝当前所需操作，保留失败，不绕过访问控制。
`--diagnostics` 仅增加 kernel `initcall_debug` 与 QEMU MMIO 错误日志。

退出码为 0 不能单独构成成功；串口必须实际出现 `Booting Linux on physical CPU`，
还需按顺序出现全部 PID1 检查，任何丢失、重复、数值错误、guest FAIL 或 kernel fault
都会失败。marker-only 日志只可用于 parser 单测，运行路径明确拒绝。
184 条有序检查由 **159 条实际 observations** 与 **25 条 metadata/request checks** 组成；
后者是 18 条 unknown-register 编号、6 条 brightness request 和 1 条 completion marker，
不单独读取 guest/硬件状态。receipt 分别记录 `observations` 与
`metadata_request_checks`，不把 25 条 marker 称为实际观测。

所有 profile 的成功运行现在对 serial 使用一次有界、regular/no-follow 文件快照；
PDC/LLCC/ADC profile 的各域验收同时共用一份不可变 trace bytes，qualified 摘要也由
这份字节导出。保留的命名 raw 文件在封存前另行与已验快照比较；缺失或改变即失败，
这次重读不能替换已验字节。各域结果先保留在局部变量，全部证据门通过后才写入 success
report；失败时的文件摘要明确为 diagnostic、`qualified:false`，不会留下184/域pass。
trace 必须以唯一的 `qemu_system_shutdown_request reason=6` 行结束；不接受其后追加
其他设备域MMIO、guest事件或未列明的teardown。此共享验收收紧不改变旧profile参数、
DT或PID1编译结果，历史运行回执仍属于各自固定source与原件。

不把生成的 Image、initramfs、DTB、日志、receipt 或 private dump 加入代码仓库。
[CI](../../../../.github/workflows/mm8013-ktz-consumer.yml) 只执行拒绝错误结果的单元测试和
main、component、PDC legacy、PDC + LLCC、single ADC5 events、multi ADC5 events 六种输入构建；
CI 构建通过不表示已完成 QEMU guest 检查。

## 尚未覆盖的边界

这个 DT 继承 R17 的 PDC RAM shim 和 CPU idle 限制，不能证明真实 PDC/IRQ、
休眠唤醒、reset/migration、GPIO54 实测 settle 时间、背光光学输出或电池化学行为。
启动参数还保留原 `initcall_blacklist`：LLCC、TSENS、显示/GPU/视频时钟控制器、
UFS、DWC3/USB、SDHCI，以及未使用 clock/power-domain 的清理等路径没有执行，
其驱动能力不能由本次消费者检查推定。主 profile 是 **FSA-enabled consumer fixture**：
FSA 探测保持启用，但未添加 VCC/ENN handoff，仍不构成 Type-C 功能验收。
标准 sysfs 返回值与两片寄存器回读比仅见设备节点更强，但仍是该 QEMU reference
profile 的 Linux 消费证据。Linux 检查结果不能自动提升为 macOS、真机显示或 GPU 完成。

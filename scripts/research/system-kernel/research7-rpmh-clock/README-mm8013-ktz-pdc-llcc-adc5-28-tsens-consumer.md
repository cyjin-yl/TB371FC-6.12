# TSENS 主线初始化与 25 个 synthetic reference 热区

`build --tsens-reference` 选择独立的第八个 opt-in profile：
`mm8013-ktz-pdc-llcc-adc5-28-tsens-reference-v1`。它继承
[ADC28 profile](README-mm8013-ktz-pdc-llcc-adc5-28-consumer.md)，保留原 184 项
MM8013/KTZ 观察、PDC、LLCC、28 个 IIO metadata 通道及六次 reference ADC5 IRQ
转换，再消费两个 TSENS 控制器的主线初始化和 25 个 DT 映射的热区。

这片只资格化 **显式、不可变的 synthetic 输入与主线读取之间的参考合同**。真机 TSENS
VERSION 仍未知；温度准确度、物理校准、样本新鲜度、逐次 getter 与某条 STATUS trace
的因果对应、TSENS IRQ 送达和 watchdog/cycle-completion 事件均不在资格内。

## 固定依赖与三个必填输入

运行需要 [QEMU #151](https://github.com/cyjin-yl/qemu-tb371fc/pull/151) 的 VERSION
实现，固定发布源为 `90e2f954530433caed9be0fe62a10ad850104d45`，tree
`a7e630a804ac5aa71cd4399827a949b0021e06e6`。
同一 PR 的 test-only 联动修正为
[`957ad2a834305015d0f71b9e654dc2c519b4df19`](https://github.com/cyjin-yl/qemu-tb371fc/commit/957ad2a834305015d0f71b9e654dc2c519b4df19)，
tree `5d37fcf660213d02a865c5b5d7471e8a505b6095`；模型、板级、组件测试、registry 与文档五源字节不变。
实际运行应绑定完成构建后的精确 source/ELF 合同，不能把早期失败 CI 的空产物当作 ELF。
[qcom-tsens24xx.c](https://github.com/cyjin-yl/qemu-tb371fc/blob/90e2f954530433caed9be0fe62a10ad850104d45/hw/misc/qcom-tsens24xx.c)
SHA256 为 `024206f26d5e49c17742e67086081d66b3054a71b3fea46d6655d9a9520b58f6`。
新的实际 QEMU ELF、源 commit/tree、board 与原 guard 需通过独立 artifact identity
合同提供；历史 `032c…` ELF 不含这项新实现，不能用于此 profile。

以下三个 build 参数必须全部由调用者显式给出，没有物理默认值：

| 参数 | 本片允许范围 | 原因与边界 |
|---|---|---|
| `--tsens-reference-version` | 完整 32-bit word，major 为 2 | 主线读取 MINOR 决定分支；unknown sentinel 不取得资格 |
| `--tsens-reference-temperature-millicelsius` | 100..83900 mC，100 的整数倍 | 非零，保持在现有全部 trip/hysteresis 以下，避免把 IRQ 事件混入初始化片 |
| `--tsens-reference-boot-enable-mask` | 显式 `0xffff` | 现有 class-global 属性同时应用于两控制器；覆盖 DT 的 16+9 个通道 |

两控制器共享本次 synthetic VERSION 和温度。第二个控制器额外七个模型槽位的实际
传感器存在与否、位置和温度均未验证。`0xffff` 是本片对模型启动输入的选择，不是从真机读出的
复位状态。已知 VERSION 不会隐式启用传感器、填充温度或把 INVALID 变成 VALID。

下面只是可重复的 synthetic 输入示例；CI 使用相同的明确 fixture，包括 minor=3 的
watchdog-mask 分支。调用者不得把这个版本号当作 TB371FC 的芯片修订值。

```sh
python3 -B scripts/research/system-kernel/research7-rpmh-clock/mm8013_ktz_consumer.py build \
  --linux-source /cloud/linux-6.12.114 \
  --dtc /cloud/tools/dtc --cc /cloud/tools/aarch64-linux-gnu-gcc \
  --tsens-reference \
  --tsens-reference-version 0x20030000 \
  --tsens-reference-temperature-millicelsius 25000 \
  --tsens-reference-boot-enable-mask 0xffff \
  --output /cloud/tsens-reference-inputs
```

三个数值同时进入 PID1 编译常量、DT chosen 属性和 `build.json` 的
`tsens_reference_configuration`。`provenance` 必须为 `synthetic`。运行不接受第二套
温度/版本参数：它从这个 build 合同取值，并与实际保留 FD 的 DT、PID1 serial 配置和
经过 guard 检查的 QEMU globals 核对。新 profile 必须显式提供 `--qemu-contract` 和其
外部 SHA256；旧七个 profile 不接受 TSENS 配置，不获得隐式默认值。

## DT 与 sysfs 发现

新 DTS include 原 ADC28 runtime DTS，只增加本 profile 的 root/chosen 身份及四个
synthetic chosen 属性。全树比较移除这四个精确属性的比较副本，再沿用原 ADC28、
PDC 和整树合同。两个 TSENS 节点、25 个 thermal zone、trip、polling、phandle、IRQ、
ADC、HWEN、timer 和 CPU idle 声明保持。

固定 [Linux v6.12.114 的 thermal_of.c](https://git.kernel.org/pub/scm/linux/kernel/git/stable/linux.git/tree/drivers/thermal/thermal_of.c?h=v6.12.114)
用 DT zone 名称注册 thermal class device；
[thermal_core.c](https://git.kernel.org/pub/scm/linux/kernel/git/stable/linux.git/tree/drivers/thermal/thermal_core.c?h=v6.12.114)
不把 TSENS provider 设成这个虚拟 class device 的 parent / `of_node`。
因此不假设 `thermal_zoneN/of_node` 存在，也不把 N 固定成 sensor ID。

PID1 采用下列联合映射：

1. 枚举 `/sys/bus/platform/drivers/qcom-tsens`，解析两台实际 provider 的 driver 与
   `of_node` symlink；从其现有 DT 读取 compatible、两个 reg、IRQ、sensor cells/count
   与 phandle。两台设备、两组 phandle 必须不同。
2. 完整枚举 `/sys/class/thermal`，只读每个 thermal zone 的 `type`。对 25 个期望类型
   要求唯一的动态 class entry，解析到 `/sys/devices/virtual/thermal`，并要求 mode 为
   `enabled`。其他类型不计为 TSENS，也不读取它们的 `temp`。
3. 将 type 连接到实时 DT 的 `thermal-sensors = <provider-phandle channel>`，再与
   provider 观察和固定 16+9 映射交叉检查。所有 metadata 读到 EOF，路径、字段、目录
   和记录数有上限；缺少任一 zone、重复类型或错域映射都失败。
4. 对这 25 个已确认的 class entry 各做一次完整 `temp` 读取，记录身份、值和有界的
   单调时钟区间。每个值都必须等于本次显式 synthetic 温度。

provider link 与 class metadata 只是这些时间点的观察，不是 probe 生命周期锁。
主线 `tsens_register()` 会在单个 zone 注册失败后继续，因此两个 provider link 本身
不能替代全部 25 个 zone 的证据。

固定 [主线 tsens.c](https://git.kernel.org/pub/scm/linux/kernel/git/stable/linux.git/tree/drivers/thermal/qcom/tsens.c?h=v6.12.114)
SHA256 为 `c69db793d439d22959a3247c5956155ebfe9137a30d6feb4c490cffb0d77a161`，
[tsens-v2.c](https://git.kernel.org/pub/scm/linux/kernel/git/stable/linux.git/tree/drivers/thermal/qcom/tsens-v2.c?h=v6.12.114)
SHA256 为 `9c6603dc6fff25f4c191e148df28edc08f2b35e0f556bc20dc9a1986759442f9`。
这两个源码决定初始化访问、VALID 位及 signed 12-bit 温度代码的 100 mC 换算。

## 同一 trace 的全量 VALID 合同

[thermal_sysfs.c](https://git.kernel.org/pub/scm/linux/kernel/git/stable/linux.git/tree/drivers/thermal/thermal_sysfs.c?h=v6.12.114)
的 `temp` 调用真实 getter；注册后的 enable/update、thermal 工作线程和可能的 IRQ
线程也会读取温度。本片保留现有 polling 声明和线程，不靠关闭它们制造独占窗口。
总 STATUS 次数因此不限定为 25，也不声称每一行对应 PID1 的某一次 getter。

主线 `tsens_read_temp()` 有三次 INVALID 但代码稳定时仍返回成功的路径，零代码可能
产生成功的 0 mC。仅检查 sysfs 返回码或温度文本会错误放行。这里要求 **从 trace 开始
到唯一正常关机尾部的所有相关 STATUS** 都是 `VALID | (T / 100)`，且完整覆盖全部
25 个 DT channel。任何 INVALID、零样本、不同温度、越出 DT 库存的 STATUS 或未知
访问都失败；没有“启动热身”丢弃区，也不能在失败后改用另一份 trace。不完整的 generic
MMIO 行也会被拒绝，因为缺少完整地址/leaf 的记录不能安全地被归为无关设备。

同一个有界 immutable snapshot 还验证每个控制器的有限初始化序列：

- SROT+0 的 VERSION 恰一次，与完整显式 word 一致，先于 CONTROL/TM；SROT+4 读到
  enable 和本次 bootmask，禁止本片中的 CONTROL 写入。
- minor>2 时观察 WDOG_BARK_MASK 的 source-derived 配置和 CC_MON mask 状态，然后
  INT_EN 变为 7。此配置不证明 watchdog producer、bark IRQ 或 cycle-completion 工作。
- 每个已声明 channel 的低/高 threshold 按主线 set_trips 的两步 RMW 设置，随后分别
  unmask LOW/UPPER；对固定 below-trip 输入最终低界为 -40000 mC，高界为 90000 mC，
  两个 GPU zone 高界为 85000 mC。临界 threshold 只允许原 reference 读值。
- 每个改变 threshold、`TM_INT_EN`、uplow mask 或 watchdog/critical mask 的写，都必须
  有同 controller、同地址、匹配旧值且尚未消费的 fresh read。`tsens_read_irq_state()`
  的初始 snapshot 读不计作更新读；配对不要求 read/write 位于同一 CPU，因为 fast_io
  MMIO 的 map spinlock 只覆盖单次 RMW。minor>2 的 watchdog 第二次操作只读回
  `0x4000ffff`，不虚构第二次写；该 post-write read 必须先于 `TM_INT_EN=7`。
- `tsens_set_interrupt_v2(enable=true)` 只 unmask；CLEAR 的 1→0 脉冲属于 disable
  分支。本片不要求或接受 CLEAR/critical 写入，也不接受后续 deactivate、再配置或
  TSENS 的 GIC INTID538..541 交付。其他原有 ADC/PDC/LLCC 事件仍走各自完整合同。

generic MMIO write trace 发生在 callback 之前，read trace 也没有 MemTxResult；单独一条
trace 不是成功证明。资格必须与同一次 guest 的启动、PID1、全部旧观察、25 次读取、
无 fault / model error、QEMU 正常退出及 immutable raw 保留检查合取。

## 整记录输出与首次失败

[首次实际运行48723260607](https://github.com/cyjin-yl/qemu-tb371fc/actions/runs/48723260607)
使用已通过42项器件合同的 QEMU9f8539a 和 Linux920e。QEMU 正常退出且内核/PID1
可见，但 ADC5 向量解析失败，TSENS 验证尚未进入。原 serial746–748行中，
regulator printk 将 snapshot3/SID2/CPU2 的 marker 切断。
[只读原件检查](https://github.com/cyjin-yl/qemu-tb371fc/actions/runs/48724818584)
未重新执行 guest；[失败回执](https://github.com/cyjin-yl/qemu-tb371fc/pull/153#issuecomment-7611734766)
保持失败，不拼接原串口为成功。

旧 producer 已整行缓冲后写 TTY，仍会与内核 console 输出交错。本修正仅在
`CONSUMER_TSENS_REFERENCE` 下把所有协议行交给 `/dev/kmsg`；旧七个 profile
的 TTY 实现和 command 保留，严格 host parser 和硬件合同均不放宽。

固定 Linux6.12.114 的
[printk 实现](https://github.com/gregkh/linux/blob/v6.12.114/kernel/printk/printk.c)
及 [/dev/kmsg ABI](https://github.com/gregkh/linux/blob/v6.12.114/Documentation/ABI/testing/dev-kmsg)
确定这些边界：

- 每条只含可打印 ASCII 与末尾 LF，最多960字节含LF，给1024字节内核记录上限、
  NUL和console前缀留余量。原256/1024字节缓冲上限也保留，过长直接失败。
- 每条只接受一次完整 write；只有 EINTR 可有界重试。部分/零写入和其他错误均失败，
  不能把尾部当成另一条 kmsg。
- 默认限流丢弃也可能返回全长，所以 command 显式设 `printk.devkmsg=on`。
  PID1 只写打开设备，并核 `/proc/sys/kernel/printk_devkmsg` 完整值为 `on\n`，
  否则在原 TTY 输出失败并关机。
- 只在本 profile 去掉 `keep_bootcon`，让正式console注册后正常注销early console，
  防止同UART重复输出。保留earlycon、日志级别和诊断标志；已打开的UART描述符保留，
  避免额外关闭路径改变其激活状态。

write全长只证明入口接受，不证明最终串口送达。完整serial、严格计数、MMIO、
唯一正常关机尾部、前后身份仍须共同通过。新增普通fixture检查kernel时间前缀下的
完整profile，并要求断裂marker、重复console记录继续拒绝。普通测试不替代修正后的
新guest；这段说明不声称它已运行成功。

已有真实 transport guest 为 QEMU PR #153 的
[run 48729596418](https://github.com/cyjin-yl/qemu-tb371fc/actions/runs/48729596418)，
使用 Linux `62405dd519b2fffc7e9b5db1d90227a67990ff42`，不是冻结 head
`722f2298f4ce6947fbdb2da3b015308133c595f0` 的整树构建。两者的 transport producer
`mm8013_ktz_consumer_init.c` blob 均为
`fe46eba9f85e2b675666719fc97ecb15d2611589`，冻结 head 的 launcher blob 为
`f1e2140a6866a621ccaeae71b0e3e3d345f0fd14`。该成功 guest 的 retained artifact
`16492744217` 已由本次修复后的当前 parser 重新验证：QEMU exit 0、
`guest_checks_completed=true`、ADC5 multi 30 checks、TSENS 489 个 MMIO event、
50 个 STATUS read，serial/trace SHA256 分别为
`8e89d734c4688d5eaee954293e4787ad6ff155c9f75c32bba2a13f700ebce207` 与
`ceba5905bb2951abded00ea094fa99dcc5cf0a14ee7c4c20cca242a91ffd8667`。
这是对已有真实 guest 字节的 transport/RMW 复核，没有重新执行 QEMU，也不把该 run
记作最终新 head 的整树 guest 回执；本次 head 只改变校验器、测试和文档。

## 收据与旧 profile 边界

新 serial marker 是 `TB371FC_TSENS_REFERENCE_V1`，严格顺序共 58 条：1 config、
2 controller、25 zone、25 sample 与 5 check。配置先于 metadata，sample 按固定映射
表顺序输出；动态 class 数字、phandle 和 symlink 来源均保留。时钟区间只限定 PID1
自身调用顺序，不能同步为跨 CPU MMIO 的一对一因果关系。

| 新结果域 | 有资格的内容 | 仍未资格化 |
|---|---|---|
| `tsens_reference` | 显式配置、两 provider、25 live-DT 映射、25 个相等读值、5 checks | 物理 revision、持续 probe 生命周期、逐 getter 新鲜度 |
| `tsens_reference_trace` | 完整初始化、25 channel 覆盖、所有 STATUS VALID 且等于 T、完整 trace 身份 | 物理测温精度、IRQ 送达、watchdog/cycle-completion 事件 |

serial 与 trace 各在正常进程退出后取得一个 bounded regular/no-follow snapshot。PDC、
LLCC、ADC multi、ADC28 probe 和 TSENS 必须共享同一 trace 身份；唯一 reason6 shutdown
是最后一行。最终 raw 文件缺失或变字节会失败，诊断文件不能替代已验字节，失败收据
不残留已通过的 domain。每次真实运行还必须固定源 commit/tree、helper/C/DTS 与
输入、实际 ELF 前后身份及 guard；静态源 SHA 和普通测试不能代替这些实际记录。

新 command 在原 ADC28 command 上移除 `tsens_driver_init` 一项 blacklist，增加
四个显式 qcom-tsens24xx globals，并仅为本 profile 移除 `keep_bootcon`、增加
`printk.devkmsg=on`，采用下述整记录输出。其余 blacklist、纯 TCG、CPU SP、guard、stdio、
无 host forwarding、PDC legacy reference 与 LLCC/ADC 合同保持。DT 和 kernel 不禁用
thermal 工作线程，也不写 emul_temp。sealed Image 和 15 模块不重建。

输入 CI 保留原七个 build 调用，另加这个明确 synthetic 参数的第八次输入构建。
现有 consumer 测试、static-only 八项测试与新增 TSENS 普通合同测试均运行 normal/-O；
该 workflow 不运行 QEMU。测试中的 authored serial/trace 只证明接受和拒绝规则，
每次实际 guest 资格由独立保存的运行证据决定。

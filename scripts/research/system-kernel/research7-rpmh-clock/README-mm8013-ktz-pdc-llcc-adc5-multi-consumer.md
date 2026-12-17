# 三端点 ADC5 reference event consumer

`mm8013-ktz-pdc-llcc-adc5-multi-events-v1` 是第六个独立 consumer profile。
它继承 [single ADC5 consumer](README-mm8013-ktz-pdc-llcc-adc5-consumer.md) 的
Image、15个签名模块、17个 ADC channel 声明，以及原 **184 = 159 + 25**、PDC **4 + 1**、
LLCC **4 + 1** 合同。新 PID1 依次消费 SID0、SID2、SID4 的 ref0/ref1，共六次；
不同时执行旧 single profile 的两次请求。

这个入口只供云端 QEMU 消费。读取 IIO processed 文件会配置 ADC 并请求转换，
不能拿来对真机做被动资料采集。APID、reference DATA、校准参数、版本和虚拟延迟
属于模型合同；输出不证明物理电压、温度、校准、供电或芯片时序。

## 输入与执行边界

```sh
python3 -B scripts/research/system-kernel/research7-rpmh-clock/mm8013_ktz_consumer.py build \
  --adc5-multi-events --linux-source /cloud/linux-6.12.114 \
  --dtc /cloud/tools/dtc --cc /cloud/tools/aarch64-linux-gnu-gcc \
  --output /cloud/mm8013-ktz-pdc-llcc-adc5-multi-build
```

显式 build flags 互斥。新 DTS include 旧 single ADC DTS，只改变 `/model` 和
`/chosen/tb371fc,qemu-consumer-profile`；不增加 channel、不改变 phandle 或 ADC/SPMI/PDC/GIC
资源，不改 timer、FSA、共享 HWEN、CPU idle 限制。完整 DT 差分仍相对保留的 R17 baseline
验证；构建回执记录 baseline 与新 DTB 身份。

新 PID1 只启用 `CONSUMER_ADC5_MULTI_EVENTS=1`，仍继承 PDC、LLCC 宏。
single 与 multi 宏同时开启会编译失败；两个宏均关闭或只启用 single 时，原五个 profile
的展开、参数和顺序保持。共享函数继续使用固定 AArch64 目录 ABI：
`O_DIRECTORY=040000`、`O_CLOEXEC=02000000`。

运行使用同一[显式 artifact 合同](README-mm8013-ktz-consumer.md#选择新的固定-ci-产物)：

```sh
python3 -B scripts/research/system-kernel/research7-rpmh-clock/mm8013_ktz_consumer.py run \
  --qemu /cloud/qemu-build/qemu-system-aarch64 --qemu-source /cloud/qemu-tb371fc \
  --qemu-contract /cloud/qualified/qemu-contract.json \
  --qemu-contract-sha256 "$TB371FC_QEMU_CONTRACT_SHA256" \
  --artifacts /cloud/mm8013-ktz-pdc-llcc-adc5-multi-build \
  --output /cloud/mm8013-ktz-pdc-llcc-adc5-multi-run
```

继续使用原 canonical guard、TCG、CPU SP、stdio、stable executable/input FD。
新 profile 的模型属性与 single ADC 相同：SPMI/ADC reference、PDC legacy VERSION
`0x20000`、LLCC reference均显式保留；不增加另一物理身份值，不修改 QEMU 模型。
通用 MMIO、shutdown 与四个 GIC trace 继续写入同一个有界文件。
输入构建、普通 unit fixtures 和 guard 校验不等同于实际 guest；每次 guest 都须保存
实际 ELF/source/tree/输入前后摘要、完整原件和自己的运行回执。

## 三端点身份来自固定主线与 reference map

[Linux v6.12.114 ADC5 driver](https://git.kernel.org/pub/scm/linux/kernel/git/stable/linux.git/tree/drivers/iio/adc/qcom-spmi-adc5.c?h=v6.12.114)
的 SHA256 为 `213b1985ddf16b89bf2eb968f9e7f7ccdcfe32f834f6d3c50356cb0ddec82281`。
三个端点均为 `qcom,spmi-adc5`、peripheral `0x31`、IRQ bit0 rising edge，真实父平台
driver 为 `qcom-spmi-adc5`。所用节点分别为
`/soc@0/spmi@c440000/pmic@0/adc@3100`、`pmic@2/adc@3100`、`pmic@4/adc@3100`。

[主线 SPMI arbiter](https://git.kernel.org/pub/scm/linux/kernel/git/stable/linux.git/tree/drivers/spmi/spmi-pmic-arb.c?h=v6.12.114)
将 child hwirq 编码为 `(SID<<28)|(peripheral<<20)|(bit<<16)|APID`。
下表 APID 来自固定
[QEMU reference map](https://github.com/cyjin-yl/qemu-tb371fc/blob/dadda4c80b13bb756b0bdb84b96dc771c70e44f5/tb371fc/docs/spmi-pmic-arb.md)，
不能由原厂 DT 的 SID/IRQ 声明推断为真机 APID。

| SID | Reference APID / PPID | Child hwirq | Map address / expected word | EE0 owner address |
| --- | --- | --- | --- | --- |
| 0 | 18 / `0x031` | `0x03100012` | `0x0c440948` / `0x01003100` | `0x0c40a748` |
| 2 | 16 / `0x231` | `0x23100010` | `0x0c440940` / `0x01023100` | `0x0c40a740` |
| 4 | 19 / `0x431` | `0x43100013` | `0x0c44094c` / `0x01043100` | `0x0c40a74c` |

PID1 动态枚举 IIO 设备，不假定 `iio:deviceN` 的顺序。每个端点分别核对 IIO `of_node`、
父设备 `of_node`、父 `driver`、两个属性及 label；三个 IIO 实例、父设备和 Linux virq
必须各不相同。`name` 只记录实际值，不能替代 driver 或 DT 身份。

两个属性为 `in_voltage_ref_gnd_input` 和 `in_voltage_vref_1p25_input`，label 为
`ref_gnd` / `vref_1p25`，channel reg0/1、pre-scaling1/1。依据固定
[IIO core](https://git.kernel.org/pub/scm/linux/kernel/git/stable/linux.git/tree/drivers/iio/industrialio-core.c?h=v6.12.114)
和 [VADC 换算](https://git.kernel.org/pub/scm/linux/kernel/git/stable/linux.git/tree/drivers/iio/adc/qcom-vadc-common.c?h=v6.12.114)，
reference raw `0` / `0x4b43` 对应精确 processed 字节 `0\n` / `1250021\n`。
这是当前 reference 模型与驱动整数换算的结果，不是平板测量值。

## 一份完整 proc 读取中的三个 child

PID1 每次打开 `/proc/interrupts` 后有界读取至 EOF，在同一份最多128KiB的缓冲区中
解析公共 CPU header 和三个 child。它按 `pmic_arb`、`pm-adc5` 与完整 hwirq 选择行；
相同 action 名不构成身份依据。每个 child 都记录动态 virq、完整 hwirq、SID、APID、
peripheral/IRQ bit、逐 CPU 计数与总数。缺行、重复、截断、CPU 集变化、别名、溢出或
逐 CPU 计数倒退均明确失败。

一份共享 header 的 start/end monotonic 时间包围整个 EOF 读取。它说明三个向量来自
同一文件缓冲区，**不把 proc 的顺序打印称作硬件原子快照**。

| Snapshot id | Phase / sample | 观察内容 |
| --- | --- | --- |
| 0 | baseline / 0 | 三个 child 的共同基线 |
| 1–10 | baseline-quiet / 1–10 | 三个完整 CPU 向量不变，10个至少10ms间隔，总跨度至少100ms |
| 11–16 | conversion-after / 0–5 | 按 SID0 ref0/ref1、SID2 ref0/ref1、SID4 ref0/ref1 取共同后快照 |
| 17–26 | final-quiet / 1–10 | 三个完整 CPU 向量再次不变，同样至少100ms |

六次转换各自保存 input 读取的开始、返回时间和原始字节。相邻共同快照间，目标 child
必须恰增加1，另外两者每个 CPU 的计数都不变；不得用共享 GIC513 次数或最终总数+2
替代单次 child 归属。末尾还要求每个端点总增量恰为2。baseline/final quiet 是两个
有界观察窗口，不是每次转换后各100ms静默，也不保证永久没有 IRQ。

## 独立 serial 格式与预算

所有新行使用 `TB371FC_ADC5_MULTI_EVENTS_V1 ` 前缀。旧 single 的
`TB371FC_ADC5_EVENTS_V1 ` 不应同时出现。新格式最多1024条、每条最多1024 bytes；
旧 single parser 继续使用原512条上限。8CPU时正常新格式为828条。

```text
record=metadata sid=N key=KEY value=VALUE
record=snapshot id=N phase=PHASE sample=N start_ns=N end_ns=N cpus=N endpoints=3
record=irq snapshot=N sid=N virq=N hwirq=N periph=49 irq=0 apid=N total=N
record=irq-cpu snapshot=N sid=N cpu=N count=N
record=conversion-begin seq=N sid=N channel=N mono_ns=N
record=value seq=N sid=N channel=N mono_ns=N bytes=N text_hex=HEX
step=NAME actual=N expected=N
```

每个 snapshot header 后必须按 SID0、SID2、SID4 顺序输出完整 child 行与升序 CPU 向量。
每端点10项 metadata，共30项；检查顺序为六项 IIO/属性身份、三项 IRQ 身份、baseline
quiet、六组 value/IRQ delta/peer quiet、final quiet、complete，共30项。
这30项是新增合同计数，不能并入或改写原184/159/25统计。

### 格式拒绝时的有限诊断

multi serial 解析器仍拒绝不符合既有完整格式的记录。顶层格式兜底分支的错误字符串
附带固定 `stage=top-level`、从 1 开始的 LF 物理行号、从 0 开始的 multi 记录序号、
marker 后完整 UTF-8 payload 的字节数与 SHA256，以及固定 allowlist 中的 `kind`。
payload 摘要不包含行结束符。诊断只使用本次解析的同一份 immutable serial 内容，
不输出原始记录、路径或未知类型 token；在既有文件和记录预算内，完整错误不超过
240 字符。其他拒绝分支及全部成功解析结果保持原样。

这些字段用于定位被拒文本，不能证明硬件、IRQ、console 交错或 guest 写入故障。
最后一个 `complete` 标记也不能替代完整解析和同轮 trace 验收。诊断不修改 C、DTS、
转换序列或模型行为，17 通道 multi profile 与 28 通道库存 profile 仍分别选择。

## 六次目标转换的完整事件链

[固定 ADC5 模型](https://github.com/cyjin-yl/qemu-tb371fc/blob/dadda4c80b13bb756b0bdb84b96dc771c70e44f5/tb371fc/docs/spmi-adc5-reference.md)
与上述 arbiter 使三个端点共享 PDC pin1 → GIC SPI481 / INTID513。
验收完整 trace 中三条 APID 的 CMD、STATUS、WDATA、RDATA、map/owner/access 和 IRQ
事务；三者的地址、EE0、peripheral offset、方向、长度、CPU 和字节均分别绑定。

| SID | Write-channel base | EE0 observer base |
| --- | --- | --- |
| 0 / APID18 | `0x0c720000` | `0x0e600900` |
| 2 / APID16 | `0x0c700000` | `0x0e600800` |
| 4 / APID19 | `0x0c730000` | `0x0e600980` |

CMD/STATUS 为 base+0/+8；write WDATA 为 +0x10/+0x14；observer RDATA 为 +0x18/+0x1c。
channel 的 ACC_ENABLE/IRQ_STATUS/IRQ_CLEAR 为 +0x100/+0x104/+0x108。
EE0 aggregate `0x0e700000` 的 bit18、bit16、bit19 分别属于三个端点。
pending/clear/ACK 不能跨 APID 拼成一条链，未知/重叠/遗留事务或尾部状态改变不能忽略。

每次 selected ref request 都必须具有：配置读取和6字节配置写；同 APID 的 aggregate、
access-enable read1、pending read1、arbiter clear1；完成的 peripheral LATCHED_CLR
ACK；正确 DATA0/DATA1；对应 child 的单 CPU +1；独占、完整的 parent GIC lifecycle。
初始化 ACK 不算转换 ACK，同一个 parent cycle 不能重复给两个请求授予资格。
同 cycle 该 APID 的全部 positive pending/aggregate 都必须属于清楚的 ACK 次序；
clear 后追加的 positive 事件也不能因 cycle 已被认领而丢弃。

新 multi 只接受固定运行合同中的 **EOImode1**：
IAR513 → EOIR1 降优先级 → SPMI chained ACK → DIR513。
[Linux GICv3 driver](https://git.kernel.org/pub/scm/linux/kernel/git/stable/linux.git/tree/drivers/irqchip/irq-gic-v3.c?h=v6.12.114)
在 mode1 中会先 EOIR 再进入 chained handler；因此不能要求 EOIR 总在 ACK 后。
DATA 读取可以在另一个 CPU、DIR 前或后出现。GIC affinity `i<<8` 必须换算为普通 MMIO
CPU i，且 child count 增加的 CPU 要与实际 parent delivery 一致。旧 single profile
仍接受其原有 mode0/mode1 两种合同，新 profile 没有声称 mode0 不受硬件支持。

固定 ADC driver 在 completion 等待超过100ms或 poll_eoc 路径调用 STATUS1(offset0x08)
轮询，即使 IRQ 失败也可能得到正确 DATA。因此，**六次目标 request 到 DATA 间只要
出现 STATUS1 事务就失败**。child count 可能在 ISR completion 前增加，EOIR/DIR/MMIO
write trace 又可能位于操作有效性检查前；任一单项都不算成功。这一结论依赖完整 guest、
无 fault、两层 ACK、正确事务完成、独立计数与六次生命周期的共同成立。

## 其他活动必须单独记账

整个 trace 的 GIC513 lifecycle 都解析到结束。允许完整的其他父中断 cycle，但它们
不能代替六次目标证明。凡含三条目标 APID 的 positive aggregate/pending/clear 或
peripheral ACK，必须归属一个完整、唯一的同 APID 转换；不能直接归为 unrelated 后忽略。

现有17个 DT channel 中非 ref 的转换也完整解析，单列为 non-selected observations，
不根据“发生在六次 ref 之前”就称为 boot 活动。若有 ADC IRQ 活动，仍须完整 ACK/lifecycle；
若只有 STATUS1 polling，则明确记录它的数量并保持未授予 selected reference 资格。
这些记录不改变六次目标的零 STATUS1 要求，也不能把后者写成“整个 ADC 没有轮询”。
serial 的两端点 peer 向量与 quiet 观察仍必须成立，不能用额外 trace 活动放松计数门。

新增回执域如下，实际路径、摘要与数字由每次运行取得：

| JSON 域 | 必需内容 |
| --- | --- |
| `adc5_multi_events` | 30 metadata、30 checks、三个动态端点身份、27个共同 IRQ snapshots、六次单目标/双peer增量 |
| `adc5_multi_event_trace` | 同一 trace 身份、三条 reference map/owner、六次完整事务/ACK/GIC、全部父 cycle 分类 |
| `selected_status1_poll_transactions` | 必须为0，范围仅六次 selected ref |
| `non_selected_status1_poll_transactions` | 如实记录非目标转换的 STATUS1 事务，不合并成 selected 成功 |
| `gic513_cycle_classification` | selected-reference、non-selected-adc5、other-parent-cycle，各 cycle 完整保留 |

`other_gic513_lifecycles` 是总数减六，可能包含 non-selected ADC；回执另提供
`non_selected_adc5_gic513_lifecycles` 与 `unrelated_gic513_lifecycles`，不能混为同一个来源。

## 完整性、复现与能力边界

所有域使用成功 QEMU 退出后取得的同一份有界 regular/no-follow trace snapshot；
serial 也单次读取至不可变 bytes。PDC/LLCC/ADC 的 qualified identity 必须一致。
命名原件封存前重读只用于与已验 bytes 比较，消失或改变即失败，不能替换合格摘要。
所有域先存局部结果，只有 exit0、kernel/PID1、旧184、PDC/LLCC、新multi、ELF/输入前后
身份、trace尾部和原件一致全部通过，才写入 success 回执。失败摘要保持 diagnostic。

trace 上限仍为64MiB或环境更小值；达到上限、缺失、截断、重复/错误 shutdown、未结束
事务或 GIC cycle均失败。唯一 `qemu_system_shutdown_request reason=6` 必须是真正末行，
其后不允许其他 MMIO 或未列明 teardown。新 profile 没有放宽 shared integrity gate。

输入 workflow 构建六个 profile，并以 normal / `-O` 执行普通 parser 与拒绝测试。
测试中的日志是明确 authored fixtures，不声称来自 guest。每次真实运行的完整 ELF、
source、输入、serial、trace与回执留在仓库外，不能把旧 profile 的成功借给新 profile。

该片只检查模型 reference 的三端点 Linux 事件消费，不证明模拟前端、电源/电池采样、
物理 APID/校准/延迟、IRQ affinity 改写、wake/CPU idle、丢 IRQ 恢复、reset/migration，
或 Android/macOS 完整适配。正确数值与 driver symlink 都不足以放松事件归属或日志门。

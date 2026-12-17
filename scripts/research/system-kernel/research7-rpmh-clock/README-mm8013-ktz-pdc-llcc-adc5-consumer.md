# ADC5 reference event consumer

`mm8013-ktz-pdc-llcc-adc5-events-v1` 是第五个独立 consumer profile，继承
[PDC + LLCC consumer](README-mm8013-ktz-pdc-llcc-consumer.md)。它保留原 **184 = 159 + 25**、
PDC **4 + 1**、LLCC **4 + 1**，增加真实主线 IIO driver 的两次 reference 转换。
前四种 profile 的参数与编译结果保持；共享日志验收按下文收紧快照与终点合同。
QEMU 模型和 canonical guard 不作修改。

读取 IIO processed 文件会主动配置 ADC 并请求转换；这段程序只用于云端 QEMU。
它不提供真机采集入口。reference APID、转换码、数字版本、校准参数和虚拟延迟都不是
实测硅片事实。正确的 processed 数值、driver link 或 IRQ 总数不能单独证明事件链成功。

## 构建与运行合同

```sh
python3 -B scripts/research/system-kernel/research7-rpmh-clock/mm8013_ktz_consumer.py build \
  --adc5-events --linux-source /cloud/linux-6.12.114 \
  --dtc /cloud/tools/dtc --cc /cloud/tools/aarch64-linux-gnu-gcc \
  --output /cloud/mm8013-ktz-pdc-llcc-adc5-build
```

`--adc5-events` 与其他显式 build flags 互斥。DTS 继承 LLCC profile，只改 root model
与 chosen profile；ADC、SPMI、PDC、GIC、LLCC、timer、共享 HWEN 和 FSA 资源全部保留。
Image 与 15 个签名模块保留，仅编译新 init 和 DT。PID1 新增
`CONSUMER_ADC5_EVENTS=1`；PDC/LLCC 开关仍启用。该宏关闭时旧四种预处理结果保持。

运行仍使用[显式 artifact 身份合同](README-mm8013-ktz-consumer.md#选择新的固定-ci-产物)：

```sh
python3 -B scripts/research/system-kernel/research7-rpmh-clock/mm8013_ktz_consumer.py run \
  --qemu /cloud/qemu-build/qemu-system-aarch64 --qemu-source /cloud/qemu-tb371fc \
  --qemu-contract /cloud/qualified/qemu-contract.json \
  --qemu-contract-sha256 "$TB371FC_QEMU_CONTRACT_SHA256" \
  --artifacts /cloud/mm8013-ktz-pdc-llcc-adc5-build \
  --output /cloud/mm8013-ktz-pdc-llcc-adc5-run
```

继承的启动参数已显式启用 `adc5-reference=on`、SPMI reference、PDC legacy VERSION
`0x20000` 和 LLCC reference；ADC profile 不再添加模型属性。只在继承的通用 MMIO/
shutdown trace 上追加四个已有 GIC trace。实际 ELF、source、board、guard、输入及前后
摘要继续由 stable FD 合同绑定；传输仍是 TCG/stdio，不增加 QTest、QMP 或硬件转发。
每次实际运行须有自己的完整回执，输入构建和解析器 fixtures 不代替 guest。

## 固定主线接口

依据 [Linux v6.12.114 ADC5 driver](https://git.kernel.org/pub/scm/linux/kernel/git/stable/linux.git/tree/drivers/iio/adc/qcom-spmi-adc5.c?h=v6.12.114)，
完整文件 SHA256 为 `213b1985ddf16b89bf2eb968f9e7f7ccdcfe32f834f6d3c50356cb0ddec82281`。
此 driver 只提供 processed 读取。channel 分配后没有设置 `indexed`，固定
[IIO core](https://git.kernel.org/pub/scm/linux/kernel/git/stable/linux.git/tree/drivers/iio/industrialio-core.c?h=v6.12.114)
把 processed 后缀设为 `input`；因此文件名没有数字频道下标。

| 项目 | 精确合同 |
| --- | --- |
| DT endpoint | `/soc@0/spmi@c440000/pmic@0/adc@3100` |
| compatible / platform driver | `qcom,spmi-adc5` / `qcom-spmi-adc5` |
| DT child IRQ | SID0 / peripheral0x31 / bit0 / rising edge |
| 第一次属性 | `in_voltage_ref_gnd_input`，label=`ref_gnd` |
| 第二次属性 | `in_voltage_vref_1p25_input`，label=`vref_1p25` |
| 参考 DATA code | `0x0000` / `0x4b43` |
| 精确 processed 字节 | `0\n` / `1250021\n` |

换算来自固定 [qcom-vadc-common.c](https://git.kernel.org/pub/scm/linux/kernel/git/stable/linux.git/tree/drivers/iio/adc/qcom-vadc-common.c?h=v6.12.114)：
`floor(code * 1875 * 1000 / 0x70e4)`，pre-scaling 为1/1，factor为1。IIO core 原样输出
整数并加换行，不再除1000。这是本驱动返回的微伏数值；不能仅凭通用 IIO 单位约定改写。
两个默认配置都使用 absolute calibration、decimation2、avg0、settle0。

PID1 有界枚举实际 `iio:device*`，解析 symlink 后精确核对 IIO `of_node`、真实父设备
`of_node` 和 `driver`。它不假定 `iio:device0`，也不假定 IIO 目录具有 `device` 链接。
`name` 来自 `pdev->name`，只记录实际值，不拿它代替 driver 身份。两个 input 必须实际
枚举到，两个 label 必须与固定 DT 一致。目录记录、路径、文件和 EOF 都有容量检查。

目录打开使用目标 AArch64 ABI：`O_DIRECTORY=040000`（八进制，即0x4000），
`O_CLOEXEC=02000000`。依据固定
[AArch64 fcntl.h](https://git.kernel.org/pub/scm/linux/kernel/git/stable/linux.git/tree/arch/arm64/include/uapi/asm/fcntl.h?h=v6.12.114)，
其完整SHA256为 `6d43602d5db08d4f4acda256ba09009c43b9d93b9283ad9dd75ce7c9dd2b6864`。
0x10000 在该ABI是 `O_DIRECT`，会令不支持direct I/O的sysfs目录打开失败。
普通回归测试用实际目录打开函数和不执行I/O的stub核验传出的目标flags，
避免测试宿主的不同 `O_*` 编码代替guest合同。

## 每次转换的 IRQ 与静默观察

[SPMI driver](https://git.kernel.org/pub/scm/linux/kernel/git/stable/linux.git/tree/drivers/spmi/spmi-pmic-arb.c?h=v6.12.114)
定义 child hwirq 为 `(SID<<28)|(peripheral<<20)|(bit<<16)|APID`，APID 来自 controller 查表。
此模型 reference map 选择 APID18/PPID0x031/EE0，因此本 profile 要求动态读取的完整
hwirq 为 `0x03100012`；APID18 不是物理平板的固定编号。Linux virq 在运行中发现。

PID1 完整、有界读取 `/proc/interrupts` 到 EOF，按实际 CPU header 解析全部在线列；
选择唯一 `pmic_arb` / `pm-adc5` 行并验证解码身份。三颗 ADC 可有相同 action 名，
仅字符串匹配 `pm-adc5` 不够。拒绝重复/缺行、CPU 集变化、截断、溢出与逐 CPU 计数倒退。
回执保存实际 virq/hwirq、全部 CPU counts，以及每次读取前后的 monotonic 时间。

独立 `TB371FC_ADC5_EVENTS_V1` 输出包含10项 metadata、9项 checks与一个 completion：

1. IIO 身份、两个属性和 IRQ 行身份。
2. 一次 baseline，随后10次 quiet 快照；每轮补足至少10ms睡眠，整个窗口至少100ms。
3. 第一次 input 读取的开始/返回时间和实际字节；该 IRQ 行必须独立恰好增加1。
4. 第二次 input 同样必须独立恰好增加1，不能用两次总和+2代替。
5. 再取10次 quiet 快照，所有逐 CPU 计数保持，窗口至少100ms；随后独立 completion。

共有23份 IRQ 快照。睡眠中断会补足请求，失败明确退出。只打开两次目标 input，
不访问其他温度通道、debugfs、regmap、IRQ affinity/mask 或 driver reprobe 接口。
内核已有其他通道消费可在 trace 中出现，但不能归到这两次 reference 请求。
计数和快照本身并非原子屏障；“quiet”仅描述所记录的有界窗口，不保证永久无中断。

## 明确拒绝 100 ms polling fallback

`adc5_do_conversion()` 正常 completion 路径直接读取 DATA0 与 DATA1。
在 `poll_eoc` 模式或等待 completion 超过100ms后，驱动调用 `adc5_poll_wait_eoc()`，
读取 peripheral STATUS1（offset0x08），即使 IRQ 失败仍可能取得正确值。

因此 trace validator 在每个目标 request 到 DATA 完成之间，**拒绝任何 STATUS1 事务**。
它同时要求该次独立 child IRQ+1、两层 ACK、parent GIC 生命周期和正确 DATA。
不能把 host 用时、输出数值或单独的 child count 当作 completion 成功；IRQ core 的
计数本来就可能在 ACK 与 ADC ISR 调用 `complete()` 之前增加。

## 完整 SPMI → PDC → GIC 链

固定 QEMU 行为合同见 [ADC5 reference](https://github.com/cyjin-yl/qemu-tb371fc/blob/dadda4c80b13bb756b0bdb84b96dc771c70e44f5/tb371fc/docs/spmi-adc5-reference.md)
与 [SPMI arbiter](https://github.com/cyjin-yl/qemu-tb371fc/blob/dadda4c80b13bb756b0bdb84b96dc771c70e44f5/tb371fc/docs/spmi-pmic-arb.md)。
实现以固定源 `dadda4c80b13bb756b0bdb84b96dc771c70e44f5` 为基点；运行仍须提供匹配实际
ELF/source 的独立合同，不由文档 commit 自动授予另一个 ELF 的资格。

| reference 观察 | 地址或要求 |
| --- | --- |
| APID18 map / owner | `0x0c440948=0x01003100` / `0x0c40a748=0` |
| write channel / EE0 observer | `0x0c720000` / `0x0e600900` |
| CMD / STATUS | base+0 / base+8 |
| WDATA / RDATA | write base+0x10/+0x14；observer base+0x18/+0x1c |
| access / pending / arbiter clear | `0x0c720100` / `0x0c720104` / `0x0c720108` |
| aggregate pending | `0x0e700000` bit18 |
| peripheral clear | SPMI EXT_WRITEL offset0x14、length1、data01 |
| parent route | PDC pin1 → GIC SPI481 → INTID513 (`0x201`) |

验收消费整个 APID18 transaction stream，包括启动和尾部，检查 WDATA、CMD、
successful STATUS=1 与 RDATA 字节；0仅为尚未完成，3/5/9均拒绝。只接受固定主线用到的
peripheral accesses；拒绝重叠、遗留、数据先于成功状态或未知事务。配置读取与6字节
request写必须配对；目标配置须符合固定 DT 的默认参数；两次 DATA0/DATA1 各读一次。

每个目标转换须有同一 GIC lifecycle 内的 aggregate→ACC_ENABLE read1→IRQ_STATUS
read1→arbiter W1C→完成的 peripheral ACK，后者在 DATA 之前。初始化时的 LATCHED_CLR
或 access-enable write不算转换 ACK。额外 pending/ACK 必须归属一个完整转换；尾部
未知写、IRQ setup改变或未完成请求均失败。

追加的现有 trace 名为 `gicv3_icc_ctlr_write`、`gicv3_icc_iar1_read`、
`gicv3_icc_eoir_write`、`gicv3_icc_dir_write`；log backend 把 event.name 放在每行
payload前。固定 board 的 CPU affinity 是 `i<<8`：GIC CPU0x300对应普通MMIO CPU3。
逐次 child counter增加的CPU也必须对应实际 parent IRQ delivery CPU。

依据实际 CTLR bit1选择验收方式，并允许用户DATA读取与IRQ返回在不同CPU交错：

- mode0：IAR513 → chained ACK → EOIR1，同时降低优先级和deactivate。
- mode1：IAR513 → EOIR1先降低优先级 → chained ACK → DIR513结束active状态。

固定 [Linux GICv3 driver](https://git.kernel.org/pub/scm/linux/kernel/git/stable/linux.git/tree/drivers/irqchip/irq-gic-v3.c?h=v6.12.114)
会按EL2可用性选择模式，因此不假定总是mode1，也不错误要求EOIR在ACK之后。
第二次交付必须在第一次生命周期完成后；缺mode、错CPU、重复IAR、缺DIR等均失败。

通用MMIO write与GIC EOIR/DIR trace出现在callback/有效性检查之前；read不携带
MemTxResult。任何单条日志都不足以证明成功。没有直接ADC timer/ISR-complete trace；
本消费者只在完整guest、成功SPMI transaction、无fallback、逐次count、ACK、DATA、
两次parent交付与无fault的合取下报告有限reference事件消费。

## 日志完整性、CI 与未验证范围

同次 `pdc-mmio.log` 保留64MiB或环境更小上限，记录完整bytes/lines/SHA256。
末行不完整、达到上限、缺失、重复/错误shutdown、未结束transaction/GIC lifecycle
都失败。唯一 `qemu_system_shutdown_request reason=6` 必须是真正的末行，
其后追加其他设备的MMIO或guest事件也不能通过；没有默许的teardown例外。
旧184、PDC、LLCC、kernel/PID1、exit0与前后ELF/输入一致仍为必要条件。

QEMU 成功退出后，serial和trace各读取一次有界、regular/no-follow快照。全部域解析、
字节数、行数和qualified摘要使用同一份不可变bytes。封存前再次读取命名raw文件，
只用于与既有快照比较；若文件消失或改变则拒绝，不能改用新字节计算“合格摘要”。
所有域通过及原件一致之后才把局部结果合入success回执；失败文件的摘要另标为
diagnostic、`qualified:false`。这些防止混用日志的约束也应用于旧profile。

输入workflow构建其中显式列出的各profile，执行普通与`-O`的解析器/拒绝测试；不运行QEMU。
所有生成输入、trace、运行日志和身份回执留在仓库外。source中只保存接口、可复现要求
与明确标为synthetic的parser fixtures。

这个profile不证明真实电压/温度、模拟前端校准、物理APID/版本/latency、wake/CPU idle、
IRQ affinity更改、reset/migration、IRQ丢失注入恢复，或Android/macOS整机适配。
若真实guest与此合同不符，应保留失败证据并定位差异；正确数值不能用来放宽IRQ条件。

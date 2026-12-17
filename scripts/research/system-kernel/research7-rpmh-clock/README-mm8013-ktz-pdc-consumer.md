# Linux PDC legacy 模型消费者

`mm8013-ktz-pdc-legacy-v1` 是 [MM8013 / 双 KTZ 消费者](README-mm8013-ktz-consumer.md)
的第三个独立 profile。它将保留的 Linux 6.12.114 PDC 驱动接到已有的 QEMU PDC
寄存器区域，移除这个 profile 的 PDC RAM shim，并观察模型初始化及 SPMI pin1
配置访问。它不更改原 main/component profile、R17 DT 构建器、内核、15 个签名模块、
timer/HWEN 合同或旧 184 项输出序列。

普通单元测试、DT 差分和输入构建只能验证各自范围，不能证明 guest 已运行。
新 profile 的每次真实 guest 运行须保留自己的输入、源码、QEMU 与完整日志回执；
原 main profile 的 184 项成功不能代替它。

## 明确的模型选择

启动器只为这个 profile 添加 `-global qcom-pdc.reference-version=0x20000`。
`0x20000` 是已有模型的显式 legacy 测试身份；真机 VERSION 仍未测得，不能称作
TB371FC 的 silicon 版本。主线驱动依据 `< 0x30200` 选择 legacy enable bank，
没有据此证明 `0x20000` 是实机返回值。

依据为 [Linux v6.12.114 qcom-pdc.c](https://git.kernel.org/pub/scm/linux/kernel/git/stable/linux.git/tree/drivers/irqchip/qcom-pdc.c?h=v6.12.114)
和固定 QEMU 源的 [qcom-pdc.c](https://github.com/cyjin-yl/qemu-tb371fc/blob/dadda4c80b13bb756b0bdb84b96dc771c70e44f5/hw/intc/qcom-pdc.c)。
实际运行仍通过外部 artifact 合同绑定对应 ELF、源 commit/tree、板级源码与固定
canonical guard；不能只看 README 所列源链接就认定任意 QEMU 二进制符合条件。

| 项目 | 新 profile 的声明 / 消费 | 边界 |
| --- | --- | --- |
| PDC 主窗 | `0x0b220000 / 0x30000` | 主线驱动实际读取 VERSION、修改 enable/config |
| SPI type 窗口 | `0x17c000f0 / 0x60` | 保留 DT 声明；本驱动不消费该窗，出现访问即拒绝 |
| pin / SPI ranges | `0,480,94; 94,609,31; 125,63,1; 126,716,12` | 保留主线 ranges 及已有模型路由 |
| SPMI parent | PDC pin1、level-high → SPI481 / GIC INTID513 | 不把动态 Linux virq 号码写死为 513 |
| DT compatible | `qcom,sm8250-pdc`, `qcom,pdc` | 主线消费形式，不将下游 compatible 字符串移植过来 |
| CPU idle / wake | 保留原禁用和限制 | 不测试物理 wake、CPU idle 或 suspend |

专用 DTS 继承 FSA-enabled main profile，仅另换 model/profile，删除
`/reserved-memory/qemu-pdc-shim@90000000` 和
`/soc@0/interrupt-controller@90000000`，新增
`/soc@0/interrupt-controller@b220000`。节点 unit-address 与真实模型 base 一致。
新的 `reg` 使用所处主线 `/soc@0` 的两 address cells / 两 size cells；生成后的
DTB hash 只标识构造产物，不是原厂 DT 属性字节的 hash。

DT 验收要求两个删除、一个新增精确匹配。PDC 的 ranges、interrupt parent、SPMI
`interrupts-extended`、TLMM `wakeup-parent` 与 `post-init-providers` 必须符合原合同。
如 dtc 为重建的 PDC 分配另一个 phandle，只归一化已识别属性中的 provider cells；
不替换中断 specifier 的普通数值。phandle 必须唯一且有效。除此之外，全部节点与属性
仍接受原有逐字节比较，CPU idle、timer、HWEN、FSA 及其他中断关系不能顺带改变。

## 构建与运行入口

```sh
python3 -B scripts/research/system-kernel/research7-rpmh-clock/mm8013_ktz_consumer.py build \
  --pdc-legacy --linux-source /cloud/linux-6.12.114 \
  --dtc /cloud/tools/dtc --cc /cloud/tools/aarch64-linux-gnu-gcc \
  --output /cloud/mm8013-ktz-pdc-build
```

`--pdc-legacy` 与 `--component-only` 互斥。只有新 profile 的 PID1 使用
`CONSUMER_PDC_LEGACY=1`，原 profile 编译时不含新观察调用。Image、其他 initramfs
条目及 15 个模块继续按原校验规则保持字节不变。build 成功只构成输入构造证据。

使用已经核对的实际 QEMU artifact 合同运行：

```sh
python3 -B scripts/research/system-kernel/research7-rpmh-clock/mm8013_ktz_consumer.py run \
  --qemu /cloud/qemu-build/qemu-system-aarch64 --qemu-source /cloud/qemu-tb371fc \
  --qemu-contract /cloud/qualified/qemu-contract.json \
  --qemu-contract-sha256 "$TB371FC_QEMU_CONTRACT_SHA256" \
  --artifacts /cloud/mm8013-ktz-pdc-build --output /cloud/mm8013-ktz-pdc-run
```

运行继承原 TCG、stdio、稳定文件描述符、模型专用 guard 与退出验收，未增加
QTest/QMP socket 或宿主硬件转发。它是独立的 Linux stdio consumer，不替代受阻
的 QTest 测试。仅在已有授权的云端 QEMU 上运行；此 initramfs 不是 Android 真机探针。

## 同次运行必须联合满足的证据

1. 实际 ELF / 输入身份、运行前后字节、Linux boot、PID1、退出码 0，以及原有
   **184 = 159 observations + 25 metadata/request checks** 全部通过。
2. PID1 在 profile/model 身份检查之后，用 `readlinkat` 有界观察四个链接：
   `b220000.interrupt-controller` 的 `driver → qcom_pdc` 与正确 `of_node`，以及
   `c440000.spmi` 的 `driver → spmi_pmic_arb` 与正确 `of_node`。每轮重新读取四项，
   最多 300 轮，每轮请求 10 ms 延迟；不复用前一轮的成功值。截断、缺失或错误目标失败。
3. 独立 `TB371FC_PDC_LEGACY_V1` 序列必须恰好为四个链接观察加一个 completion
   marker；receipt 分别记录 `pdc_link_checks=4`、`pdc_metadata_checks=1`、`pdc_checks=5`。
   不将它们并入或冒充旧 184 项硬件观察。
4. 同次 `pdc-mmio.log` 必须包含 VERSION `0x20000`、138 个 pin 的初始 bank
   读/写 disable 序列，以及 SPMI pin1 的 type=level-high 和 enable bit1
   read/modify/write。bank 的其他有效 bit 可保留，不能为了通过测试将整 bank 限死为 2。
5. 所有 PDC 访问必须是 guest CPU 发出的对齐 DWORD、已支持寄存器与编码，且存在
   配对的读/改/写观察。模型报错、第二窗口访问、无关 offset 或缺失初始化均拒绝。
6. trace 必须在最后一次 PDC 访问后包含恰好一次
   `qemu_system_shutdown_request reason=6`，对应 guest-shutdown；没有尾部、错误原因、
   重复或提前出现的尾部均拒绝，防止把完整行截断的早期前缀接受为整次运行日志。

PDC 原生 IRQ 通常属于 chained handler，`/proc/interrupts` 不一定显示这一行，
所以此切片没有用 IRQ 名称出现与否代替实际寄存器消费证据。链接存在也可能先于
probe 完成，不证明 probe 生命周期最终完成，不锁定后续状态；四个链接读取不是
一个原子的设备状态快照。

## trace 上限与证明能力

日志使用已有的 `memory_region_ops_read`、`memory_region_ops_write` 和
`qemu_system_shutdown_request` 通用 trace 事件；未添加生产模型过滤或改 guard。
generic MMIO trace 会包含其他设备访问。启动器只在新 profile 的 QEMU 子进程设置
`RLIMIT_FSIZE`，取 64 MiB 和已有 soft/hard 限制的最小值，绝不放宽环境限制。
这也约束子进程写入的串口文件。达到上限、空文件、缺失或末行截断不能通过。
正常和失败的有限日志都记录 bytes、line count、SHA256；无法取得完整有限文件时
记录错误，不把部分读取的 hash 冒称完整文件。运行回执记录实际生效的文件上限。

QEMU 的 [memory.c](https://github.com/cyjin-yl/qemu-tb371fc/blob/dadda4c80b13bb756b0bdb84b96dc771c70e44f5/system/memory.c)
在 write callback 之前记录写 trace；read trace 不包含 `MemTxResult`。因此任何一条
trace 都不能独立证明 transaction 成功。这里只接受 links observed、完整 init/config
访问、原 184 项 guest 成功、无 kernel fault、guest-shutdown 尾部及正常退出的合取。
尾部改善日志连续性验收，但不是存储介质可靠性的独立证明。
shutdown 原因来自固定源的
[run-state.json](https://github.com/cyjin-yl/qemu-tb371fc/blob/dadda4c80b13bb756b0bdb84b96dc771c70e44f5/qapi/run-state.json)
和 [runstate.c](https://github.com/cyjin-yl/qemu-tb371fc/blob/dadda4c80b13bb756b0bdb84b96dc771c70e44f5/system/runstate.c)。

这份验收仍不注入 PDC 输入中断，不证明最终 IRQ 投递、边沿/电平保持、物理 wake、
suspend、CPU idle、reset/migration 或真机 VERSION。`0x20000`、初始 bank 零值
及访问顺序均属于明确的软件模型/主线消费合同，不能升级为未测的硅片事实。
MM8013 的 BATID/sample 继续 unknown/unbound，FSA 继续启用但未完成 Type-C 功能资格。

CI 只运行普通与 `-O` 单元测试，并分别构建 main/component/PDC 三种输入；不运行
QEMU。生成的输入、日志、receipts 与私有证据均保存在仓库外。

# PDC + LLCC control reference consumer

`mm8013-ktz-pdc-llcc-v1` 是第四个独立 Linux consumer profile，继承
[PDC legacy consumer](README-mm8013-ktz-pdc-consumer.md)。它保留原 **184 = 159 + 25**
和 PDC **4 个链接观察 + 1 个 completion marker**，额外观察主线 LLCC 配置流程。
原 main/component/PDC 三个 profile 的命令、编译开关和验收要求保持。

这个入口消费已有的 LLCC 数字控制模型。它不实现 cache data、coherency、分配流量、
性能计数、ECC 故障或物理中断，也不构成 Android/macOS cache 功能验收。
输入构建、解析器测试和真实 guest 运行各有独立回执，不能相互替代。

## 输入与唯一新增选择

```sh
python3 -B scripts/research/system-kernel/research7-rpmh-clock/mm8013_ktz_consumer.py build \
  --llcc-reference --linux-source /cloud/linux-6.12.114 \
  --dtc /cloud/tools/dtc --cc /cloud/tools/aarch64-linux-gnu-gcc \
  --output /cloud/mm8013-ktz-pdc-llcc-build
```

`--llcc-reference` 与另两个显式 build flags 互斥。它在保留的签名 initramfs 中仅替换
init，保留 Image 和 15 个模块。PID1 同时编译 `CONSUMER_PDC_LEGACY=1` 与
`CONSUMER_LLCC_REFERENCE=1`；旧 profile 不编入 LLCC 元数据观察。
新 DTS 继承 PDC DTS，仅换 model/profile 身份，LLCC 节点与原 R17 DT 逐字节保持。

`/soc@0/system-cache-controller@9200000` 必须 enabled，compatible 必须为
`qcom,sm8250-llcc`，仅有原 compatible/reg/reg-names 三项。四个 bank 位于
`0x09200000`、`0x09280000`、`0x09300000`、`0x09380000`，broadcast 位于
`0x09600000`，每窗 `0x50000`，资源名与次序固定；不新增 DT IRQ、clock 或 child。
PDC、timer、共享 HWEN、FSA 和 CPU idle 限制仍按原合同验收。

运行使用与原 consumer 相同的 [artifact 身份合同](README-mm8013-ktz-consumer.md#选择新的固定-ci-产物)：

```sh
python3 -B scripts/research/system-kernel/research7-rpmh-clock/mm8013_ktz_consumer.py run \
  --qemu /cloud/qemu-build/qemu-system-aarch64 --qemu-source /cloud/qemu-tb371fc \
  --qemu-contract /cloud/qualified/qemu-contract.json \
  --qemu-contract-sha256 "$TB371FC_QEMU_CONTRACT_SHA256" \
  --artifacts /cloud/mm8013-ktz-pdc-llcc-build --output /cloud/mm8013-ktz-pdc-llcc-run
```

只有新 profile 从 `initcall_blacklist` 删除 `qcom_llcc_driver_init` 一个 token，
并添加 **`-global qcom-sm8250-llcc.enabled-reference=on`**。其余 blacklist、PDC 的
显式 `reference-version=0x20000`、TCG、stdio、stable fd 与 canonical guard 不变。
没有新增 QTest/QMP 通道，也没有宿主硬件转发。QEMU 生产模型和 guard 不作修改。

## 主线来源与精确控制序列

参数和顺序来自 [Linux v6.12.114 llcc-qcom.c](https://git.kernel.org/pub/scm/linux/kernel/git/stable/linux.git/tree/drivers/soc/qcom/llcc-qcom.c?h=v6.12.114)
的 `sm8250_data` 与 `_qcom_llcc_cfg_program()`，完整原文件 SHA256：
`e7207a9dc7d2c545a4ebfc9e2987ab0a4b4b00fa48a613f00b06fe43c66aa2c3`。
helper 保存主线容量、优先级、ways 与布尔参数，再按四-bank reference 公式计算
ATTR0/ATTR1；不拿模型生成表的输出数值作为主线参数的独立证明。

必须在同一 guest trace 中依次看到：

1. bank0 `0x0923000c` 返回 `0x40000000`，选择四个 reference banks。
2. broadcast `0x09630000` 返回 `HW_INFO=0`。版本仍 unknown；不借 `v2` 名称伪造版本。
3. SID 顺序 `1,2,6,10,11,12,13,15,16,17,22,23,24,28,30,31` 的 16 行配置。
   每行先 ATTR1，再 ATTR0，随后 CAD 与 PCB 的 `regmap_update_bits`。
   SID17 在 16 与 22 之间，不能使用 vendor 表把它放在最后的顺序。
4. CAD 保持零；PCB 按主线 retain 位累积到 `0x51c39806`。
   已满足的值只读而不写，验收不要求冗余的零写。HW_INFO=0 跳过 WRSC 与
   WRSC_CACHEABLE，不给 GPU SID12 补写未执行的 WRSC bit。
5. 仅 SID1、13、31 在各自行尾执行 CTRL `3 → 2`，再轮询 STATUS。
   非终态可以是 `2`，每次终态必须实际读到 **`1`**；允许第一次读取就已到 `1`。

主线旧版轮询只要求 STATUS 的 BIT(1) 清除，`0` 也可能满足它。本消费者明确拒绝
全零状态，不能仅凭 driver link 或 probe return 判断 active。Linux 的 100 µs 轮询预算
与模型的 1000 ns 虚拟延迟都不代表本次测量得到的硅片时间。
模型行为边界见固定源的 [LLCC 合同](https://github.com/cyjin-yl/qemu-tb371fc/blob/dadda4c80b13bb756b0bdb84b96dc771c70e44f5/tb371fc/docs/llcc-sm8250.md)。

## 有界元数据与完整 trace 合取

PID1 在 QEMU profile/model 身份检查和 PDC 观察之后，每轮重读以下四项，最多
300 轮、每轮请求 10 ms 延迟；截断、额外字节、缺失和错误目标均失败：

| 独立 LLCC step | 观察 |
| --- | --- |
| `llcc-driver-link` | `9200000.system-cache-controller/driver` 指向 `qcom-llcc` |
| `llcc-of-node` | 父设备对应正确的主线 LLCC DT node |
| `edac-child-parent` | `qcom_llcc_edac` 子设备链接位于该 LLCC 父设备下 |
| `edac-child-modalias` | 文件精确为 `platform:qcom_llcc_edac\n`，随后为 EOF |

四项使用独立 `TB371FC_LLCC_REFERENCE_V1` marker，再加一个 completion marker，
单独记录 `llcc_metadata_observations=4`、`llcc_completion_markers=1`、`llcc_checks=5`。
它们是软件元数据观察，不冒充四次 cache 状态读。

主线在全部配置成功后才注册 EDAC child，因而 child 元数据比早期父 driver 链接
提供更靠后的控制流证据。它仍不锁定 probe 生命周期或后续绑定状态。保留 Image 内建
LLCC，而 EDAC_QCOM 未启用；新 profile 不补 EDAC 模块，因此不能宣称 EDAC driver
绑定、polling 或 ECC 工作。主线 LLCC 没有在此路径创建 vendor perfmon child。
父驱动也没有提供普通 sysfs 的 active/version/bank-count 读接口。

同次 `pdc-mmio.log` 继续使用通用 MMIO 与 shutdown trace，受原 64 MiB/环境更小限制
约束并记录 bytes、line count、SHA256。每条 LLCC 访问都要满足 guest CPU、对齐 DWORD、
正确稀疏 leaf 名称与物理地址。一个 leaf 可以包含多个连续 DWORD，例如 ATTR1 SID1
仍属于 `.broadcast.21008`，STATUS SID1 属于 `.broadcast.01000`；不把后缀误当当前 offset。

验收完整消费全部 LLCC 事件。16 行与三次 activation 后的任何额外 LLCC 读写、
deactivate 或属性改变均不能被忽略；最后一次 LLCC/PDC 访问之后必须有唯一的
`qemu_system_shutdown_request reason=6`。缺尾、截断、错误原因、重复尾部或模型拒绝
信息均失败。随后仍要求同次完整旧184、PDC4+1、LLCC4+1、boot/PID1、无 kernel fault、
正常退出和运行前后 ELF/输入身份一致。

write trace 位于 QEMU callback 之前，read trace 不包含 MemTxResult，所以单条日志
不能独立证明 MMIO 成功。本验收只在上述合取成立时报告配置访问与三次实际 active
状态读取；它没有另做 shutdown 时刻的状态 readback，不能把早期状态值描述成末时刻
持续 active 的独立测量。完整日志中没有后续 LLCC 访问是另外一个有限事实。

## CI 与未验证范围

现有输入 workflow 同时构建四种 profile，并执行普通及 `-O` 解析器/拒绝单元测试；
不运行 QEMU。生成输入、日志、身份回执和运行证据留在仓库外。

新 profile 不证明真实 bank/revision、cache data/coherency、GPU SID12 激活、ECC/IRQ、
性能计数、memory-controller 数、reset/migration、物理时序或 wake。改变内核配置以启用
EDAC 会引入额外访问：主线 EDAC 即使没有 IRQ，也会先执行 core_setup MMIO，再选择
polling，不能沿用此 profile 的资格。

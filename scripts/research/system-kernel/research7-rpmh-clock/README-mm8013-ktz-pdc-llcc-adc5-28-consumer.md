# 28 个 ADC5 IIO 声明与六次 reference 转换

`build --adc5-28-multi-events` 是独立的第七个 runtime profile：
`mm8013-ktz-pdc-llcc-adc5-28-multi-events-v1`。它把已有
[11 条补充声明](README.adc5-dt-declarations.md) 纳入主线 ADC5 probe 和 IIO metadata
观察，继续执行原 [三端点 consumer](README-mm8013-ktz-pdc-llcc-adc5-multi-consumer.md)
的六次 reference 转换。**新增 11 个模拟输入不被请求，其数值、供电与校准仍未验证。**

该 profile 使用
`sm8250-lenovo-tb371fc-mm8013-ktz-pdc-llcc-adc5-28-multi-qemu-6.12.dts`。
它 include 已有 declarations-only DTS，只替换根 `model` 与 chosen profile 两个身份属性。
原四个 static-only 文件及其入口保持；static-only DT 仍携带旧 multi 身份和额外节点，
因此仍不能通过旧 runtime 的整树比较。新 profile 不把那个入口暗改成运行入口。

## 三个独立的观察层

### 1. 精确的 DT 声明

构建器核对 SID0/2/4 分别有 8/13/7 个 child，共 28 个。11 个新增 child 的所有属性
必须与 static-only 契约逐字相同，包括显式 `reg`、`label`、比例、三个 settle 200
与两个 ratiometric 布尔属性，以及其他属性的缺省状态。比较副本只移除这 11 个精确
节点，再执行原来的全树比较；原 17 个通道、控制器资源、IRQ、phandle、PDC、LLCC、
HWEN 和 timer 约束继续检查。不会补写推测的 decimation、average 或校准数据。

通道类型来自固定
[Linux v6.12.114 的 `adc5_chans_pmic` 表](https://git.kernel.org/pub/scm/linux/kernel/git/stable/linux.git/tree/drivers/iio/adc/qcom-spmi-adc5.c?h=v6.12.114)，
命名和属性遵循
[同版本 binding](https://git.kernel.org/pub/scm/linux/kernel/git/stable/linux.git/tree/Documentation/devicetree/bindings/iio/adc/qcom,spmi-vadc.yaml?h=v6.12.114)。
例如 `bat_id` 仍是声明中的 label，主线把 selector `0x4b` 注册为温度类型；这里不据此
推导物理电池识别电路，也不把 `usb_in_i_uv` 的名字升级为已校准的 USB 电流读数。

### 2. IIO 名称与 label metadata

PID1 复用三端点 consumer 的动态 IIO、parent driver、of_node 与 child IRQ 身份发现。
每个端点的目录完整读到 EOF，对照固定表逐项核对所有 `in_*_input` 与 `in_*_label`
名称。缺失、重复、额外名称或错误 label 都失败。目录中的其他非输入 metadata 不参与
此清单；不把目录枚举顺序或 `iio:deviceN` 数字固定成硬件身份。

新阶段只打开 28 个 `_label` 属性；`_input` 只验证目录名称存在。
[IIO core 的 label getter](https://git.kernel.org/pub/scm/linux/kernel/git/stable/linux.git/tree/drivers/iio/industrialio-core.c?h=v6.12.114)
在该 driver 未提供 `read_label` 时输出 `extend_name`，不调用 ADC `read_raw`。
selector 是受检 DT 与固定表的关联，不是本阶段读取硬件 selector。

独立 marker 为 `TB371FC_ADC5_28_INVENTORY_V1`，共 32 条记录：28 条 channel、
3 条 endpoint 和 1 条 complete。每端点记录必须在对应动态身份之后，全部库存必须
在既有 IRQ baseline 之前完成。主机还把它们与同次运行的三端点 metadata/virq 绑定。

`label_reads=28` 只计算新库存阶段；原 reference metadata 阶段另读六个 label。
`added_input_reads=0` 表示受审代码路径没有新增 input getter 调用，与同次 trace 的
通道允许域共同约束；它不是 syscall tracing 产生的动态调用计数。库存 complete
不代表后续六次转换成功，也不证明设备注册在整个生命周期持续不变。

### 3. 主线 probe 的版本读取与六次 reference IRQ

固定 ADC5 driver 的 `adc5_get_fw_channel_data()` 对每个显式 settle 属性读取一次
`ADC5_USR_REVISION1` 起始的两个字节，再选择 settle 表；全部通道解析先于该端点的
`platform_get_irq()` 与 IRQ setup。旧 17 声明需要 SID0/2/4 的 3/1/3 次版本读取；
新 SID2 `0x0e/0x4b/0x4e` 三个 settle 属性使本 profile 的合同成为 **3/4/3，共 10 次**。
这三个新增读取本身不发 conversion request，也不读 ADC 外设 STATUS1。

固定
[QEMU ADC5 源](https://github.com/cyjin-yl/qemu-tb371fc/blob/dadda4c80b13bb756b0bdb84b96dc771c70e44f5/hw/misc/qcom-spmi-adc5.c)
返回 `[minor=0x03, major=0x05]`；
[SPMI arbiter](https://github.com/cyjin-yl/qemu-tb371fc/blob/dadda4c80b13bb756b0bdb84b96dc771c70e44f5/hw/misc/qcom-spmi-pmic-arb.c)
把两字节装入 RDATA，并给出 transport DONE。这是 reference 行为，**不是真机 revision
测量**。同样，APID18/16/19 是现有模型对 SID0/2/4 的参考映射，不能从 DT 声明推成
物理 APID。

新门消费整个 trace 中三个 APID 的全部完整事务，逐端点核对每次 revision 的 CMD、
transport 状态、RDATA `[3,5]` 和结束位置。每笔必须早于该端点最早的 IRQ 配置
**读取或写入**以及转换请求，不只比较首个 write；额外或重复 probe 的版本事务也
失败，不能读够前十笔就忽略剩余记录。允许 transport busy 轮询后到达 DONE，
transport STATUS 与 ADC 外设 STATUS1 是两个不同地址域，不能混为一种轮询。

版本事务之后，继续完整消费原六次请求：SID0、2、4 各 ref0/ref1。27 次共享
`/proc/interrupts` 快照、30 项 multi 检查和逐次目标 `+1` / 两个 peer 的逐 CPU
向量不变保持。每次必须有同 APID 的 SPMI request/data、两层 ACK、GIC513 mode1
IAR/提前 EOIR/最终 DIR，且目标请求到 DATA 之间无 ADC STATUS1 轮询。
参考输出仍为 `0` / `1250021`，是既有模型代码与主线换算的结果。

原 17 通道的非 selected 活动仍完整分类，不计作六次 reference 成功；其 STATUS1
次数独立记录。新增 11 通道没有被加入转换允许域，若 trace 出现这些通道的转换，
本切片明确拒绝，而不是由库存存在推导其模拟量资格。

## 构建与运行接口

```sh
python3 -B scripts/research/system-kernel/research7-rpmh-clock/mm8013_ktz_consumer.py build \
  --linux-source /cloud/linux-6.12.114 \
  --dtc /cloud/tools/dtc --cc /cloud/tools/aarch64-linux-gnu-gcc \
  --adc5-28-multi-events --output /cloud/adc5-28-inputs
```

所有显式 profile flags 互斥。构建仍保留同一 sealed Image、15 个签名模块和 initramfs
其他条目，只生成该 profile 的 PID1 与 DT。第七个 profile 的 QEMU argv 与旧 multi
相同：纯 TCG、CPU SP、既有 model-only guard、PDC legacy reference `0x20000`、LLCC
reference 及 ADC5 reference 属性，不修改硬件模型或 guard。默认历史 ELF 合同保持；
新的固定 ELF 通过主入口文档的显式 artifact identity 合同选择。

运行入口按 `build.json`、实际 DT 和 PID1 编译身份交叉核对 profile，不需要新的 run
flag。真实运行由调用者提供独立输出目录，不能把静态编译或 parser fixture 当作 guest。
同一次 QEMU 正常退出后，serial 与 trace 各取得一个有界、regular/no-follow 的字节
快照。原 184（159+25）、PDC 4 metadata+complete、LLCC 4 metadata+complete、multi
及新增两域都使用这些相同字节；唯一 reason6 shutdown 必须是 trace 末行。
保留的 raw 文件在最终收据前必须仍存在且字节不变。异常不留下已通过的 domain 结果。

新增的成功结果域如下：

| 结果域 | 核对内容 | 不表示 |
|---|---|---|
| `adc5_28_inventory` | 32 records；28 个 input 名称和 label；动态 IIO/virq 归属 | 新增模拟量已读取、注册永久存在 |
| `adc5_28_probe_trace` | 全部 10 次 revision，3/4/3，数据03/05，完整 transport 和阶段位置 | 真机版本、物理校准 |
| `adc5_multi_events` | 原 30 checks、27 快照、六请求和逐 CPU child/peer 差分 | 共享父 IRQ 总数可替代 child |
| `adc5_multi_event_trace` | 原六次完整事件链、零 selected STATUS1、其他活动完整分类 | 新 11 通道数值或所有 ADC 永不轮询 |

每次回执必须同时固定 source commit/tree、helper/C/DTS 字节、构建工具与输入、真实
QEMU ELF 前后 SHA256、guard 和板级源身份、serial/trace 快照及所有 domain 结果。
probe 的 `trace` 身份必须与 PDC、LLCC 和 multi trace 完全相同。事实报告保留 reference
与物理观察边界，不把输入构建、单测或 CI 资格写成真机 ADC 已适配。

## 验证范围

输入 CI 保留旧六个 profile 的构建调用，增加第七个构建，并显式执行现有 static-only
八个测试和 consumer 测试，均包含普通模式与 `python -O`。它不运行 QEMU。
新增普通测试覆盖库存缺项/混身份/时序、版本数目/值/transport/首配置 read 边界、
新增通道被误用于转换、同快照多域组合以及 profile 互斥。这些 authored 记录只证明
验收器的接受和拒绝规则。真实 guest 成功须由每次独立 raw 证据与完整运行合同决定。

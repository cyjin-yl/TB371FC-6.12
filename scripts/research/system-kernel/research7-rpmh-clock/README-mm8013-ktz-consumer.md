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

PID1 在任何 I2C 或 brightness 写入前检查专用 QEMU DT 身份与内核 release。
该身份约束用于防止把诊断 initramfs 误用于保留的真机配置；不声称它是安全隔离机制。
本切片不读取或使用真机私有 dump，不需要重新构建内核、签名模块或取得签名私钥。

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
`/timer.interrupts` 四项改变。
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
编译身份互不匹配，不能互换 initramfs 使身份检查失效。

## 运行与判定

```sh
python3 -B scripts/research/system-kernel/research7-rpmh-clock/mm8013_ktz_consumer.py run \
  --qemu /cloud/qemu-build/qemu-system-aarch64 --qemu-source /cloud/qemu-tb371fc \
  --artifacts /cloud/mm8013-ktz-build --output /cloud/mm8013-ktz-run
python3 -B scripts/research/system-kernel/research7-rpmh-clock/test_mm8013_ktz_consumer.py -v
```

启动器必须先执行 QEMU canonical `tb371fc/scripts/model_only.py` 的命令校验，
使用 TCG、无默认设备/用户配置、仅 stdio 串口、文件形式的内核/DT/initramfs。
它不请求 QMP/QTest socket；这不是更换某个被拒绝测试的 transport。
若执行环境拒绝当前所需操作，保留失败，不绕过访问控制。
`--diagnostics` 仅增加 kernel `initcall_debug` 与 QEMU MMIO 错误日志。

退出码为 0 不能单独构成成功；还需按顺序出现全部 PID1 检查，任何丢失、重复、
数值错误、guest FAIL 或 kernel fault 都会失败。单元测试中的 marker 文本仅用于
测试拒绝错误结果的逻辑，不是运行证据。实际构建/串口结果写入指定的新目录，
不把生成的 Image、initramfs、DTB、日志、receipt 或 private dump 加入代码仓库。
[CI](../../../../.github/workflows/mm8013-ktz-consumer.yml) 只执行拒绝错误结果的单元测试和
两种输入构建；CI 构建通过不表示已完成 QEMU guest 检查。

## 尚未覆盖的边界

这个 DT 继承 R17 的 PDC RAM shim 和 CPU idle 限制，不能证明真实 PDC/IRQ、
休眠唤醒、reset/migration、GPIO54 实测 settle 时间、背光光学输出或电池化学行为。
启动参数还保留原 `initcall_blacklist`：LLCC、TSENS、显示/GPU/视频时钟控制器、
UFS、DWC3/USB、SDHCI，以及未使用 clock/power-domain 的清理等路径没有执行，
其驱动能力不能由本次消费者检查推定。主 profile 是 **FSA-enabled consumer fixture**：
FSA 探测保持启用，但未添加 VCC/ENN handoff，仍不构成 Type-C 功能验收。
标准 sysfs 返回值与两片寄存器回读比仅见设备节点更强，但仍是该 QEMU reference
profile 的 Linux 消费证据。Linux 检查结果不能自动提升为 macOS、真机显示或 GPU 完成。

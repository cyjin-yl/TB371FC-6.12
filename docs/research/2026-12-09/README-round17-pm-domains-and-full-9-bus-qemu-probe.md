# Round 17：PM domains 与 full-9-bus GENI I2C companion probe

## 范围与安全边界

本轮只在 QEMU 上验证，没有对物理 TB371FC 做 fastboot、解锁、刷写或其他写操作。

```text
device_flashed_or_modified: false
booted_on_physical_tb371fc: false
```

`boot_receipt`、`pm_rpmh_regulator_receipt` 与 `full_9_bus_probe_receipt` 分开记录；编译通过不被当作运行通过。

## 构建位置与产物复用

历史 Linux 6.12.114 内核、模块与 initramfs 于 2026-12-09 在 CT102（PVE 宿主 `doesvm` 上的 LXC）`tank/hot/shenko-build/tb371fc-round17-20261209` 编译。该历史构建违反 owner 的“禁止在 PVE 宿主/CT102 上编译”规则，这里明确记录，不掩盖。

后续 DTB、PID 1 与 initramfs 工作全部在 VM100 / `doesworkstation` 进行；历史 DTB/PID 1 构建通过 `$HOME/orca/tb-builds/with-heavy-slot.sh` 排队，最终 DTB 重跑与 QEMU probe 的临时产物放在 owner 批准的本地临时存储并在阶段结束后删除。没有在 CT102 重新编译内核。本轮沿用已构建的 Image 与 15 个签名模块；Image 以 `evidence/round17-Image.xz` 入库，同时绑定压缩包与解压后 38371336 字节 Image 的 SHA-256。模块字节数与 SHA-256 同时绑定到 `evidence/round17-modules.tsv` 和已纳入仓库的 `evidence/round17-initramfs.cpio.gz`，校验器另核对 initramfs 整体哈希与 PID 1。板级 config 校验不再无条件放行修改，而是对照 PR #76 锚点，要求相对 base 仅追加固定六项 PM 配置块；Round 10 复用同一严格校验。详细哈希见 `evidence/round17-build-receipts.log`。

## CONFIG_PM 与运行时证据

板级 fragment 新增且仅新增以下六个选项：

```text
CONFIG_PM=y
CONFIG_PM_SLEEP=y
CONFIG_PM_GENERIC_DOMAINS=y
CONFIG_PM_GENERIC_DOMAINS_OF=y
CONFIG_ARM_PSCI_CPUIDLE=y
CONFIG_ARM_PSCI_CPUIDLE_DOMAIN=y
```

编译期证据：`evidence/round17-config-pm.log`。运行时证据：`evidence/round17-pm-runtime.log` 与完整串口 `evidence/round17-qemu-tb371fc-full-9-bus-serial.log`，包含内核命令行、`cpuidle: using governor menu`、PSCI CPU PM domain 拓扑初始化、`18200000.rsc` 两个 regulator 节点以及 RPMh regulator 实际 `Setting` 行。`18200000.rsc` 没有 `-EPROBE_DEFER`。

## QEMU full-9-bus 条件

- QEMU artifact commit：`d42ef8a5f716f1167500ca469334d602bcb7cfae`，QEMU 11.1.3。
- Machine：`-M tb371fc`，`rpmh-profile=reference`。
- Round 16 full-probe DTS 的 `&epss_l3` 保持 `disabled`。
- `qcom-gpu-cx-gdsc.boot-collapsed-reference=off`。
- wrapper0 保留 `0x9c0000/0x6000` resource，由 `qcom-sm8250-geni-hs.enabled-reference=on` 提供 `0x9c0004` version word；不使用 generic loader。
- `uart6` 禁用，SE4 禁用；其余九条 GENI I2C SE 保持启用。
- PDC 使用 QEMU-only reserved-RAM shim，`reg` 与 `no-map` 均保留 `0x30000` 字节，匹配 `qcom-pdc` 的映射范围；真实 Linux PDC IRQ domain 不变。
- 九条 I2C 节点保留 `post-init-providers`，避免 QEMU 建模的 PM-domain/fw_devlink 拓扑阻止 children probe。
- `keep_bootcon` 避开 QEMU 下 `unregister_console_locked() -> synchronize_srcu()` 控制台注销死锁。
- QEMU PSCI CPU_SUSPEND reference 保留 CPU PM domain，但 DTS 禁用两个 CPU idle state。
- CTN730 的 `wakeup-source` 仅在 QEMU overlay 中删除：artifact 不投递 PDC wake IRQ，保留它会触发 `device_init_wakeup() -> wakeup_source_remove() -> synchronize_srcu()` 并卡住模块 init。IRQ、GPIO 与 driver binding 保留。
- PID 1 同时写 `/dev/kmsg` 与 `ttyMSM0`，避免突发 `/dev/kmsg` ratelimit 丢失后续 receipt。QEMU artifact 只启用 MM8013 所在 SE3/data-reference，没有 MM8013 从设备模型；因此不发起可能永不完成的 I2C transfer，而是明确记录 `TB371FC_R17_MM8013_NOT_MODELED artifact=d42ef8a5`，不伪造寄存器读回。
- KTZ8866 驱动要求非 dummy 的 `hwen-supply`，而 QEMU artifact 没有 GPIO54 与 HWEN 模型。最终 overlay 不伪造该 supply：`backlight_hwen` 保持 `disabled`，两个 KTZ8866 companion 节点存在但未绑定，`TB371FC_R17_BACKLIGHT_BRIGHTNESS=(err -2)` 证明没有 brightness 节点。历史 final88 DTB 的 `hwen-supply` 是悬空 phandle，曾产生 `-ENODEV` probe 日志；当前可复现构建修正了该引用，因此不再把旧 `-ENODEV` 文本当作新串口的成功条件。contract 使用更严格的 `not_bound_hwen_supply_disabled` 状态，并拒绝任何伪装的 registered-backlight 回执。

## 运行结果

最终串口回执包含 9/9 条 adapter：

```text
i2c-1, i2c-3, i2c-5, i2c-9, i2c-11, i2c-13, i2c-15, i2c-16, i2c-19
```

以及 12 个 I2C companion 设备节点、15/15 模块 `finit_module()` 返回 0。真实绑定包括 CTN730（`1-0028`）和四个 TFA98XX（`15-0034`、`15-0035`、`15-0036`、`15-0037`），并有 SMB1396 `0x0901`、CTN730 `Discharging`、ADC5 IIO 与 `/proc/sys/kernel/tainted == 0` 回执，最终到达 `EL0_READY` 并干净关机。KTZ8866 的未绑定状态与 brightness 缺失如上所述，不计为成功绑定。完整证据以串口文件与 contract 为准。

### 明确未覆盖项

- `full_9_bus_i2c_companion_probe_completed_in_qemu: true` 表示九条 GENI I2C bus 均完成 adapter 注册和 companion probe 流程，**不表示十二个 companion 全部绑定成功**。
- MM8013 在 QEMU artifact 中无从设备模型，只有 `NOT_MODELED` 回执，没有成功 bind 或寄存器读回。
- KTZ8866 在 QEMU 中没有 HWEN GPIO/supply 模型，两个节点均未绑定；本轮没有 brightness 写读回执。
- PS5169、NT36523、GT9772、HI1339、S5K4H7 等模块加载成功，但本轮串口没有对应 companion bind 回执；不能把模块加载当成外设跑通。
- 本轮不验证物理硬件、不验证真实 PDC wake IRQ，也不声称 QEMU-only shim 是物理 PDC binding。

## 复现

CI 会从固定 UniXNU PR #126 artifact run 下载 QEMU 11.1.3，核对二进制 SHA-256 与 `source-commit.txt`，用 Linux 6.12.114 自带 dtc 从当前 tree 构建 DTB 并核对 contract 哈希，然后使用当前 DTB、已哈希绑定的 initramfs 和从入库 `evidence/round17-Image.xz` 解压且复核 SHA-256 的 Round 17 Image 重跑 full-9-bus probe。构建脚本只在临时 overlay 中把三处历史兼容写法归一化：为 `zap-shader` 补回等价 label，把旧 DSI clock 宏替换为 SoC DTS 本身使用的索引 `0`/`1`，并恢复 final88 已知可启动构建对 `backlight_hwen` 的 `disabled` 状态；三处都要求精确匹配，未匹配即失败，不修改仓库中的基础 DTS。历史串口文件仍由 contract 的 bytes/SHA-256/lines 固定；CI 的新串口必须通过同一组语义校验。PDC 修正后的最终串口包含 `0x808c0000..0x808effff (192 KiB)` reservation，且不含 `invalid reg size`。

```sh
QEMU_BINARY=/path/to/qemu-system-aarch64 \
KERNEL_IMAGE=/path/to/Image \
QEMU_DTB=/path/to/round17-full-9-bus.dtb \
INITRAMFS=/path/to/round17-initramfs.cpio.gz \
SERIAL_LOG=/path/to/serial.log \
scripts/research/system-kernel/research7-rpmh-clock/round17-qemu-run.sh
```

校验：

```sh
python3 -B scripts/research/system-kernel/research7-rpmh-clock/test_round17_pm_domains_full_9_bus_contract.py -v
python3 -B -O scripts/research/system-kernel/research7-rpmh-clock/test_round17_pm_domains_full_9_bus_contract.py -v
python3 -B -O scripts/research/system-kernel/research7-rpmh-clock/test_round17_pm_domains_full_9_bus_contract.py --verify-git-add-only
```

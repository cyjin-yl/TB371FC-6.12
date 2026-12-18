# 显式 BWMON23 bundle 输入验收

这是独立的输入检查入口，只接收调用方已固定 manifest SHA256 的
`usb-qce-hash-bwmon23-v1` 公共 bundle。它不加载模块、构建输入、启动
QEMU，也不执行 BWMON、QCE、AF_ALG 或 ICC 请求。目前没有本片实际验收过的
23 模块 bundle；普通测试使用作者提供的文件格式夹具。

## 显式选择与旧入口

`mm8013_ktz_consumer.py check-bwmon-bundle` 要求给出目录及外部 manifest pin：

```sh
python3 -B scripts/research/system-kernel/research7-rpmh-clock/mm8013_ktz_consumer.py \
  check-bwmon-bundle \
  --icc-kernel-bundle "$BWMON23_BUNDLE_DIR" \
  --icc-bundle-sha256 "$BWMON23_MANIFEST_SHA256"
```

程序接口为
`read_cpufreq_bundle(directory, expected_sha, bwmon_inputs=True)`。
新参数必须为布尔值，与 `usb_reference=True`、
`qce_hash_inputs=True` 互斥。缺少显式选择时，不会按模块数量自动升级模式。

| 选择 | module_profile | 模块 | public_files | 包含 bundle.json 的叶文件 |
| --- | --- | ---: | ---: | ---: |
| 原默认 | 必须缺项 | 15 | 21 | 22 |
| 原 USB 输入／运行入口 | usb21-v1 | 21 | 27 | 28 |
| 原 hash22 输入检查 | usb-qce-hash22-v1 | 22 | 28 | 29 |
| 新 BWMON23 输入检查 | usb-qce-hash-bwmon23-v1 | 23 | 29 | 30 |

前三种入口仍拒绝 BWMON23。新入口也拒绝它们的库存。build、run、PID1、
模块加载计划、DT、guest 串口门和 QEMU finisher 都保持原实现；没有新的
boot 或 runtime 选项，不能把本输入检查结果用作原生运行资格。

## 复用的输入与 hash-only 合同

新入口继续使用原公共叶文件、外部 manifest SHA、AArch64 Image / IKCONFIG、
证书、强制签名配置、每模块 ELF / vermagic / PKCS#7 trailer、公开与 installed
身份、原15历史 TSV、有限库存和最终重读门。新增的 `icc-bwmon.ko`
也经过这些原字节检查。

完整 QCE 检查继续验证 hash-only config、AF_ALG built-in、来源声明、
derived_baseline 和 qcrypto 行。其预期外层 profile、请求顺序及数量明确使用
BWMON23；不能保留一个自称22模块的 QCE 子回执。旧 hash22 默认调用及输出语义
保持。两种 hash 输入检查共享原严格 config 解析；原 CPUFreq 和 USB parser
没有改变。

读取成功仍不意味着在消费者中重做密码学或依赖分析：

- `producer_signature_verification=true`；
- `consumer_cryptographic_reverification=false`；
- `producer_dependency_closure_verification=true`；
- `consumer_dependency_graph_reverification=false`。

消费者不调用 OpenSSL、modinfo 或 depmod，不从未交付的 modules.dep 推造图。
这些 producer 声明必须由调用方固定的同次 manifest 提供来源。

## 新 BWMON 交叉绑定

输入必须满足以下条件：

1. 实际公共 config 只有一个 `CONFIG_QCOM_ICC_BWMON=m`。缺项、
   显式 n、y、重复符号均失败；config_delta 不得声称修改此符号。
2. 实际 modules.builtin 不得含 `drivers/soc/qcom/icc-bwmon.ko`
   或带 `kernel/` 前缀的同一条目。
3. 库存必须为原 hash22 顺序后追加 `icc-bwmon.ko`，
   内部模块名为 `icc_bwmon`。遗漏、第24个依赖或额外公共叶仍失败。
4. `bwmon_inputs.bwmon_module` 的**8个字段**必须逐项等于实际所选
   签名模块行：filename、name、identity、installed_identity、installed_path、
   depends、vermagic、signature。原 installed mode 可以不同于公开副本的0644，
   但必须保持自己的合法形态与一致的 bytes / SHA256。
5. effective_config 与 modules_builtin 的摘要必须等于本次实际读取字节。
   BWMON 子回执的 profile、数量、完整顺序、schema、驱动名及配置 presence/value
   必须与固定 producer 合同一致。
6. 三份主源身份在 `config_dependency_sources.fixed_sources`
   和 `bwmon_inputs.source_dependencies` 中必须相同，并匹配下表。
   检查的是 manifest 中的声明，未重新读取 assembled source。

| 固定 v6.12.114 主源 | Bytes | SHA256 |
| --- | ---: | --- |
| drivers/soc/qcom/Kconfig | 9776 | e58dacc7ba0726a9f50cd63a3c8fe477cdec9910aef8337bb31ad84af34a3936 |
| drivers/soc/qcom/Makefile | 1714 | 9968a6dc2f44fc62eb14432f7a4ef262c70fa784522c09bb8e8430c6fd7a5244 |
| drivers/soc/qcom/icc-bwmon.c | 29794 | 407095c3eec735375e273c4f42cadab23cf5026a609a3efb86e66bd20e610488 |

固定 producer recipe 的原 IKCONFIG 是297075字节，
SHA256 `fc30ee636c97005378054176ddb2ea6aac7a2366338b50ed63684f53f28d3b30`。
BWMON 子回执的 baseline_config 必须声明这个身份，且 baseline 配置声明明确为 m、
requested_change 为 false。**原 baseline 不是公共叶文件，本入口没有重读它。**
因此 `consumer_bwmon_baseline_reverification=false`，
`consumer_bwmon_config_source_reverification=false`；
实际公共 config / builtin 读取另标
`consumer_bwmon_config_builtin_reverification=true`。
这些有限标志不能替代 producer 的装配、olddefconfig 或签名回执。

## 资格与保留边界

BWMON 子回执中的 native_binding_qualified、native_mmio_observed、
native_traffic_accounted、native_irq_observed、native_icc_request_observed、
physical_or_guest_qualification 都必须为 false。QCE 原有 native / selftest
false 门也保持。

CLI 仅在完整固定叶文件集合的第二次读取成功后，才输出
`input_bytes_verified=true` 和
`retained_input_bytes_verified=true`。
输出同时保留 guest_started=false 与上述各项有限范围。检查失败不输出成功回执，
不尝试修复目录或补装模块。

这不证明 BWMON probe、OPP/IRQ/MMIO、真实 CPU/LLCC 流量、ICC 投票、
正常 QCE 请求或完整平台启动。后续原生消费需要独立实现和实际证据。

## 普通测试与固定来源

新增12个普通方法实际调用公共字节读取器，覆盖旧三种选择拒绝23、新库存、
模块格式、m/非builtin、QCE外层23、八字段和三源交叉绑定、未测资格标志、
最终保留失败及CLI范围。夹具中的证书／签名不是密码学产物，依赖声明也不是
一次真实 depmod 输出。源候选阶段尚未执行这些方法。

正常 source workflow 仅在已有 hash22 方法之后追加该文件的 normal / -O 两次
运行；原测试、8份输入、第9源编译与USB/UFS编译步骤保持。

- [固定 producer 7c0e 的 profile、声明和交付逻辑](https://github.com/cyjin-yl/TB371FC-6.12/blob/7c0e6b6d7d05cd34091dd7bc62d318d76c710866/scripts/research/build/icc_kernel_bundle.py)
- [固定 producer recipe 与 baseline 身份](https://github.com/cyjin-yl/TB371FC-6.12/blob/7c0e6b6d7d05cd34091dd7bc62d318d76c710866/scripts/research/build/icc_kernel_bundle.json)
- [原 hash22 输入合同](README-cpufreq-qce-hash-bundle.md)
- [Kconfig](https://github.com/gregkh/linux/blob/85d82e0d7c2dfd3e75d34f35b7ebbf41f45c9c4e/drivers/soc/qcom/Kconfig)
- [Kbuild](https://github.com/gregkh/linux/blob/85d82e0d7c2dfd3e75d34f35b7ebbf41f45c9c4e/drivers/soc/qcom/Makefile)
- [BWMON driver](https://github.com/gregkh/linux/blob/85d82e0d7c2dfd3e75d34f35b7ebbf41f45c9c4e/drivers/soc/qcom/icc-bwmon.c)

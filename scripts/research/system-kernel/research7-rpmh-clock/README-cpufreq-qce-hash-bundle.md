# 显式 hash22 bundle 输入验收

本入口读取已由调用方固定 manifest SHA256 的
`usb-qce-hash22-v1` 公共 bundle。它只验收本次交付的文件及其相互关联，
不会加载模块、编译内核、启动 QEMU，或执行 AF_ALG / QCE 请求。

## 入口与模式边界

`mm8013_ktz_consumer.py check-qce-hash-bundle` 要求同时给出
`--icc-kernel-bundle` 和 `--icc-bundle-sha256`。SHA256 必须来自调用方已经
核定的同次 producer / artifact，不存在默认 artifact 或自动选择新 profile。

```sh
python3 -B scripts/research/system-kernel/research7-rpmh-clock/mm8013_ktz_consumer.py \
  check-qce-hash-bundle \
  --icc-kernel-bundle "$HASH22_BUNDLE_DIR" \
  --icc-bundle-sha256 "$HASH22_MANIFEST_SHA256"
```

程序接口是
`read_cpufreq_bundle(directory, expected_sha, qce_hash_inputs=True)`。
`qce_hash_inputs` 必须为布尔值；它与 `usb_reference=True` 互斥。
这个关键字只选择输入验收，不是 guest profile。

| 入口选择 | manifest 的 module_profile | 固定模块集合 | public_files | 包含 bundle.json 的叶文件 |
| --- | --- | --- | ---: | ---: |
| 原默认入口 | 必须缺项 | 原 15 项 | 21 | 22 |
| 原 usb_reference=True | usb21-v1 | 原 15 项 + 原 6 个 USB 模块 | 27 | 28 |
| 新 qce_hash_inputs=True | usb-qce-hash22-v1 | 原 USB21 顺序 + qcrypto.ko | 28 | 29 |

原两种模式仍拒绝 hash22。原 USB 加载计划、C header、PID1、initramfs、
build / run、DT、guest 串口验收和 QEMU 两个独立 finisher 均不使用新模式。
不能把新 bundle 去掉一行或改写成 USB21 交给旧入口。未来接入原生 QCE
需要另行实现明确的模块加载、设备身份和实际请求观测。

## 实际重读的公共字节

新入口完整复用原 bundle 读取与保留门：

- manifest 必须符合外部 SHA256；直接目录、无符号链接、固定叶文件与字节预算保持；
- Image、config、证书、22 个模块以及其它公共文件均按 manifest 重读 bytes / SHA256 / mode；
- AArch64 Image 的唯一 IKCONFIG 必须逐字等于 config；同次公共证书只在 Image 出现一次；
- 每个模块保留 AArch64 relocatable ELF、vermagic、PKCS#7 trailer、
  detached signature bytes / SHA256、installed / public 同字节检查；
- 原 15 模块仍与历史 TSV 对比，不接受旧 ABI 字节；新 qcrypto 不冒认历史 TSV 成员；
- producer 的新密钥、私钥清理、22 项 modinfo / depmod 闭包声明仍是强制条件；
- 完成输入检查后再次读取整个固定叶文件集合。只有这次保留检查成功，CLI 才输出
  `input_bytes_verified=true` 与 `retained_input_bytes_verified=true`。

这些标志只描述本入口的文件读取范围。它们不证明已经关闭的旧运行 FD 的 inode，
也不修改任何 guest 或完整平台资格。

## hash-only 配置与 AF_ALG built-in 关联

新入口实际读取 config 并拒绝重复符号。显式禁用值必须来自完整的
`# CONFIG_X is not set` 行；缺项不等于 n。

固定最终配置包括 QCE=m、QCE_SHA=y、ENABLE_ALL=n、ENABLE_SHA=y、
AF_ALG hash / USER_API=y、BAM=y，以及原签名、IOMMU 和软件哈希依赖。
隐藏的 QCE SKCIPHER、AEAD、SW_MAX_LEN 必须真正缺项。USB 原配置约束
仍在这份更大的输入集合上复核，但不会生成 USB21 加载计划。

`modules.builtin` 中下列每个对象必须恰好出现一次。允许原文件中的相对路径
或带 `kernel/` 前缀的路径，两种形式同时出现仍算重复：

- crypto/crypto.ko
- crypto/crypto_algapi.ko
- crypto/crypto_hash.ko
- crypto/cryptomgr.ko
- crypto/sha1_generic.ko
- crypto/sha256_generic.ko
- crypto/hmac.ko
- crypto/af_alg.ko
- crypto/algif_hash.ko
- drivers/dma/qcom/bam_dma.ko

qcrypto 必须作为固定第 22 个已交付模块出现，不能同时在
`modules.builtin` 中出现。producer 的 `qce_hash_inputs` 中
config 值、built-in 原行与整体摘要、所选 qcrypto 行的六个字段，都必须与这些
实际输入和原公共模块行一致。

`source_driver_names` 固定为 `sha256-qce`、`hmac-sha256-qce`，
只是固定驱动源码中的名称，不是运行中的算法注册观测。

## 仍属于 producer 的证据

manifest 中 `config_dependency_sources.fixed_sources` 的 13 份新增主源身份
必须匹配固定 Linux v6.12.114 的 bytes / SHA256；本入口保存这些声明，但没有
读取 producer 当时的 assembled source，因此明确输出
`consumer_qce_config_source_reverification=false`。

`derived_baseline` 只允许 USER_API、SW_MAX_LEN 和六项 AF_ALG 可见性符号。
每项保留 presence / value，区分缺项与显式 n。SW_MAX_LEN 必须是有限的有符号
32 位十进制字符串；不假定它等于 512。USER_API 和 obsolete switch 的派生值、
五个算法 prompt 的出现及 config_delta 必须相互一致。
旧 baseline 字节不在公共 leaf 集合内，所以
`consumer_qce_baseline_reverification=false`，不能把这项一致性检查称为重做
producer 的 olddefconfig。

消费者不调用 OpenSSL 或 depmod。原语义保持：

- `producer_signature_verification=true`
- `consumer_cryptographic_reverification=false`
- `producer_dependency_closure_verification=true`
- `consumer_dependency_graph_reverification=false`

这些 producer 声明必须依赖经外部固定的同次 manifest，单独的
`qualified_bundle=true` 不是来源或密码学证明。

新入口强制 `native_probe_qualified`、`native_requests_executed`、
`self_tests_executed`、`physical_or_guest_qualification` 为 false。
固定 DISABLE_TESTS=y 也不被说成 selftest 已通过。
现 full-DT runtime 的 pins、21 / 28 门以及 `PINS_READY=False` 由其原代码控制，
本片不更改它们。

## 普通验证与后续接线

新增普通测试使用明确的文件格式夹具，签名和证书不是密码学产物。
测试实际调用读取器，覆盖显式模式、完整集合、额外模块的 ELF / trailer /
vermagic、config 与隐藏值、built-in 唯一性、producer 行交叉绑定、
baseline presence / value、额外叶文件与保留失败，以及 CLI 输出时点。
正常 source CI 追加 normal / -O 两次运行；既有输入构建和所有旧测试保留。

这些夹具不能替代实际 22 模块同次构建、签名、depmod 闭包或原生运行。
未来若出现第 23 个依赖，必须按合同失败，不能在消费者动态扩名单。

## 固定来源

- [生产输入合同及实现](https://github.com/cyjin-yl/TB371FC-6.12/blob/84f38aca613deb20d7d2abd312e7b0e997aea64c/scripts/research/build/icc_kernel_bundle.py)
- [同源 profile 配置](https://github.com/cyjin-yl/TB371FC-6.12/blob/84f38aca613deb20d7d2abd312e7b0e997aea64c/scripts/research/build/icc_kernel_bundle.json)
- [QCE Kconfig](https://github.com/gregkh/linux/blob/85d82e0d7c2dfd3e75d34f35b7ebbf41f45c9c4e/drivers/crypto/Kconfig)
- [QCE SHA 驱动](https://github.com/gregkh/linux/blob/85d82e0d7c2dfd3e75d34f35b7ebbf41f45c9c4e/drivers/crypto/qce/sha.c)
- [AF_ALG 配置](https://github.com/gregkh/linux/blob/85d82e0d7c2dfd3e75d34f35b7ebbf41f45c9c4e/crypto/Kconfig)
- [built-in 对象来源](https://github.com/gregkh/linux/blob/85d82e0d7c2dfd3e75d34f35b7ebbf41f45c9c4e/crypto/Makefile)
- [selftest 编译分支](https://github.com/gregkh/linux/blob/85d82e0d7c2dfd3e75d34f35b7ebbf41f45c9c4e/crypto/testmgr.c)

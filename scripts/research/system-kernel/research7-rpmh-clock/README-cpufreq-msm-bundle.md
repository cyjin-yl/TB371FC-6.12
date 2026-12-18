# MSM28 公共 bundle 输入验收与加载计划

本入口接收显式选择的 `usb-qce-hash-bwmon-msm28-v1` 公共 bundle，
检查调用方外部固定的 manifest SHA256、完整公开字节与 producer 声明，
再生成 MSM 根模块的依赖加载计划。它不执行计划，不加载模块，不构建输入，
不启动 QEMU，也不修改 PID1、DT 或任何硬件模型。

## 显式入口与固定库存

```sh
python3 -B scripts/research/system-kernel/research7-rpmh-clock/mm8013_ktz_consumer.py \
  check-msm-bundle \
  --icc-kernel-bundle "$MSM28_BUNDLE_DIR" \
  --icc-bundle-sha256 "$MSM28_MANIFEST_SHA256"
```

程序入口是
`read_cpufreq_bundle(directory, expected_sha, msm_inputs=True)`。
`msm_inputs` 必须是布尔值，与 `usb_reference`、
`qce_hash_inputs`、`bwmon_inputs` 三个选择互斥。不能通过库存数量自动升级，
也不能把整数0/1当作模式布尔值。

| 显式选择 | module_profile | 模块数 | public_files | 含 bundle.json 的叶文件 |
| --- | --- | ---: | ---: | ---: |
| 默认 | 必须缺项 | 15 | 21 | 22 |
| USB | usb21-v1 | 21 | 27 | 28 |
| hash22 | usb-qce-hash22-v1 | 22 | 28 | 29 |
| BWMON23 | usb-qce-hash-bwmon23-v1 | 23 | 29 | 30 |
| MSM28 | usb-qce-hash-bwmon-msm28-v1 | 28 | 34 | 35 |

MSM28 保持原23模块顺序，只在末尾依次追加：

1. `msm.ko`
2. `mdt_loader.ko`
3. `drm_exec.ko`
4. `gpu-sched.ko`
5. `drm_dp_aux_bus.ko`

这是包内库存顺序，不是实际加载顺序。模块遗漏、额外叶、错误 profile、
库存重排、额外请求模块或指向库存之外的依赖均拒绝。旧15/21/22/23入口仍拒绝
MSM28；旧 USB 与原生 QCE/BWMON 运行计划、header 和加载路径保持原门。

## 原字节检查继续生效

新入口复用现有 `read_cpufreq_bundle`，没有第二份下载器或模块加载器：

- 外部 manifest SHA256 与严格公开叶白名单；
- regular/no-follow 有界快照、mode、bytes/SHA256 与最后的全叶复读；
- 同一 AArch64 Image 的 IKCONFIG 与公开 config 逐字一致；
- 新生成公开证书在同一 Image 中恰好出现一次；
- forced SHA512 signing 配置、每个模块的 AArch64 ELF relocatable 格式、
  vermagic、PKCS#7 trailer、detached signature 字节身份；
- 公开模块与同次 installed 行的 bytes/SHA256 关联；
- 原15历史 TSV 身份与旧模块字节不能重用；
- producer 的同次模块集合、CMS、modinfo/depmod、来源身份及私钥清理声明。

以上不等于消费者重新进行了密码学验签。输出仍保留
`consumer_cryptographic_reverification=false` 和
`consumer_dependency_graph_reverification=false`。
消费者没有执行 OpenSSL、modinfo 或 depmod，公开 bundle 也不包含原
`modules.dep` 的完整内容。新计划检查的是 manifest 中经过外部 pin 绑定的
`modules[].depends` 声明，另以
`consumer_msm_declared_dependency_graph_checked=true` 区分。

## 三个子回执必须属于同一28模块产物

`qce_hash_inputs` 与 `bwmon_inputs` 的外层 profile、请求数量和完整模块
顺序必须明确为 MSM28。hash-only 配置、AF_ALG built-in、原来源声明、
qcrypto 与 icc-bwmon 行的既有检查继续执行；不得夹带自称22或23模块的子回执。

新增 `msm_inputs` 的 schema 是 `tb371fc-msm-build-inputs-v1`。消费者由
实际公开 config、modules.builtin 和所选 MSM 模块行重建预期对象，再逐项比较。

| 符号 | baseline 声明 | 实际 effective config | requested_change |
| --- | --- | --- | --- |
| CONFIG_DRM | present=true, m | 唯一显式 m | false |
| CONFIG_DRM_MSM | present=true, m | 唯一显式 m | false |
| CONFIG_DRM_MSM_MDSS | present=true, y | 唯一显式 y | false |
| CONFIG_DRM_MSM_DPU | present=true, y | 唯一显式 y | false |

四个符号不得在 config_delta 中声称变化。缺项、重复、显式 n 或其它值均拒绝。
原 baseline 文件不是公开叶；其身份固定声明为297075字节、
SHA256 `fc30ee636c97005378054176ddb2ea6aac7a2366338b50ed63684f53f28d3b30`。
消费者不会重读该私有 baseline，因此
`consumer_msm_baseline_reverification=false`。

实际 modules.builtin 不得含 `drivers/gpu/drm/msm/msm.ko` 或其
`kernel/` 前缀形式。所选模块名必须为 `msm`，installed_path 必须为
`kernel/drivers/gpu/drm/msm/msm.ko`。子回执中的八字段完整关联所选行：
filename、name、identity、installed_identity、installed_path、depends、
vermagic、signature。installed mode 可与公开副本0644不同，但须保留自己的
合法模式和相同内容身份。

effective_config 与 modules_builtin 的摘要来自本次实际读取的字节；
additional_modules 必须为上面五项的精确顺序。六个 native/physical 字段
必须为布尔 false，整数0不作为 false 接受。

## 只生成真实声明图的加载计划

`msm_module_plan(record)` 首先验证完整28模块声明图：

1. 模块名按既有 hyphen-to-underscore 规则关联固定库存。
2. 拒绝归一化后的重复依赖、库存外依赖和环，包括未被 MSM 根选中的模块。
3. 从 `msm` 根遍历声明依赖，按确定性排序生成拓扑顺序。
4. 每行的依赖必须已出现在前面，模块身份逐字来自同一 manifest 行。

返回 `tb371fc-msm-module-load-plan-v1`，含 `roots=["msm.ko"]`、
`modules`、`load_order`、`selected_module_count`、来源说明和计划的
canonical JSON SHA256。`modules` 每行只有 name、filename、identity、
depends。选择数量由当前 manifest 决定，范围1至28；历史 installed-MSM
诊断的9节点不能替代新产物的实际依赖图或加载结果。

`modules_loaded=false`、
`consumer_modinfo_or_depmod_executed=false` 和
`native_binding_qualified=false` 明确保留。此片没有生成 C header、
执行 finit_module 或增加任何 boot/run 选项。后续原生消费须独立绑定这个计划、
同次 module bytes、实际加载与 provider 观测。

## 完成与范围

CLI 只在所有公开叶第二次复读一致后，才输出
`input_bytes_verified=true` 和 `retained_input_bytes_verified=true`。
保留失败不会输出成功回执，也不会修补目录或模块。

MSM 的 native_binding_qualified、native_pm_qualified、
native_display_qualified、native_gpu_qualified、native_icc_request_observed、
physical_or_guest_qualification 始终为 false。guest_started、modules_loaded、
native_probe_qualified、native_requests_executed、self_tests_executed 也为 false。
输入可读不证明 MDSS probe、clock/reset/PM、显示、GPU、ICC 同步或平台启动；
不替代原 full-DT、CPU/L3、600秒或其它原生验收。

## 普通源测试

`test_cpufreq_msm_bundle.py` 新增13个普通方法，使用自有文件格式夹具，
实际调用同一输入读取器与最终保留门。覆盖四种旧入口隔离、28/34/35、
模块格式与五个新 leaf、缺失/额外/符号链接、错误 profile/库存顺序、
归一化重名/越界/全图环、图派生计划、四项配置与非builtin、
三个子回执及八字段交叉绑定、native false 与保留失败、CLI范围。

夹具中的证书/签名不是密码学产物，依赖图也不是新的真实 modinfo/depmod
输出。本片不修改既有 workflow；候选阶段只编写方法，没有执行它们。可在正常
源验证环境中运行：

```sh
python3 -B scripts/research/system-kernel/research7-rpmh-clock/test_cpufreq_msm_bundle.py
python3 -O -B scripts/research/system-kernel/research7-rpmh-clock/test_cpufreq_msm_bundle.py
```

- [固定 MSM28 producer 合同](https://github.com/cyjin-yl/TB371FC-6.12/blob/08137692f4ff4ac4c0f9feb2357db0c2081e8619/scripts/research/build/icc_kernel_bundle.py)
- [固定消费者父基线](https://github.com/cyjin-yl/TB371FC-6.12/blob/fbae02f1cf4a905c78fa4dfba11da29d7ede83a7/scripts/research/system-kernel/research7-rpmh-clock/mm8013_ktz_consumer.py)
- [BWMON23 输入合同](README-cpufreq-bwmon-bundle.md)
- [hash22 输入合同](README-cpufreq-qce-hash-bundle.md)

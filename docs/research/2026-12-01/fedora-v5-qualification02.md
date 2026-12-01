# Fedora v5 第二次有界校验：内容未通过，本次子进程回收已确认

日期：2026-12-01（Asia/Shanghai）。

本次重新读取现存 Fedora v5 根目录的完整规范 tar 流，在原定 1,800 秒工作时限结束时仍未读完，因此**完整内容身份仍未通过校验**。修订后的失败路径保存了终末记录，并留下本次 tar 的实际退出、等待、回收与 pidfd 关闭证据。第一次失败尝试的历史回收状态继续记为未知。

这项结果延续[上一阶段的失败与依赖记录](../2026-11-30/ktz8866-hwen-terminal-dependencies.md)，不构成新 rootfs、内核、介质或客户机启动结果。

## 实际内容结果

| 项目 | 本次观测 |
| --- | --- |
| 固定来源 | D1 内的 `/work/fedora-input-system-v5/rootfs` |
| 预期完整规范流 | 1,323,141,120 字节 |
| 截止前实际读取 | 1,139,456,000 字节，约 86.12% |
| 距预期完整长度 | 183,685,120 字节 |
| 工作预算 | 1,800 秒，未延长 |
| worker 总耗时 | 1,805.262 秒，包含失败收尾 |
| host 总耗时 | 1,828.480 秒 |
| 事件流 | 63 条完整事件，其中 59 条进度事件 |
| tar stderr | 观测到 0 字节 |
| 内容资格 | 失败，工作时限到达 |

完整流的预期 SHA-256 为：

```text
1b3f7bd2630bd4721650dd08fd63d14fd44867cc1ee5bdf7ade8a25f28207b96
```

本次记录的 SHA-256 只覆盖已经读取的前缀：

```text
9d4bfd8b5ea506801c12f908fc168146d549da57908f42bc290022ad3f06d381
```

这两项不是同一长度的内容，不能把前缀摘要当作一次完整哈希不匹配，也不能用它建立完整来源身份。本次没有后置 root、ACL 和 mount 的成功资格，亦未建立已丢失的 `2332` 前缀 ext4 镜像身份。规范 tar 流未保存为归档文件。

host 运行窗口为北京时间 11:41:14 至 12:11:42。59 条进度计数持续增加；这些计数本身不足以判断 I/O 延迟的具体原因。

## 本次失败后的实际回收

tar 的身份是固定 D1 容器内 PID 274、启动计数 54812299。工作时限到达后，worker 通过其持有的 pidfd 发送一次 SIGTERM，并实际调用 `Popen.wait(timeout=10)`，得到退出码 `-15`。原记录同时保存：

- `actually_waited_and_reaped: true`；
- `child_reaped: true`；
- `already_reaped_ECHILD: true`；
- `pidfd_closed: true`；
- `forced_cleanup: true`，未记录 SIGKILL。

工作计时器在失败收尾前已解除。此次终末记录保留了真正的工作时限错误，没有用格式化异常覆盖原始失败。

host 的 Docker/pct 客户端 PID 3712161 实际退出 1，并被等待、回收。host 随后的 TERM 操作明确记录为 `skipped-already-reaped`。host 原件没有单独的 ECHILD 字段，不能为它补写该观测。

这些证据只解决本次 tar 子进程的回收问题。第一次尝试没有原始 tar 的 wait/reap 回执，其历史状态继续保持未知；后来的进程观察不能倒推过去的回收结果。

## 如何读取原件

[原始终末文件](evidence/fedora-v5-qualification02/actual/qualification-result.json)是事件包装对象：

```text
schema: tb371fc-fedora-v5-qualification-event-v2
kind: terminal
sequence: 62
data: worker 的实际终末记录
```

worker 的内容状态在 `data.complete` 与 `data.passed` 中，二者均为 false。

[host 原件](evidence/fedora-v5-qualification02/actual/host-result.json)中的 `worker_result_validated: false` 和 `remote_state_requires_inspection: true` 也原样保留。后续[离线审查](evidence/fedora-v5-qualification02/review.json)通过读取已经捕获的终末记录确认了本次 tar 回收；它没有回写 host 原件，也没有将内容资格提升为成功。审查文件的 `review_passed` 仅说明这次离线解释完成。

## 本次失败路径的先决验证

执行前使用了两类独立证据：

1. C1 中三个自有小型 Python 子进程的失败收尾夹具，验证计时器解除和终末保存行为。它没有运行 D1 的 tar，也没有读取 Fedora 根目录。
2. D1 的有界当前进程观察。它提供该观察窗口内的状态，不提供第一次 tar 尝试的历史回收证明。

五份先决原始回执随本次结果一并保存于 [prerequisites](evidence/fedora-v5-qualification02/prerequisites)。新的 worker 与 host 源码也一并提供；实际执行的来源 SHA-256 分别以 `80520818`、`518de256` 开头，完整身份见清单。

## 可复查的文件

[证据清单](evidence/fedora-v5-qualification02/manifest.json)列出 11 件原始源码及小型回执，共 223,328 字节。文件内容按原字节保存，未重写路径、状态或纳秒整数；既有历史文件通过固定提交引用。

| 内容 | 入口 |
| --- | --- |
| 实际 worker 和 host 源码 | [source](evidence/fedora-v5-qualification02/source) |
| host 终末 | [host-result.json](evidence/fedora-v5-qualification02/actual/host-result.json) |
| worker 终末事件 | [qualification-result.json](evidence/fedora-v5-qualification02/actual/qualification-result.json) |
| 完整事件流 | [v5-canonical-qualification.jsonl](evidence/fedora-v5-qualification02/actual/v5-canonical-qualification.jsonl) |
| 原件解释与回收结论 | [review.json](evidence/fedora-v5-qualification02/review.json) |

后续介质构建仍需成功的完整来源资格。新 SSD 的工具、源码及内核构建使用各自的新实例与实际回执；这次未通过的 Fedora 校验不替代那些资格。

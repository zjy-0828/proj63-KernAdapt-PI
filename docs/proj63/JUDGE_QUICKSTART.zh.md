# KernAdapt-PI 评审速查

[项目首页](../../README.md) · [作品文档](设计开发报告.md) · [技术参考](../KernAdapt-PI-技术报告.md) · [演示视频与答辩稿](../演示/README.md) · [资料索引](../README.md)

**默认参赛版为 Q。** 先用 [`make review`](#在参赛版中离线复核)核对已有记录。实机构建与功能回归从[干净检出启动 Q](#从干净源码构建和启动-q)，统一使用 [q-replay](../../tests/proj63/q-replay/run.sh)。调度策略和扩展配置均需显式选择。

## 多读者如何继承和撤销优先级

**八名读者持锁、两名写者等待时，默认 Q 有 1/8 人同时继承，GROUP 为 8/8。** GROUP 另在 1、2、4、8、16、32、64 名登记读者下逐档验证，最大实测 [**64/64**](../../evidence/proj63/2026-12-26-stage4/README.md#七档读者同时继承与双向撤销)。人数对应持锁任务的有效优先级，不能据此推算 CPU 并行度。

| 评审核对点 | 实现与观测 |
| --- | --- |
| Q 的槽位都已占用时 | [双槽](../../tests/proj63/stage3/review/review.patch#L4623-L4660)登记提权对象。第三名已获读锁的读者即使没有槽位，也计入实际读计数。写者[依次访问登记槽](../../tests/proj63/stage3/review/review.patch#L5023-L5051)，并等待所有读者退出。 |
| GROUP 如何让多人继承 | 同一把锁先汇总写者需求。每次持读使用独立的 [`ka_reader`](../../kernel/patches/stage4-scoped/0002-completion-group.patch#L32-L37) 令牌。[`ka_refresh`](../../kernel/patches/stage4-scoped/0002-completion-group.patch#L227-L233) 遍历活动读者，[`ka_set_source`](../../kernel/patches/stage4-scoped/0001-priority-index.patch#L85-L125) 更新各自的来源，与原生 PI 共同决定有效优先级。 |
| 两名写者按不同顺序取消会怎样 | [`ka_bridge` 与 `ka_reconcile`](../../kernel/patches/stage4-scoped/0002-completion-group.patch#L239-L281) 按剩余需求更新。内核优先级数值越小越高。读者从 120 依次提升到 98、49。先撤高优先级写者则回到 **98**，先撤低优先级写者则保留 **49**。两人均撤销后恢复 **120**。 |

在仓库根目录运行 `python3 -IB evidence/proj63/2026-12-26-stage4/verify.py`。对照[测试顺序](../../tests/proj63/stage4-scoped/coverage.c#L179-L226)及[串口字段](../../evidence/proj63/2026-12-26-stage4/README.md#七档读者同时继承与双向撤销)，应看到 `10 traces, 700 snapshots` 和 `Maximum coverage: 64/64`。

**为什么默认保留 Q**　Q 提供跨锁传递和写者预约。GROUP 扩大了继承范围，但短临界区等待和间歇写入仍有代价。两批增强性能测量均未全部满足 5% 重复性要求，正式性能验收保持 **HOLD**，目前不能认定收益稳定。继承、撤销和准入各用独立的功能记录验证。[性能与代价](第四阶段专项研发报告.md#同批比较才能观察代价)

## 先选择要核对的版本

| 层次 | 代码与启用顺序 | 判定范围 |
| --- | --- | --- |
| 正式 Q | 原版 Linux 6.18 → [review.patch](../../tests/proj63/stage3/review/review.patch) → [first4.patch](../../kernel/patches/stage3/first4.patch)。五个 PI 开关依赖见 [Kconfig](../../tests/proj63/stage3/review/review.patch#L637)。 | 默认双槽依次传递与写者预约。原生 `rwlock_t` 保持原语义。 |
| 可选 RC1 | Q 后按[清单](../../kernel/patches/stage4-scoped/series.sha256)应用 0001–0005。按需显式打开 `CONFIG_PROJ63_GROUP_PI` 或 `CONFIG_PROJ63_SPIN_PI`，调用相应接口。 | [原始验收 HOLD](stage4-hold.md)。KCSAN 有告警，正式计时因亲和性变化中止。另 6 次探索性启动通过时延 12/21、吞吐 5/15。 |
| 独立增强 | RC1 后追加 [0006、0007](../../kernel/patches/stage4-enhanced/README.md)。[两项 Linux 修正](../../kernel/patches/stage4-upstream/README.md)分开选用。 | [两批增强性能验收](第四阶段专项研发报告.md)时延分别通过 12/21、8/21，吞吐 8/15、5/15，均为 HOLD。非严格 KCSAN 36/36 仅限另加两项修正的配置。 |
| SOLO 快路径 | 在启用公平准入的 GROUP 上按需追加 [0008](../../kernel/patches/stage5-solo/README.md)。`CONFIG_PROJ63_GROUP_SOLO` 依赖 GROUP PI 和 64 位，默认关闭。 | [56 次四组对照](第五阶段专项研发报告.md)含 8 次预检、12 个正式区组。四组共同通过 5% 重复性的等待项 0/7、吞吐项 0/5，**HOLD**。快路径压力测试暂缓。 |

**对照字母仅在本批有效。** N 代表原生锁，F 为早期基础实现，L 在该实现上启用辅助服务，R 是首次预约前的双槽对照。Q-OFF 叠加七份可选补丁但关闭扩展。调度 A/B/C、首轮公平性增强 B、末轮派发 A/B 的含义各自独立。

**功能与性能分别判定。** [本轮 66 次客体启动](../../evidence/proj63/2026-12-27-q/README.md)包括 28 次 N/Q 主测、6 次功能启动和 32 次隔离诊断。功能启动含发布 1 次、调试 1 次、UDF 两批共 4 次，均通过。隔离诊断含辅助服务 4 次、追加派发 4 次、GROUP 24 次。主测性能与稳定性均为 HOLD。旧六项成绩只对应 F/L。

**关闭增强的一致性**　当前 Linux 6.18 x86-64 发布构建中，Q-OFF 与 Q 的 686 项生效配置、8 种关键结构大小及 5 个可执行节的内容和地址一致。整份镜像仍有差异。历史调试构建 43 条行为记录一致。32 次串行补测中 26 次在线通过，等待与吞吐双方共同过筛分别为 1/7 与 4/5。[设计报告附录](KernAdapt-PI-设计开发文档.pdf#page=53) · [补测复核](../../evidence/proj63/2026-12-26-stage4/supplement/README.md)

**逐读者复核**　原 GROUP 中末位写者在 384 窗均获锁，仍有 84 窗至少一名读者未获锁。另测增强候选时，读者零服务由 204/1,236 变为 0/1,236。[两批同镜像 Q 接口](../../evidence/proj63/2026-12-26-stage4/supplement/results/公平性对照.csv#L2-L7)各为 0/1,236。[专项报告](第四阶段专项研发报告.md) · [PDF](KernAdapt-PI-第四阶段专项研发报告.pdf) · [独立补丁](../../kernel/patches/stage4-enhanced/README.md) · [复算说明](../../evidence/proj63/2026-12-26-stage4/README.md)

## 在参赛版中离线复核

在 Linux 文件系统中检出或解压参赛版，保留符号链接、执行权限和原始换行。Windows 检出请先看 [TAR 导出与 WSL 解包](../精简版复核.md#windows-与-wsl)。准备 Python 3.10 或更高版本、Git、GNU Make 和 GNU coreutils，在仓库根目录运行以下命令。

```bash
make review
```

也可运行 `python3 -IB scripts/check_compact.py`。成功时末行以 `Compact review passed.` 开头。该检查使用仓库内的记录复算时延、重建结果表并检查判定程序，不启动新内核。可选扩展的启动测试需按[独立构建步骤](stage4-scoped.md#复现)执行。

单独核对新主测、历史六项和可选扩展时，在仓库根目录分别执行以下命令。第一项按预定场景复算，保留全部未通过项。本轮 66 次启动在仓内发布脱敏测量值和摘要，完整串口、宿主守护轨迹及构建对象保存在实验工作区。最后一项独立复算[快路径四组数据](../../evidence/proj63/2026-12-27-stage5/README.md)，与前述 66 次启动分批统计。

```bash
python3 -IB evidence/proj63/2026-12-27-q/verify.py
python3 -IB tests/proj63/latency16/review/from_git.py
python3 -IB evidence/proj63/2026-12-26-stage4/verify.py
python3 -IB evidence/proj63/2026-12-27-stage5/verify.py
```

## 从干净源码构建和启动 Q

[准备 Ubuntu 工具链、Linux 6.18 原包、QEMU 和 SeaBIOS](../环境配置与复现.md#参赛版-q-的独立复现)。以下命令须在 Linux 文件系统中干净的 Git 工作树根目录执行。TAR 解包目录可运行 `make review`。功能启动另需 x86-64 KVM、可用逻辑 CPU 0、2、4、6、8、10、12，以及仓外无空格或逗号的空目录。

**默认路径，现场生成只读 UDF 介质。** 预检通过后，[启动器](../../tests/proj63/q-replay/run.sh)依次构建并启动无计时夹具的发布内核、调试回归内核、无探针挂载内核。无需团队私有镜像。

```bash
bash tests/proj63/q-replay/run.sh --check &&
work=$(mktemp -d "$HOME/q-replay.XXXXXXXX") &&
bash tests/proj63/q-replay/run.sh "$work" &&
(cd "$work" && test -s accepted && sha256sum --strict -c artifacts.sha256)
```

**可选路径，复核历史介质。** 仅在持有原件时执行。将 `UDF_IMAGE` 设为原件的实际路径，再使用新的空目录。此路径不调用 genisoimage。

```bash
test -f "$UDF_IMAGE" &&
bash tests/proj63/q-replay/run.sh --check "$UDF_IMAGE" &&
work=$(mktemp -d "$HOME/q-replay.XXXXXXXX") &&
bash tests/proj63/q-replay/run.sh "$work" "$UDF_IMAGE" &&
(cd "$work" && test -s accepted && sha256sum --strict -c artifacts.sha256)
```

**预期结果。** 调试 30 条 CENSUS。UDF 完成 32 次重挂载、496 项观察、非法参数 EINVAL 及 2 次卸载。出现 `Q functional replay passed` 后，应有 10 项摘要核对成功。两条路径都检查 256 个文件和 256 个目录，按布局与挂载行为验证。新介质时间戳可变，原件 SHA256 须为 `537e737b1f5c1876d3c385a5044228834c48f0debbb6674515e752ce8641573c`。失败时保留该次日志，核对预检输出、宿主互斥锁和构建目录。两条路径均不采集性能数据。

**源码与回退。** [Q 原说明](../../kernel/patches/stage3/Q.md#核对并准备源码)仅用于核对补丁顺序、源码准备和回退。其旧挂载示例依赖实验目录布局，干净检出直接调用 `qplain.sh` 会找不到 `boot`。现行[适配器](../../tests/proj63/q-replay/udf.py)只在仓外副本中补入实际的 `tests/proj63/latency16` 导入目录，并绑定所选介质的摘要。历史脚本与锁代码不变。

## 先核对当前锁层

| 赛题要求或扩展目标 | 团队实现 | 版本与开关 | 验证结果 | 源码与证据 |
| --- | --- | --- | --- | --- |
| 跨锁传递与撤销 | 互换内外锁，撤销后按剩余依赖恢复 | Q · MUTEX_PI、RWSEM_PI | 19 → 59 → 89，联合 153,063 轮 | [cross](../../tests/proj63/stage3/joint.c#L139) · [联合验收](stage3/final.md#功能与工程复核) |
| 共享读者 | 登记与读计数分离 | Q · RWSEM_READER_PI、RWLOCK_READER_PI | [双槽](../../tests/proj63/stage3/review/review.patch#L429)逐个继承，未登记者仍阻挡写者 | [proj63_drain_readers](../../tests/proj63/stage3/review/review.patch#L5023) · [交错验证](stage3/validation.md) |
| 线程态读写锁 | UDF 凭据锁迁移 | Q · UDF_CRED_RWLOCK 与 RWLOCK_PI | 两种后端各 20 次，另有新介质回归 | [s_cred_lock](../../tests/proj63/stage3/review/review.patch#L35) · [历史记录](../../evidence/proj63/2026-12-20-final/udf.json) |
| 持续写入下的进展 | 首次写者预约，4 ms 触发期限 | R → Q | 末位写者整窗未获锁 39/128 → 0/128 | [first4](../../kernel/patches/stage3/first4.patch#L8-L22) · [逐窗值](../data/q-windows.csv) |
| 调度协同 | LockCoop 核验同锁，LockBoost 加片，LockNest 选核 | 独立 sched_ext | [八组消融](kernadapt-cooperation/README.md)，跟踪交接至首次运行 | [登记](../../src/lockcoop/src/sched_ext/scx_lockcoop.bpf.c#L2211) · [加片](../../src/lockcoop/src/sched_ext/scx_lockcoop.bpf.c#L3937) · [选核](../../src/lockcoop/src/sched_ext/scx_lockcoop.bpf.c#L3985) |
| 自适应控制 | 依负载选择策略，按代价回退 | 连续控制 C 对默认 PI（A） | FIFO 写等待 P99 下降 44.35% | [decision](../../src/agent/lock_batch.py#L167) · [分组结果](kernadapt-cooperation/continuous-tables.md) |
| 多读者同时继承 | 遍历登记集合，逐来源撤销 | RC1 / 增强 · GROUP_PI | 八人对照 1/8 与 8/8，七档最大 [64/64](#多读者如何继承和撤销优先级) | [ka_refresh](../../kernel/patches/stage4-scoped/0002-completion-group.patch#L227) · [实测](stage4-hold.md#已验证的范围) |
| 读者公平准入 | 无竞争直接登记，竞争时先过共享门再登记 | 0006 · GROUP_PI | 分批读者零服务 204/1,236 → 0/1,236 | [ka_publish](../../kernel/patches/stage4-enhanced/0006-group-admission.patch#L129) · [复算](../../evidence/proj63/2026-12-26-stage4/README.md) |
| 非睡眠交接 | 以成功授予计越队次数 | 0007 · SPIN_PI | 256/256 轮，第 17 次授予队首 | [ka_turn](../../kernel/patches/stage4-scoped/0004-task-spin.patch#L131) · [越队限制](../../kernel/patches/stage4-enhanced/0007-spin-bypass.patch#L38) · [验证](第四阶段专项研发报告.md) |
| 双读者性能 | 按请求比较读者工作区间 | N 对 Q，另列隔离诊断 | 场景 20 配对慢 89.59%，复测 HOLD | [派发条件](../../tests/proj63/stage3/review/review.patch#L4954) · [本轮数据](../../evidence/proj63/2026-12-27-q/README.md) |

表中开关省略 `CONFIG_PROJ63_`。五项 PI 开关受依赖约束，12 种可达组合分别覆盖 4 种调试状态，[48/48 项通过](../../evidence/proj63/2026-12-20-final/matrix.json)。SPIN 仅限非 PREEMPT_RT 下开中断、可抢占的任务上下文。禁止持锁睡眠、嵌套及 IRQ、BH、NMI 调用。授予次数不代表等待时间上界，零服务改善只针对所测样本。

## 在 UDF 中核对线程态读写锁

[`CONFIG_PROJ63_UDF_CRED_RWLOCK`](../../tests/proj63/stage3/review/review.patch#L18-L26) 默认关闭。挂载构建显式打开它以迁移 `s_cred_lock`，并启用 `CONFIG_PROJ63_RWLOCK_PI` 选择可睡眠后端。未迁移的原生 `rwlock_t` 和 IRQ 路径保留原语义。

[作品文档第 6.2 节](设计开发报告.md#62-udf-凭据锁的迁移与挂载验证)记录了 UDF 载入 inode 和重挂载时如何共用 `s_cred_lock`。先看[整把锁的迁移补丁](../../tests/proj63/stage3/udf.patch)，再核对[启动摘要](../../evidence/proj63/2026-12-20-final/udf.json)中的 `counts` 和 `strict_20_each`。自旋与双槽后端（`spin` 和 `reader`）各有 20 次冷启动，`strict_20_each` 为 `true`。

在[写者等两名读者](stage3/udf.md#竞争判据)的双槽用例中，第一名读者退出后，第二名读者仍持有读权。写者必须等到第二名读者也退出才能进入。另见[无探针文件系统检查](stage3/final.md#功能与工程复核)。离线命令校验已保存的摘要，逐次重放还需原始串口日志。

## 再按取消后的等待关系读记录

**高优先级线程 H 取消请求后，末端持锁者为什么先恢复到 59？** 在早期跨锁用例中，L1 持有互斥锁 A，同时等待 L2 释放读写信号量 B。H 等待 A 时，L2 经 L1 继承了 H 的优先级 19。H 取消后，L1 仍等 B，L2 因此保留 59。直到 B 交给 L1，L2 才恢复到基础值 89。Linux 内核的优先级数值越小，优先级越高。

| 用例 | 复核要点 |
| --- | --- |
| [早期 Mixed 11 快照](../../evidence/log/mixed/docker-11/container-boot/snapshots.csv) | 查看 `chain`、`cancelled`、`transfer` 三行的 L2 有效值。正常传递验证了两种锁顺序，信号取消仅测互斥锁在外的方向。 |
| [Q 联合测试](../../tests/proj63/stage3/joint.c) | 互斥锁与读写信号量写锁互换内外顺序后，两条取消链均记录到 19 → 59 → 89。 |
| [双互斥锁协同 K4](kernadapt-cooperation/qualification.md) | 另一组实验中，H 取消后 X 和 L 都从 19 恢复到 120，X 仍要等待 L 释放 A。恢复普通优先级后，锁依赖仍然存在。 |

对照 [K4 第 0 轮串口截图](../../evidence/proj63/2026-12-18-kernadapt-cooperation/screens/trace.png)，L 的可用时间片增加 1.8 ms。X 被派往 vCPU 1 后，仍要等后台任务 M 完成才首次运行。选核、首次运行和获锁是三个不同的时刻。

## 对齐基线和代价

**默认 Q 与原生 N 的新对照**　事前固定 1、2、3、11、12、18 和双读者场景 20，先预检 4 次，再串行完成 12 对正反序冷启动，每对均测全部七项。前六项等待 P99 的配对降幅中位数依次为 70.58%、50.71%、53.97%、71.35%、43.60%、49.53%，各有 12/12 对缩短。场景 20 的 Q 为 8.402 ms，N 为 4.396 ms，12/12 对变慢。配对增幅中位数为 89.59%，不能用两列中位数相除代替。

无竞争吞吐的配对中位变化以 N 为基线，依次为 mutex +0.71%、rwsem 写 −65.25%、读 −34.94%、线程态 rwlock 写 −54.73%、读 −55.05%。后四项均为 12/12 对下降，仅描述该批观察。预检双方同时满足 5% 的等待项为 0/7，吞吐为 2/5。宿主守护 27/28、全项计时 25/28、同时满足 24/28。第 7 次守护失败和第 5、13、19 次计时异常均保留。WSL 只验证逻辑核绑定。**本批性能 HOLD**，见[设计报告第 11.9 节](设计开发报告.md#119-默认-q-与原生锁的独立复测)和 [PDF 附录 C](KernAdapt-PI-设计开发文档.pdf#page=57)。

**历史成绩的基线**　以下六项从[早期完整实验](../../evidence/proj63/2026-12-16-latency/README.md)完成后的数据中选取。历史三类锁 N 对 F 的 [174 个 P99 条目](../../evidence/proj63/2026-12-16-latency/acceptance/effects.csv)中有 42 个通过计时检查，27 个变短、15 个变长。场景 20 中 F 比原生慢 95.91%，L 仍慢 5.28%。连续控制与写者预约另有各自的对照。

| 实验与对照 | 主要结果 | 同时核对的代价 |
| --- | --- | --- |
| [六项原生锁对照](../原生锁时延原表.md) · 原生 N 对 F 或 L | 关闭 `sched_ext`。前五项用 F，末项用 L。六个场景各 12 对冷启动，等待 P99 均缩短，配对降幅中位数为 41.87% 至 71.49%。 | 读写混合场景中，L 启用了辅助服务但实际派工为零。写者等待 P99 降低 41.87%，所有任务完成时间 P99 上升 13.83%。 |
| [连续控制](kernadapt-cooperation/continuous-tables.md) · 默认 PI（A）、固定增强（B）、自适应（C） | FIFO 干扰下，C 的写者等待 P99 比 A 低 44.35%，比 B 高 0.43%。B 和 C 都使用了专用辅助服务。 | 长读段中，后台任务 M1 的完成时间 P50 比 A 增加 142.04%。12 组均在下一次启动回退，本次延迟仍计入结果。 |
| [写者预约](../../evidence/proj63/2026-12-20-final/Q.md) · 同期双槽对照 R 与 Q | 低优先级写者一次也未获锁的窗口从 R 的 39/128 减至 Q 的 0/128。 | Q 有 107 个窗口在截止时仍有请求未完成，随后全部完成。4 ms 为预约触发期限，实测最长完整等待为 7.524 ms。 |

时延变化先在每个区组内按对应基线计算，再取各组变化率的中位数。[Q 的逐窗口数据](../data/q-windows.csv)中，同一次启动可产生多个窗口。128 个窗口不能当作 128 次独立启动。核查原始 Q 专项包另需[团队保存的原件](../复核入口与证据范围.md#q-专项的逐窗复核)。

## 鲲鹏 ARM64 补充验证

在鲲鹏 ECS 上原生编译 Linux 6.18，通过 QEMU TCG 启动 ARM64 客体。对照[补充视频 06:24 与 07:18](../演示/README.md#鲲鹏-arm64-补充片)，观察 X 释放 A、仍持有 B 的时刻。[录制串口](../../evidence/proj63/arm64-kunpeng/recording/1-chaincheck.serial)中，仍有线程等待 B 时保留 44（`case=0`），两名等待者均撤销时恢复到 79（`case=1`）。

```bash
python3 -IB evidence/proj63/arm64-kunpeng/verify.py --all
```

[正式、复跑、录制三批](../../evidence/proj63/arm64-kunpeng/README.md)各有 6 次启动通过。视频 09:00 的反例只修改临时副本。判定程序应检出 `FAIL handoff`，复核脚本确认拒绝该副本后返回 0。此处验证跨架构功能，第四阶段扩展仍待 ARM64 实机验证。

## 向下追溯

下列命令均从对应工程根目录执行。按[恢复指南](../精简版复核.md)另建历史工程后，建议再留 2 GiB 临时空间。实验室另存的镜像与原始运行目录不在 Git 中。第四阶段材料请在参赛版复核。

| 材料 | 命令 | 用途 |
| --- | --- | --- |
| 参赛版 | `python3 -IB scripts/review_release.py` | 核对配置、预约窗口、控制决策与四项代价。正值表示数值增加。 |
| 参赛版 | `python3 -IB tests/proj63/latency16/review/from_git.py` | 复算六项原生锁等待 P99。正的降幅表示等待缩短。 |
| 参赛版 | `python3 -IB kernel/patches/stage3/prepare.py --input review` | 仅检查 R 基础补丁。[构建和启动 Q](#从干净源码构建和启动-q)会继续应用 `first4.patch`。 |
| 参赛版 | `python3 -IB evidence/proj63/2026-12-26-stage4/verify.py` | 从归档核对七档继承与撤销、逐读者服务、SPIN 授予、KCSAN 和补测。 |
| 完整工程 | `make verify-proj63` | 复核锁层、六项时延和八组协同消融。 |
| 完整工程 | `python3 -B tests/proj63/kernadapt-cooperation/show.py trace` | 查看 K4 第 0 轮调度事件。 |
| 完整工程 | `make verify-control-continuous` | 回放 98 个区组，含 14 个预检区组和 84 个正式区组，复核计时、决策、配对与回退。 |

- **实验范围**　[六核调度协同](kernadapt-cooperation/README.md) · [分段实验](kernadapt-cooperation/holdout.md) · [连续控制](kernadapt-cooperation/continuous.md) · [计时与负载限制](../已知问题与适用范围.md)
- **复核与构建**　[输入范围](../复核入口与证据范围.md) · [配对与后台代价](../测试与验收说明.md#审查配对与后台代价) · [构建环境](../环境配置与复现.md)
- **发布附件**　[x86-64 正式版 v1.0.0](https://github.com/zjy-0828/proj63-KernAdapt-PI/releases/tag/proj63-v1.0.0) · [鲲鹏专项](https://github.com/zjy-0828/proj63-KernAdapt-PI/releases/tag/proj63-arm64-20261223) · [鲲鹏独立复核包](https://github.com/zjy-0828/proj63-KernAdapt-PI/releases/download/proj63-arm64-20261223/KernAdapt-PI-ARM64-review.zip)
- **成果归属**　[团队职责与 AI 使用](../AI辅助开发说明.md) · [来源与许可](../ATTRIBUTION-PROJ63.md) · [独立自测试投稿](../社区投稿.md)

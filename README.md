<p align="center">
  <img src="docs/img/design/kernadapt-pi.png" width="456" alt="KernAdapt-PI 队徽">
</p>

# Linux 锁优先级传递与自适应调度协同

[![代码按组件分别采用 GPL、LGPL 或 MIT](https://img.shields.io/badge/Code-GPL%20%2F%20LGPL%20%2F%20MIT-2474a6)](LICENSE)
[![KernAdapt 原作中适用 MIT 的文档](https://img.shields.io/badge/KernAdapt%20docs-MIT-65758b)](docs/LICENSE)
[![Linux 6.18](https://img.shields.io/badge/Linux-6.18-2563eb)](docs/proj63/JUDGE_QUICKSTART.zh.md#从干净源码构建和启动-q)
[![PI 配置验证 48/48](https://img.shields.io/badge/PI%20configs-48%2F48-16845b)](evidence/proj63/2026-12-20-final/matrix.json)

2026 年全国大学生计算机系统能力大赛 · 操作系统设计赛 · 西北区域赛

**所选赛题**　[proj63—Linux锁优先级传递](evidence/proj63/2026-12-06-route-review/official/live-topic.json)<br>
**参赛学校**　新疆大学<br>
**参赛队伍**　`-xju-`<br>
**团队成员**　周璟逸、李睿林、程杨旭辉

**默认参赛版为 Q。** 在非 PREEMPT_RT 的 Linux 6.18 上，内核宏分别控制 `mutex`、`rwsem` 和线程态 `rwlock` 的优先级继承。Q 沿跨锁等待链提权，取消或交接时按剩余依赖恢复优先级，并为持续竞争的写者提供预约。

[评审速查](docs/proj63/JUDGE_QUICKSTART.zh.md)　·　[构建与启动](docs/proj63/JUDGE_QUICKSTART.zh.md#从干净源码构建和启动-q)　·　[离线复核](#快速复核)　·　[Q 与原生锁对照](evidence/proj63/2026-12-27-q/README.md)

**线程态 rwlock**　[UDF 凭据锁](tests/proj63/stage3/review/review.patch#L18-L26)通过默认关闭的 `CONFIG_PROJ63_UDF_CRED_RWLOCK` 显式迁移。Q 的挂载测试启用可睡眠后端，未迁移的 `rwlock_t` 和中断路径保留原生语义。

**[团队原创贡献](docs/原作与本届增量说明.md)**　团队自主研发的专用机制包括双槽读者登记、写者预约、LockCoop 同锁核验、LockBoost 时间片调整、LockNest 交接选核和按负载回退的控制面。

## 作品展示

| 作品材料 | 内容 | 直接访问 |
| :--- | :--- | :--- |
| **设计开发报告** | 三类锁、调度协同与实验分析 | [在线阅读](docs/proj63/设计开发报告.md) · [PDF · 59 页](docs/proj63/KernAdapt-PI-设计开发文档.pdf) |
| **第四阶段专项报告** | 多读者优先级继承与公平性增强 | [在线阅读](docs/proj63/第四阶段专项研发报告.md) · [PDF](docs/proj63/KernAdapt-PI-第四阶段专项研发报告.pdf) |
| **答辩 PPT** | **25 页** · 项目架构、核心创新与成果 | [下载 PPTX](docs/演示/KernAdapt-PI-答辩PPT.pptx) |
| **主演示视频** | **15:16** · 源码演示、跨锁撤销与六项时延复算 | [观看主片](https://pan.baidu.com/s/1snOy2eGerAhRmFxEjxtOtw?pwd=8z27) |
| **鲲鹏补充视频** | **10:44** · ARM64 适配、独立启动与反例验证 | [观看补充片](https://pan.baidu.com/s/1QEL0N7uBOPuEMbmi6RaCAg?pwd=wywq) |

## 实现内容

| 功能模块 | 实现与验证结果 | 验证状态 |
| :--- | :--- | :---: |
| **[三类锁与宏开关](docs/proj63/stage3/final.md#功能与工程复核)** | 三类锁的 PI 开关覆盖 **12 种组合 × 4 种调试配置**。 | ✅ [**48/48**](evidence/proj63/2026-12-20-final/matrix.json) |
| **[跨锁传递与撤销](#跨锁传递与撤销)** | 交换 `mutex` 与 `rwsem` 的嵌套顺序，链尾优先级均按 **19 → 59 → 89** 恢复。 | ✅ 双向验证 |
| **[UDF 挂载验证](docs/proj63/设计开发报告.md#62-udf-凭据锁的迁移与挂载验证)** | `s_cred_lock` 分别使用自旋和可睡眠双槽后端，各通过 **20 次冷启动**。 | ✅ 两种后端均通过 |
| **[默认 Q 对照](docs/proj63/设计开发报告.md#119-默认-q-与原生锁的独立复测)** | 事前固定七项等待，六项缩短，双读者场景 20 延长 **89.59%**。 | **复测 HOLD** |
| **[历史时延](#与-linux-原生锁的时延对比)** | 早期 F、L 对照原生 N，选列六项等待 P99 配对降幅中位数为 **41.87%～71.49%**。 | ✅ 计时 **6/6** |
| **[自适应调度](docs/proj63/设计开发报告.md#103-fifo-干扰下的收益与长读段回退)** | FIFO 干扰下，自适应策略 C 相对默认 PI（A）的写者等待 P99 降低 **44.35%**。 | ✅ 计时复核 |
| **[写者预约](docs/proj63/设计开发报告.md#07-写者预约与公平性)** | 低优先级写者整窗未获锁的比例从对照组 R 的 **39/128** 降至预约组 Q 的 **0/128**。 | ✅ 逐窗核对 |
| **[鲲鹏 ARM64](#跨架构验证)** | 验证三类锁和双锁链撤销，三批测试各 **6/6** 通过。 | ✅ 功能验证 |
| **[社区补丁](#社区贡献)** | 独立的 futex 竞争自测试已提交 Linux 社区，**Patchwork 已公开归档**。 | ✅ 投稿核验 |

[第四阶段增强](docs/proj63/第四阶段专项研发报告.md)默认关闭。本次发布构建关闭增强后，**5/5 个可执行节**与 Q 同址同内容。原 RC1 与增强 GROUP 均实现八读者同时继承 **8/8**。分批压力测试中，读者零服务记录从 **204/1,236 降至 0/1,236**。正式性能验收 **HOLD**，默认保留 Q。[数据复核](evidence/proj63/2026-12-26-stage4/README.md)

## 总体架构与核心创新

![内核维护锁依赖，LockCoop 协调持锁与交接，宿主机根据本批结果选择下一批策略](docs/img/design/fig-3-2.png)

**共享读锁**　默认路径最多登记两名读者，写者逐个向他们传递优先级。未登记的读者仍计入读计数，所有读者退出后写者才能获锁。

**调度协同**　高优先级请求撤销后，普通线程之间的阻塞关系可能仍然存在。LockCoop 核验这条依赖后，LockBoost 可为普通持锁者追加时间片额度，LockNest 可为接锁者选核。[详细架构](docs/proj63/设计开发报告.md#32-内核锁调度器与宿主机)

### 跨锁传递与撤销

L1 持有互斥锁 A，等待 L2 释放读写信号量 B 的写锁。H 请求 A 时，优先级沿 **H → L1 → L2** 传递。数值越小，优先级越高。

![H 请求 A 时 L2 继承 19，H 取消后保留 59，交出 B 后恢复 89](docs/img/design/fig-3-1.gif)

**H 取消等待后**，L1 仍在等 B，L2 的优先级从 **19** 回到 **59**。L2 交出 B 后才恢复到 **89**。[串口记录](evidence/log/mixed/docker-11/container-boot/01-11.serial.txt#L249-L259) · [双向用例](tests/proj63/stage3/joint.c)

## 性能表现

### 与 Linux 原生锁的时延对比

下表从[早期实验完整结果](evidence/proj63/2026-12-16-latency/README.md)中事后选取。关闭 `sched_ext`，前五项比较 F 与原生 N，末项比较启用辅助服务的 L 与 N。

| 锁类型 | 竞争场景 | Linux 6.18 P99（µs） | KernAdapt-PI P99（µs） | 配对降幅中位数 |
|---|---|---:|---:|---:|
| mutex | [经典优先级反转](evidence/proj63/2026-12-16-latency/acceptance/case-1.png) | 14,677.31 | 4,287.57 | **70.68%** |
| mutex | [多等待者竞争](evidence/proj63/2026-12-16-latency/acceptance/case-2.png) | 8,272.94 | 4,181.07 | **49.54%** |
| mutex | [双锁链式传递，持锁者受干扰](evidence/proj63/2026-12-16-latency/acceptance/case-3.png) | 6,669.21 | 3,306.94 | **50.43%** |
| rwsem | [写者等待另一名受干扰的写者](evidence/proj63/2026-12-16-latency/acceptance/case-11.png) | 14,666.53 | 4,211.04 | **71.49%** |
| rwsem | [写者等待两名各自受干扰的读者](evidence/proj63/2026-12-16-latency/acceptance/case-12.png) | 14,700.49 | 8,315.53 | **43.72%** |
| 线程态 rwlock | [读写混合竞争，启用辅助服务](evidence/proj63/2026-12-16-latency/acceptance/case-18.png) | 3,172.04 | 1,841.32 | **41.87%** |

每项 **12 对冷启动**均有改善。两列时延分别取 12 次启动的中位数，降幅按配对计算后取中位数。[实验条件与性能权衡](docs/proj63/设计开发报告.md#11-三类锁与-linux-原生锁的时延对照)

**[默认 Q 独立复测](evidence/proj63/2026-12-27-q/README.md) · HOLD**　同一批 12 对冷启动覆盖预设七项。六项等待 P99 均为 12/12 对缩短，场景 20 均变慢，配对增幅中位数 **89.59%**。双方同时通过 5% 重复性预检的等待项为 0/7、吞吐项为 2/5。[无竞争吞吐明细](docs/proj63/设计开发报告.md#119-默认-q-与原生锁的独立复测)中，四项读写吞吐均为 12/12 对下降。

### 调度协同与写者公平性

- **自适应调度**　独立的 [FIFO 干扰实验](docs/proj63/kernadapt-cooperation/continuous-tables.md)以**默认 PI** 为基线。写者等待 P99 为 7.987 ms，自适应策略降至 **4.462 ms**，固定增强为 4.439 ms。降幅取 12 组配对结果的中位数。
- **写者预约**　[专项压力实验](docs/proj63/设计开发报告.md#07-写者预约与公平性)中，启用预约后，低优先级写者每个窗口都至少获锁一次。**4 ms** 触发预约老化，实测最长完整等待为 **7.524 ms**。

## 跨架构验证

在**华为云鲲鹏 ECS** 上原生编译 Linux 6.18，用 QEMU TCG 启动六核 ARM64 客体。在[双锁撤销验证](evidence/proj63/arm64-kunpeng/README.md)中，最高优先级请求取消后，持锁者仍继承 **44**。两名等待者都退出后，持锁者恢复为 **79**。本项验证功能，性能数据来自 x86-64。

## 快速复核

在 Linux 文件系统中检出仓库（支持 WSL），准备 Python 3.10+、Git、GNU Make 和 GNU coreutils。在仓库根目录执行以下命令。

```bash
make review
```

这条命令复算历史六项和 Q 复测数据，核对调度表格及 ARM64 反例，无需启动虚拟机。末行出现 `Compact review passed.` 即为通过。[分项复核步骤](docs/proj63/JUDGE_QUICKSTART.zh.md)

## 仓库目录

```text
proj63-KernAdapt-PI/
├── docs/           作品文档与答辩材料
├── envr/           构建与运行环境
├── evidence/       实验记录与验收数据
├── kernel/         内核锁实现、补丁与配置
├── scripts/        构建与复核脚本
├── src/            调度器与自适应控制面
├── tests/          功能测试与离线复算
├── .gitattributes  Git 换行规则
├── LICENSE         许可与适用范围
├── Makefile        构建、测试与复核入口
└── README.md       项目首页
```

[技术参考](docs/KernAdapt-PI-技术报告.md)　·　[模块来源与技术贡献](docs/原作与本届增量说明.md)　·　[团队分工与 AI 使用说明](docs/AI辅助开发说明.md)　·　[署名与许可](docs/NOTICE.md)

## 社区贡献

[**selftests/futex: Check contended FUTEX_TRYLOCK_PI**](https://patchwork.kernel.org/project/linux-kselftest/patch/20261219220119.1439-1-19557001756@163.com/)　·　[投稿记录](docs/社区投稿.md)

这项自测试检查竞争线程加锁失败后，原持锁者是否保持不变，以及解锁后能否再次获锁。

[![Patchwork 系列 1249088，Jingyi Zhou 提交的 FUTEX_TRYLOCK_PI 自测试，截图状态为 New](docs/img/community/Patchwork-1249088-series.png)](docs/img/community/Patchwork-1249088-series.png)

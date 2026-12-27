# 第五阶段四组证据

[专项研发报告](../../../docs/proj63/第五阶段专项研发报告.md) · [全部指标](stats/四组测量.md) · [独立补丁](../../../kernel/patches/stage5-solo/README.md)

**参赛版保持 Q，X 默认关闭。** 完整 B 批 56 次已收齐，正式 12 组与预检 2 组分开。72 次 XP 调度暂缓，不能据此判断 X 公平性。首次交接来自 ka5-b44a，含 44/56 次冷启动、2 个预检区组及 9/12 个正式区组。正式验收保持 HOLD。stats/性能对照.html 可下载后离线打开，切换六种配对顺序并核查异常点。

## 从仓库根目录核验

~~~bash
python3 -IB evidence/proj63/2026-12-27-stage5/verify.py
(
  cd evidence/proj63/2026-12-27-stage5
  sha256sum --strict --quiet -c SHA256SUMS
  python3 -IB verify_compact.py > /dev/null
)
~~~

Python 3.10 或更高版本即可运行。第一条命令从投影重新计算各项分位、三批中位、配对、变化、双读者时序和 5% 判定，并核对仓库内 0008。第二个程序独立核对逐靴投影与计划。两条数值复核通过仅说明证据一致。全部输入同时受仓库 docs/compact.sha256 约束。

## 来源与边界

| 项目 | 摘要或标识 |
|---|---|
| 受测 Git 输入 | 75c0e03e2110055ff292c834d0c00ab694b7afc2 |
| 0008 内核差分 SHA256 | 617693e41287ff14cc38c13b26eb73e68f0ca86e188396e46a79afd76f552821 |
| 首次本地交接包 SHA256 | 24f9a5b2ddbe3fd4d0d8ff298d0399ebb67f291ff8aa709a00a46e95a8231737 |
| 原始冻结清单 SHA256 | bcfdd5d8fe44e8690b887eb9e9ed20aa2ca8a423e2064edb0f4a52f7536a12c2 |
| 原始计划 SHA256 | 311803b7f8fd38b2212b1c32d3c2921f076df7b071a7a2704e25014f497b73fd |
| 公开计划 SHA256 | ed757420a559ced6d35f3870ed8b3f4ba372af503535e8ca9372f7c981040542 |

公开计划移除宿主启动标识和四个构建目录，校验脚本与汇总引用公开计划摘要。镜像、配置、夹具和基线摘要、测量数值与失败判定保留。projection 包含各靴原始请求时长、双读者相对时刻、吞吐计时、时钟探针、守护结果和原件摘要。失败项原样纳入。串口、监测原件、构建树和镜像留存于本地研发归档。公开复算不能独立认证宿主绑定或重新生成原始日志。

stats 下的 boots、dual、effects、pairs、gates 和 spread 分别给出逐靴值、同请求分解、汇总、逐对差、判据及全距。failures 以事件计数，同一启动可有多个事件。短测、组件与调试回归为独立批次，仅提供诊断表，不与主测合并。早先 Q 的 66 次启动和第四阶段公平性证据各自在原目录保存。

[前 44 次的阶段测量](b44/stats/四组测量.md)保留原九组数据。对应提交 f61cf28。当前公开表覆盖同批全部 56 次，原件留在本地，HTML 页脚的冻结摘要指原始计划。终版仅增加数据并更新报告，源码和规则不变。

补充表包括 stats/short-boots.csv 和 stats/short-pairs.csv。短测的 change 与 delta 以 (X−G)/G 计时长变化，负值表示缩短。stats/host.csv 仅含采样统计，utc_s 和 mono_s 为跨度，rollback 为相邻 UTC 不增的次数，wsl_migration 为可比较的 WSL 线程迁移增量。原始频率计数不能证实物理核持续频率。

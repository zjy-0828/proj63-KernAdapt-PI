# GROUP 单持有者快路径（SOLO）

`0008` 优化 64 位显式 GROUP 实例的无竞争路径，默认关闭。开发输入为 75c0e03e2110055ff292c834d0c00ab694b7afc2。先取得 Linux 6.18，再使用项目的 review、first4 和 0001–0007。只有独立的 stage5-solo 装配入口对 group 或 both 测试启用。其他目录和正式 Q 的默认配置不变。性能和稳定性判定均为 HOLD。

## 新目录构建

从含本补丁的干净 Git 检出根目录执行。实测输入 `75c0e03` 和整合基线 `06825fd` 单独检出时均不含本目录。确保可用空间和工具链完整，并在没有其他工作负载的独占窗口内操作。先设置 LINUX_TAR 为已核对的原版 6.18 归档，OUT 为仓库外新建的空白工作目录。准备脚本要求项目原有依赖。

```bash
set -euo pipefail
test -s "$LINUX_TAR"
export LINUX_TAR
d=$(realpath "$OUT")
test "$d" != /
test ! -e "$d/tree"
test ! -e "$d/X"
bash tests/proj63/stage5-solo/assemble.sh "$d/tree"
j="$d/tree/tests/proj63/stage4-scoped"
export FROZEN_SHA=$(git rev-parse HEAD)
bash "$j/prepare.sh" "$d/X" group release latency
bash "$j/build.sh" "$d/X"
grep '^CONFIG_PROJ63_GROUP_SOLO=y' "$d/X/receipt/final.config"
```

这个入口只构建启用 SOLO 的配置。主测 B 的签收仍对应原输入提交和额外装配的 0008。[已测结果与复算说明](../../../evidence/proj63/2026-12-27-stage5/README.md)保留实测输入的原始标识。

## 运行约束及撤回

仅使用原 GROUP 和 ka_thread 接口，按任务配对、不可递归、令牌私有并保持存活至返回。快路以 CAS 发布真实任务或令牌。首个竞争者在 state 内关闭快路并接手当前持有者，慢域引用归零再开放。不得直接调用内部 gate、跨任务移交或同时使用另一套实现。私有 gate 的独写接管包含致命不变量断言。慢读在已领授权尚未登记的调度窗口仍需专门验证。不能据此作完整 RT 保证。

回退时，先确认 `$d/X/linux` 是本次独立装配的内核树，且四个涉及的源文件没有其他修改。在参赛仓库根目录执行以下命令，随后另起输出目录按 G 配置重建。

```bash
patch -d "$d/X/linux" -R -p1 --batch --fuzz=0 < kernel/patches/stage5-solo/0008-solo-owner.patch
```

也可直接使用原 stage4-enhanced 装配脚本重新生成 G。仓库层可在独立分支撤回本次新增文件的提交。内核修改沿用对应源文件的 GPL-2.0 许可证。

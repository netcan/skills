# godsme-cpp

一个面向日常 C++ 开发的 Codex 技能。它从真实调用点出发，帮助 Agent 判断需求改变了哪条规则、哪些代码应该一起改，以及用什么测试证明改动有效。

例如，任务完成时必须同时记录结果码和耗时。让调用方执行一次 `job.finish(report)`，由任务拒绝重复完成或无效耗时。报告里的固定字段用具名成员。如果还要从某个任务编号开始按序查找，外层索引仍可以用 `std::map`。

## 使用

```text
$godsme-cpp 请实现这个需求，保留现有接口，补上最容易出错的边界测试。
$godsme-cpp 检查手工配对的 begin/end，改用 RAII 管理清理责任，保留需要报告失败的显式提交。
$godsme-cpp 检查全局变量、单例和局部静态状态，验证同一线程上两个实例交错运行时能否保持独立。
$godsme-cpp 检查调用方是否依赖 setter 顺序，区分 map 中的固定字段和动态键，给出最小改法。
$godsme-cpp 审查当前 diff，重点看对象生命周期和异常路径，给出具体触发条件。
```

[技能入口](skills/godsme-cpp/SKILL.md)按任务选读七份本地参考。共八个独立可编译的 C++17 示例，实际开发沿用目标项目的语言版本和约束。

使用 DeepSeek 等模型时，先确认宿主工具是否加载了技能。若工具只支持自定义指令，可将 `SKILL.md` 正文放入项目指令，处理配对操作时附上 `references/raii.md`，处理全局状态时附上 `references/state.md`，处理 getter/setter 或容器选型时附上 `references/modeling.md`。仅输入技能名无法让未加载技能的模型获得这些规则。

| 参考 | 核心问题 |
| --- | --- |
| [RAII 与成对操作](skills/godsme-cpp/references/raii.md) | 哪些操作交给析构函数，哪些结果必须显式检查？ |
| [状态归属与隐藏依赖](skills/godsme-cpp/references/state.md) | 哪些状态属于单个实例，哪些必须共享，谁负责初始化与清理？ |
| [领域建模与容器选型](skills/godsme-cpp/references/modeling.md) | 哪些字段应一起更新？键是固定字段名还是运行时数据？ |
| [接口、容器与角色](skills/godsme-cpp/references/boundaries.md) | 哪些规则由容器维护，哪些选择留给调用者？ |
| [对象模型与资源](skills/godsme-cpp/references/objects.md) | 谁拥有返回值，什么时候失效，失败后谁清理？ |
| [多态、泛型与编译期计算](skills/godsme-cpp/references/generic.md) | 哪些结构可以静态推导，哪些决策留到运行时？ |
| [异步流程与状态](skills/godsme-cpp/references/async.md) | 结果、超时和取消如何只完成一次？ |

## 本地安装与维护

在 macOS 或 Linux 上，首次安装可将技能目录链接到 Codex。若目标位置已有同名技能，先核对已有内容。

```sh
git clone https://github.com/netcan/godsme-cpp.git
cd godsme-cpp
skills_dir="${CODEX_HOME:-$HOME/.codex}/skills"
mkdir -p "$skills_dir"
target="$skills_dir/godsme-cpp"
if [ ! -e "$target" ] && [ ! -L "$target" ]; then
    ln -s "$(pwd)/skills/godsme-cpp" "$target"
fi
```

链接指向本地工作区。直接编辑 `skills/godsme-cpp/`，在新会话中试用。移动仓库时需要更新链接。若不使用符号链接，也可单独复制这个目录，技能运行无需联网。

在仓库根目录执行以下命令，从已提交的版本生成独立技能包。

```sh
git archive --format=zip --output=../godsme-cpp.zip HEAD:skills godsme-cpp
```

## 来源

本项目由 netcan 独立整理，设计思路来自袁英杰（godsme）的技术文章、现代 C++ 教程与开源实践。示例针对通用工程问题重新编写。

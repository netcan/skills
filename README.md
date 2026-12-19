# godsme-cpp

`godsme-cpp` 是一个用于 C++ 开发、重构和代码审查的 Codex 技能。它引导 Agent 从调用者的需求出发，判断一条规则该由谁维护，再用测试验证改动。

方案冲突时，按[简单设计](skills/godsme-cpp/references/simple-design.md)的优先级取舍。先满足验收条件，再减少同一规则的重复实现，然后让意图更清晰。前三项相当时，选择需要维护的代码元素更少的方案。

划分职责时，用[正交设计](skills/godsme-cpp/references/orthogonal-design.md)判断一次变化应该影响哪里。例如，改动慢下载的判定阈值时，不应改动报表格式。换一种显示方式时，也不应重写筛选规则。

设计 [C++ API](skills/godsme-cpp/references/api-design.md) 时，先写出调用者希望怎样完成任务，再检查最容易写错的调用。能被类型系统拒绝的误用，直接用编译器验证。

## 从一个批量下载工具说起

每个下载任务结束时，程序要记录结果码和耗时。同一个任务只能提交一次结果。

### 谁来保证任务完成时信息齐全？

如果调用方要分三步更新任务，漏掉最后一步就会留下一个“已完成却没有耗时”的任务。

```cpp
using namespace std::chrono_literals;
job.setFinished(true);
job.setResultCode(0);
job.setElapsed(100ms);
```

把结果码和耗时放进一份报告，让调用方一次提交。构造函数要求传入两项，漏写耗时的 `job.finish({0})` 无法编译，明确传入 `0ms` 则有效。

```cpp
struct Report {
    Report(int result, std::chrono::milliseconds duration)
        : code(result), elapsed(duration) {}

    int code;
    std::chrono::milliseconds elapsed;
};

// 下载成功，耗时 100 毫秒
auto status = job.finish(Report{0, 100ms});
```

`Job` 检查耗时是否为负、是否已经收过报告。只有检查通过才保存报告。**有报告就表示任务已完成**，因此可以去掉单独的 `finished` 标志。

### 什么时候才需要 `std::map`？

一份报告的字段是固定的。用 `Report` 后，编译器能检查字段名和类型，调用者也能直接看出耗时的单位。

查找任务时，编号才是需要按大小排序的键。假设任务列表里只有 4 号和 9 号。用户想看编号从 5 开始的任务，即使 5 号不存在，也应该从 9 号开始显示。

```cpp
std::map<JobId, Job> jobs;
jobs.try_emplace(4);
jobs.try_emplace(9);
auto first = jobs.lower_bound(5);  // 指向 9 号任务，若没有符合条件的任务则返回 end()
```

这里 `Report` 描述一份结果，`Job` 负责何时接受结果，`std::map` 负责按编号查找任务。参见[完整的 C++17 实现与测试](skills/godsme-cpp/references/modeling.md#把字符串字段表改成有序任务簿)。

## 使用

```text
$godsme-cpp 按简单设计原则比较这两个方案，指出哪条规则值得复用、哪层抽象可以省掉。
$godsme-cpp 用正交设计检查这次改动，指出哪些规则需要同步修改，哪些可以独立变化，并用测试验证。
$godsme-cpp 先写出这个 API 的常见调用和失败处理，再实现它，并验证漏传参数和传错类型的调用无法编译。
$godsme-cpp 请实现这个需求，保留现有接口，补上最容易出错的边界测试。
$godsme-cpp 检查手工配对的 begin/end，改用 RAII 管理清理责任，保留需要报告失败的显式提交。
$godsme-cpp 检查全局变量、单例和局部静态状态，验证同一线程上两个实例交错运行时能否保持独立。
$godsme-cpp 检查调用方是否依赖 setter 顺序，区分 map 中的固定字段和动态键，给出最小改法。
$godsme-cpp 审查当前 diff，重点看对象生命周期和异常路径，给出具体触发条件。
```

使用 DeepSeek 等模型时，先确认宿主工具是否加载了技能。若工具只支持自定义指令，可将 `SKILL.md` 正文放入项目指令，再按下表附上相关参考。例如，设计或审查接口时可附上 `references/api-design.md`。

## 按问题查阅

[技能入口](skills/godsme-cpp/SKILL.md)按任务选读十份本地参考。共十一个独立可编译的 C++17 示例，实际开发沿用目标项目的语言版本和约束。

| 参考 | 核心问题 |
| --- | --- |
| [简单设计与方案取舍](skills/godsme-cpp/references/simple-design.md) | 满足需求、消除重复、清晰表达和减少代码元素发生冲突时，如何选？ |
| [正交设计与变化范围](skills/godsme-cpp/references/orthogonal-design.md) | 模块怎么分、接口怎么定，才能让一次变化只影响相关代码？ |
| [API 设计与误用验证](skills/godsme-cpp/references/api-design.md) | 调用者必须知道什么？如何让错误调用在编译时被拒绝？ |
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

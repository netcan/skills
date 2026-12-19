# 正交设计与变化范围

**一条需求变了，哪些代码有理由跟着变？** 用这个问题划分职责。再反过来问，改某个实现细节，会不会迫使无关的调用者跟着改？

这份参考综合袁英杰的《变化驱动：正交设计》《正交设计，OO 与 SOLID》和《第一颗子弹》。正交设计帮助定位变化应该发生在哪里。比较几种都能隔离变化的方案时，用[简单设计](simple-design.md)决定保留多少机制。

## 怎么分，怎么合

沿真实调用链找出输入、判断、结果和副作用。先找同一项知识由谁维护，再看协作双方必须知道什么。

| 策略 | 诊断问题 | 可执行的改法 |
| --- | --- | --- |
| 消除重复 | 改一条规则时，漏改哪一处会让两个入口互相矛盾？ | 将共同判断放到一处。若重复的是流程，保留流程，把其中不同的操作交给调用者提供 |
| 分离不同的变化方向 | 哪两项需求可以分别提出，却总要改同一个分支或函数？ | 固定一项，尝试只换另一项。将真正独立的选择分开，在使用处组合 |
| 缩小依赖范围 | 协作者收到的哪些信息从未使用？哪些操作本不该允许它执行？ | 只传需要的值、只读投影或能力。跨字段约束交由拥有数据的对象维护 |
| 向稳定的方向依赖 | 调用者需要哪个结果？它现在还得知道哪些存储、协议或调度细节？ | 用客户需要的行为定义契约，在实现边界转换易变的表示。验证替换实现后调用者仍能照常使用 |

前两条关注高内聚。两处一起改的原因相同，考虑合并规则。一处经常被不同原因修改，考虑分开规则。即使没有重复代码，一个同时判断业务资格和输出格式的分支也可能包含两个方向。

后两条关注低耦合。**窄和稳定要分别判断。** 只传一个整型状态位掩码，参数虽少，调用者却得知道位布局。若客户只关心任务能否重试，提供 `can_retry()` 查询就能隐藏布局。若客户需要解释拒绝原因，布尔值又太窄，应当返回能区分这些原因的结果。

## 一个下载报表如何演进

起初只需要逐行输出失败任务的编号。一个循环就够了。后来运维要找耗时至少一秒的任务，还要求两类结果都能以纯编号或带标签的形式输出。输入有批量快照和实时列表两种，结果都应保留输入顺序。

直接增加 `print_failed_ids`、`print_slow_ids`、`print_failed_labels`、`print_slow_labels`，会让“慢”的阈值散落在两处，也让每种格式重复两遍。即使把四段代码搬到同一个类里，这些同步修改仍然存在。

先把预计的改动写下来。用每一行找重复，用每一列找混在一起的职责。

| 变化 | 选择哪些任务 | 如何显示编号 | 如何遍历 |
| --- | --- | --- | --- |
| 慢任务阈值从一秒改为两秒 | 只改阈值 | 保持 | 保持 |
| 标签从 `job=` 改为 `id=` | 保持 | 只改带标签的格式 | 保持 |
| 从连续快照切换到链式列表 | 保持 | 保持 | 使用同样的顺序遍历契约 |

把顺序遍历和换行放在一处。调用者决定使用哪个判断和哪种格式。格式函数只能拿到编号，无法读耗时或偷偷改筛选条件。

```cpp
#include <array>
#include <cassert>
#include <chrono>
#include <list>
#include <string>

using namespace std::chrono_literals;

struct Job {
    unsigned id;
    int exit_code;
    std::chrono::milliseconds elapsed;
};

bool failed(const Job& job) { return job.exit_code != 0; }
bool slow(const Job& job) { return job.elapsed >= 1s; }

std::string plain(unsigned id) { return std::to_string(id); }
std::string tagged(unsigned id) { return "job=" + plain(id); }

template<class Range, class Match, class Format>
std::string report(const Range& jobs, Match matches, Format format) {
    std::string output;
    for (const auto& job : jobs) {
        if (matches(job)) {
            output += format(job.id);
            output += '\n';
        }
    }
    return output;
}

int main() {
    const std::array<Job, 4> snapshot{{
        {7, 1,  100ms},  // 仅失败
        {2, 0, 1000ms},  // 恰好达到慢任务阈值
        {4, 0,  999ms},  // 均不满足
        {1, 2, 1500ms}   // 两项都满足
    }};

    const auto check = [](const auto& jobs) {
        assert(report(jobs, failed, plain)  == "7\n1\n");
        assert(report(jobs, failed, tagged) == "job=7\njob=1\n");
        assert(report(jobs, slow, plain)    == "2\n1\n");
        assert(report(jobs, slow, tagged)   == "job=2\njob=1\n");
    };

    check(snapshot);
    const std::list<Job> live(snapshot.begin(), snapshot.end());
    check(live);
    assert(report(std::array<Job, 0>{}, failed, plain).empty());
}
```

**怎样读这些测试？** 固定 `failed`，只换格式，编号和顺序必须不变。固定 `tagged`，只换筛选条件，标签规则必须不变。将同一批输入放进不同容器，四个结果必须逐字一致。特意使用乱序编号和恰好一秒的样本，避免错误排序或边界判断侥幸通过。

这里的稳定契约是按顺序读取任务、对命中项逐行显示编号。假定遍历期间输入不变。若真实列表允许并发修改，先在列表拥有者处解决快照或同步问题。若两种输入本来就共用一种表示，无需专门为测试把函数模板化。

## 审查一次重构

1. **找出真实变化。** 从需求、测试或已有差异中选一次变化，指明当前分散在哪些函数。第一次出现独立变体时再分离对应方向。不要凭想象列出所有将来可能增加的策略。
2. **核对修改范围。** 对照预期和实际 diff，区分业务规则、装配、测试和兼容适配。一次改动涉及多个文件可以合理。重点查找重复维护的决定，以及本来无关却被迫同步修改的代码。
3. **检查替换条件。** 不只看函数签名。顺序、空结果、错误语义、所有权、引用有效期和执行线程都可能是契约。若新实现改变其中一项，明确修正边界或调整需求。
4. **检查是否过度切分。** 若两项必须共同提交才能保持不变量，例如扣减库存与登记占用，就保留统一操作。若某些组合不合法，例如脱敏报表禁止输出原始编号，先约束允许的组合，避免开放任意搭配。

在 OO 代码里，可把这些问题对应到 SOLID。单一职责和开闭原则帮助检查变化方向，接口隔离约束依赖范围，依赖倒置强调按调用方的需求定义接口，里氏替换检查实现能否守约。一次局部函数提取就能解决的问题，到此即可停止。

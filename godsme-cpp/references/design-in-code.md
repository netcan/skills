# 让代码直接表达设计

读者从一个业务入口出发，应该能复述正常流程，指出谁负责关键决定，并预测一个失败场景的结果。设计文档可以解释为什么这样选。代码和测试应当让人看清实际执行的规则。

## 先让设计可以被读出来

挑一个真实用例，用领域语言说清楚“谁在什么条件下做什么，失败后会怎样”。然后在代码中找出每个决定的位置。下面是阅读线索，按当前任务选用。

| 读者想知道什么 | 优先让哪些代码回答 | 容易掩盖设计的写法 |
| --- | --- | --- |
| 核心对象是什么，各自负责什么 | 具名类型、领域操作、角色装配 | 业务概念藏在字符串键、状态位和通用管理器里 |
| 谁依赖谁，谁拥有资源 | 构造参数、成员类型、作用域、返回值 | 通过全局对象取服务，依赖注释约定释放顺序 |
| 哪些步骤有顺序，哪些可以独立完成 | 主流程中的调用、分支、等待条件和汇合点 | 调用者必须拼接多个回调才能还原顺序 |
| 什么操作合法，何时不可再变 | 类型约束、状态转换、错误结果 | 每个调用点重复检查内部标志 |
| 哪些行为必须长期保持 | 可执行的场景测试和边界测试 | 测试只验证内部函数被调用，遗漏外部结果 |

**保持单一抽象层次（SLAP）。** 在业务入口读到“校验申请、等待审核、发出通知”时，下一行若开始拼报文、解析位域或管理定时器，就检查是否混入了另一层细节。按业务目的提取操作，把影响决策的条件和失败路径留在读者能看见的位置。只有转发作用的 `processStep1()`、`processStep2()` 仍然要求读者逐个跳转。

**选能直接呈现关系的形式。** 顺序流程可以用普通函数和提前返回。有限状态及合法迁移可以用枚举和分支。相同组合规则反复出现时，再考虑声明式表、组合器或 DSL。若顺序决定正确性，就不能只靠函数排列或注释暗示它。

## 从两个回调中读出一条业务规则

招聘流程中，面试和背调可以独立完成。两项都通过才开始谈录用条件，任一项失败就拒绝。每项只采纳首次结果，作出决定后忽略迟到事件。

如果面试回调检查背调结果，背调回调又检查面试结果，两边都能发起谈判，读者要对照两段代码才能判断会不会重复触发。把事件接收和业务裁决分开。两个回调只负责传入结果，由同一份审核记录决定下一步。

下面只实现两项审核的汇合规则。每位候选人有一份记录，调用方串行投递结果。两项检查可以任意顺序完成，示例不负责启动线程或发送通知。

```cpp
#include <cassert>
#include <optional>

enum class Check { interview, background };
enum class Verdict { pass, fail };
enum class Next { wait, negotiate, reject, ignore };

struct CandidateReview {
    [[nodiscard]] Next record(Check check, Verdict verdict) {
        if (decided()) return Next::ignore;

        auto& result = result_for(check);
        if (result.has_value()) return Next::ignore;
        result = verdict;

        if (any_failed()) return Next::reject;
        if (both_passed()) return Next::negotiate;
        return Next::wait;
    }

private:
    std::optional<Verdict> interview_;
    std::optional<Verdict> background_;

    std::optional<Verdict>& result_for(Check check) {
        return check == Check::interview ? interview_ : background_;
    }
    bool any_failed() const {
        return interview_ == Verdict::fail || background_ == Verdict::fail;
    }
    bool both_passed() const {
        return interview_ == Verdict::pass && background_ == Verdict::pass;
    }
    bool decided() const { return any_failed() || both_passed(); }
};

void check_order(Check first, Check second) {
    CandidateReview accepted;
    auto next = accepted.record(first, Verdict::pass);
    assert(next == Next::wait);
    next = accepted.record(first, Verdict::fail);
    assert(next == Next::ignore);
    next = accepted.record(second, Verdict::pass);
    assert(next == Next::negotiate);
    next = accepted.record(second, Verdict::pass);
    assert(next == Next::ignore);

    CandidateReview failed_first;
    next = failed_first.record(first, Verdict::fail);
    assert(next == Next::reject);
    next = failed_first.record(second, Verdict::pass);
    assert(next == Next::ignore);

    CandidateReview failed_second;
    next = failed_second.record(first, Verdict::pass);
    assert(next == Next::wait);
    next = failed_second.record(second, Verdict::fail);
    assert(next == Next::reject);
    next = failed_second.record(second, Verdict::pass);
    assert(next == Next::ignore);
}

int main() {
    check_order(Check::interview, Check::background);
    check_order(Check::background, Check::interview);
}
```

只读 `record` 就能看到重复结果、拒绝、谈判和等待四个分支。读两个具名判断就能核实“任一失败”和“全部通过”。两个结果已经能推导是否结束，因此无需另外维护完成标志。两次交换顺序的测试说明，面试和背调之间没有先后要求。

**检验设计是否真的落地。** 若需求变成“允许复核覆盖首次结果”，应先确认已经发出的拒绝是否可以撤销，再修改裁决及相应测试。若仅更换消息格式，裁决逻辑应保持不动。若回调可并发执行，必须在实际投递路径证明串行化，或同步整个状态转换。这里的顺序测试不能证明线程安全，也不能保证外部通知恰好送达一次。

## 交付前从代码反推设计

1. 暂时遮住注释和文档，从公开入口、装配位置和一条测试复述流程。选一个失败场景，先预测结果，再运行或核对测试。
2. 对照需求，找到每条关键约束的实施位置。例如“只有审核通过才能谈判”要检查所有能发起谈判的入口。若仍有绕开裁决的路径，给函数换个好名字也不能消除偏差。
3. 当代码、测试与文档矛盾时，分别核实当前行为和约定行为。需求明确时修正偏差并补回归测试。若仅文档过期，在任务范围内更新对应段落。无法确定意图时，写清影响和待确认点，避免把现有缺陷写成设计。
4. 保留解释性能取舍、历史兼容、外部协议和无法从代码推出的约束的注释与文档。对必须靠注释提醒的操作顺序，先考虑用类型、作用域或一次完整操作保证它。

若问题在职责与依赖如何划分，读[正交设计](orthogonal-design.md)。若在考虑增加一层抽象，读[简单设计](simple-design.md)。涉及回调重入、超时或取消时，读[异步流程与状态](async.md)。

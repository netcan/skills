# 简单设计与方案取舍

这里采用袁英杰在《简单设计》中解读的 Kent Beck 四条原则，结合《第一颗子弹》判断抽象时机。**优先级本身就是决策规则。** 两个方案从第一项开始比，找到第一项有实质差异的地方。后面的优势不能抵消前面的损失。

## 先判断什么值得保留

| 优先级 | 比较方案时问什么 | 用什么验证 |
| --- | --- | --- |
| 1. 通过测试，满足需求 | 两个方案都兑现了哪些承诺？有没有为了省事改变行为？ | 正常、边界和失败用例，以及已约定的时延、内存、ABI 等验收条件。按实际情况采用自动测试、人工验收或测量 |
| 2. 尽可能消除重复 | 改一条业务规则，需要几处实现同步修改？ | 用一次具体变化列出修改点。若遗漏一处就会得到互相矛盾的结果，寻找共同的规则 |
| 3. 尽可能清晰表达 | 读调用点能否看出目的、单位、责任和失败方式？ | 让读者预测一次调用的结果。若必须先展开多层转发，检查名字和抽象层次 |
| 4. 更少代码元素 | 前三项相当时，哪个方案要维护的东西更少？ | 尝试删除一个参数、分支、类或概念，再按前面三项复核 |

只比较与任务有关的候选方案。已有实现满足需求时，把“保持现状”也放进去。无需给每项打分，也无需为简单改动列一张表。

## 下载失败后能否重试？

### 0 → 1，先实现一条真实规则

下载工具允许用户手动重试。只有超时和连接中断可以重试。首次下载计入次数，总共最多尝试三次。此时只需要一处判断。不要预先加入可插拔的重试策略、工厂或配置文件。

### 1 → 2，只分离已经出现的差异

现在要增加自动重试。它遵守同样的失败原因和次数限制，但用户暂停自动重试后，仍允许手动重试。

| 候选方案 | 按优先级判断 |
| --- | --- |
| 给所有重试共用一个暂停开关 | 暂停后手动重试也失效，第一项就不满足 |
| 按钮和调度器各写一份完整判断 | 当前行为正确，但允许重试的错误类型将来要同步改两处，第二项落后 |
| 共用资格判断，自动路径另查暂停状态 | 共享规则只有一份，调用者能看到各自的条件 |
| 引入策略基类、两个子类和工厂，内部仍调用同一判断 | 当前没有运行时替换或插件需求，也没有改善表达。前三项相当，第四项落后 |

下面用一次失败记录作为输入。测试中的期望值直接来自验收条件，避免用被测函数推导自己的期望结果。

```cpp
enum class Failure { timeout, disconnected, permission_denied };
struct FailedDownload {
    Failure reason;
    unsigned attempts_made;  // 包括刚失败的这一次
};

constexpr unsigned max_attempts = 3;

constexpr bool can_retry(FailedDownload job) {
    const bool transient = job.reason == Failure::timeout ||
                           job.reason == Failure::disconnected;
    return transient && job.attempts_made < max_attempts;
}

constexpr bool should_retry_automatically(FailedDownload job, bool paused) {
    return !paused && can_retry(job);
}

int main() {
    constexpr FailedDownload timeout{Failure::timeout, 2};
    constexpr FailedDownload lost{Failure::disconnected, 1};
    constexpr FailedDownload denied{Failure::permission_denied, 1};
    constexpr FailedDownload exhausted{Failure::timeout, 3};

    // 暂停只影响调度器，按钮仍可用。
    static_assert(!should_retry_automatically(timeout, true));
    static_assert(can_retry(timeout));
    static_assert(should_retry_automatically(timeout, false));
    static_assert(can_retry(lost) && should_retry_automatically(lost, false));

    // 两种入口都必须拒绝永久错误和已用完的次数。
    static_assert(!can_retry(denied) && !should_retry_automatically(denied, false));
    static_assert(!can_retry(exhausted) && !should_retry_automatically(exhausted, false));
}
```

多写一个 `can_retry` 函数，消除两处需要同步维护的判断，第二项优先于第四项。把 `3` 命名为 `max_attempts`，配合 `attempts_made` 的注释说明首次计入总数，第三项优先于第四项。这里使用 `constexpr` 是为了让边界用例在编译时接受 `static_assert` 检查。实际失败原因仍可在运行时传入。

### 再改一次需求，检验边界

- **共同规则变化。** 新增一种可重试的失败原因，两个入口都要生效。应只改资格判断和相应测试。若两边各要改一个错误清单，仍有重复。
- **独立规则变化。** 现在只允许自动重试在非计费网络下执行。应该只改自动路径，并保留手动入口在计费网络下可用的测试。别把网络类型塞给所有调用者。
- **碰巧相同。** 界面也只展示最近三条失败记录。把展示条数改成五不应增加下载次数。两个数值相同，背后却是两项独立决策，分别命名。

以上变化用于推演修改范围。只实现用户已要求的行为。

## 遇到争议时如何裁决

**共享规则让阅读多跳了一层。** 先确认两处真的是同一项知识。若是，保留单一实现，再用领域名称和同一抽象层次的调用恢复可读性。若提取后参数里满是来源标志，尝试只提取共同计算，把不同的决策留在调用者。

**消除重复会损害硬约束。** 例如共用一段实现引入动态分配，而当前实时路径明确禁止分配。先寻找能共用规则的无分配实现。若仍有必要保留两条路径，用相同输入验证行为一致，并留下约束或测量依据。仅凭“可能更快”不能证明需要两份实现。

**只有一个实现，要不要接口？** 检查它是否已承担真实责任，例如隔离第三方 ABI、替换无法确定的时钟、隔离不可逆副作用。若一个值或函数参数已能完成任务，先用它。若删除接口会破坏当前契约，就有理由保留。

**看到一个代码元素就想删掉。** 先问删除后会损失什么。测试用例独立写出预期阈值有助于发现实现误改。RAII 守卫能保证提前返回时释放资源。二者都有具体价值。对仅为设想中的扩展而增加的中间层，优先内联或推迟引入。

当验收条件已满足、每项规则有清晰归属、调用意图可读，继续改动只会交换同等可行的风格时，遵循项目惯例并停止。评审意见应能指出具体损失和最小改法。

# API 设计与误用验证

袁英杰在《该怎样设计 API？》里用测试框架说明了一个问题。调用者已经给出了接口类型，却还要逐个重写方法声明，或在每条测试中重复所属套件的名字。单看一个函数签名，很难看出这些负担。**把同一个任务从头到尾写两遍，看看每个调用者都在重复替库做什么。**

## 先写理想调用，再找可行实现

对影响范围大的接口，先放下现有类结构，写出调用者想完成的动作。再回到实际编译器、旧接口、资源预算和错误处理约定中验证。小改动可直接以真实调用点为草稿。

1. **常见路径。** 写出最常用的一次完整调用，包括准备数据、取得结果、检查错误和清理。只看调用点，能否判断操作的目的和副作用？
2. **特殊路径。** 换掉一个真实选项。检查调用者能否只描述这项差异。保持常见路径和特殊路径的命名、参数顺序、所有权和错误语义一致。
3. **失败路径。** 故意传错参数、遗漏必填项、重试一次或提前销毁输入。调用者凭什么知道能否重试、原值是否有效、谁还要清理？
4. **比较实现。** 能从类型、容器或上下文可靠推导的信息交给实现。若理想写法难以实现，先找调用负担相当的等价写法，再评估适配层或工具支持。在不违背项目硬约束的前提下，宁可把复杂的推导与适配留在实现层，也优先让绝大多数高频调用保持最简，不要为极少数边缘场景拖累所有调用点。若需付出额外分配、阻塞、平台限制或 ABI 代价，按项目验收条件取舍；避免为了少写一行而隐藏高成本操作。

## 哪些决定留给调用者

| 调用点的信号 | 设计动作 | 例外或验证 |
| --- | --- | --- |
| 同时传缓冲区、长度和元素类型 | 由范围推导长度和类型。连续序列在 C++20 可考虑 `std::span` | 容量与有效长度可以不同。视图不拥有数据，异步使用要安排寿命 |
| 多个同类型参数调换后仍合法 | 不同角色用不同类型，或改用具名操作。相同底层类型的两个 `using` 别名仍可互换 | 参数对称或意义已清晰时，保留直接调用 |
| 一串 `true, false, 3, 5000` | 互斥策略用枚举，时长用 `chrono`，独立可选项按需组成有默认值的选项对象 | 必填项不能靠默认构造悄悄补齐。删除和覆盖等危险选择应清晰可见 |
| 每次调用都要建中间对象，或依次初始化、注册、释放 | 把机械步骤放进实现。资源配对可返回持有责任的对象 | 事务提交等必须观察失败的步骤保留显式结果 |
| 用 `bool` 返回成功，多个输出参数要配合解释 | 单个结果优先直接返回。多个共同产生的值可组成具名结果 | 原地更新、调用方复用缓冲区或固定 C ABI 可保留出参，明确失败后写入了多少 |
| 方法名看不出同步还是异步 | 通过动词和返回类型区分排队、执行和等待完成 | 写明回调执行位置、次数、取消和迟到事件的处理 |

**用调用者的下一步决定返回值。** 只需回答是非，用 `bool`。查不到是正常结果且不需区分原因，可用 `std::optional<T>`。需要按原因处理，只有状态时可用枚举，同时携带值与错误时沿用项目的结果类型或异常约定。C++23 且库支持时可考虑 `std::expected<T, E>`。重要的结果可以标记 `[[nodiscard]]`，仍要验证调用方实际处理了它。

## 从一段难读的下载调用开始

假设任务要在函数返回后排队等待。旧调用把字符串长度、多个布尔开关、超时单位和输出状态都交给调用者。

```text
submit(url.data(), url.size(), path.data(), path.size(), true, false, 5000, &status);
```

先问清业务。调用者必须选择来源和目的地，偶尔需要调整超时和重试策略。返回成功只表示入队。队列要持有任务数据，空输入、非正超时和等待队列中重复的目标都应被拒绝，且原队列保持不变。

下面的 C++17 示例只演示入队契约。来源与目的地各自持有字符串，调用者可传副本或显式移动。重复检查只比较等待中的目标字符串，不对路径做规范化，也不负责实际网络传输。

```cpp
#include <cassert>
#include <chrono>
#include <deque>
#include <optional>
#include <string>
#include <type_traits>
#include <utility>

using namespace std::chrono_literals;

struct Url {
    explicit Url(std::string s) : value(std::move(s)) {}
    std::string value;
};
struct Destination {
    explicit Destination(std::string s) : value(std::move(s)) {}
    std::string value;
};

enum class Retry { never, transient_errors };
struct Options {
    std::chrono::milliseconds timeout = 5s;
    Retry retry = Retry::never;
};

struct Download {
    Url source;
    Destination target;
    Options options;
};

enum class Admission { queued, invalid_input, target_busy };

struct DownloadQueue {
    [[nodiscard]] Admission enqueue(Url source, Destination target,
                                    Options options = {}) {
        if (source.value.empty() || target.value.empty() || options.timeout <= 0ms)
            return Admission::invalid_input;
        for (const auto& job : pending_)
            if (job.target.value == target.value) return Admission::target_busy;
        pending_.push_back({std::move(source), std::move(target), options});
        return Admission::queued;
    }

    std::optional<Download> take_next() {
        if (pending_.empty()) return std::nullopt;
        auto job = std::move(pending_.front());
        pending_.pop_front();
        return job;
    }

private:
    std::deque<Download> pending_;
};

int main() {
    DownloadQueue q;
    std::string source = "server/a";
    auto first = q.enqueue(Url{source}, Destination{"a.bin"});
    assert(first == Admission::queued);
    source.clear();

    Options options;
    options.timeout = 30s;
    auto second = q.enqueue(Url{"server/b"}, Destination{"b.bin"}, options);
    assert(second == Admission::queued);

    auto duplicate = q.enqueue(Url{"server/c"}, Destination{"a.bin"});
    assert(duplicate == Admission::target_busy);
    auto empty = q.enqueue(Url{""}, Destination{"c.bin"});
    assert(empty == Admission::invalid_input);
    empty = q.enqueue(Url{"server/c"}, Destination{""});
    assert(empty == Admission::invalid_input);
    options.timeout = 0ms;
    auto invalid = q.enqueue(Url{"server/d"}, Destination{"d.bin"}, options);
    assert(invalid == Admission::invalid_input);

    auto a = q.take_next();
    auto b = q.take_next();
    assert(a && a->source.value == "server/a" && a->options.timeout == 5s);
    assert(b && b->target.value == "b.bin" && b->options.timeout == 30s);
    assert(b->options.retry == Retry::never);
    auto remaining = q.take_next();
    assert(!remaining);

    using Enqueue = decltype(&DownloadQueue::enqueue);
    static_assert(!std::is_invocable_v<Enqueue, DownloadQueue&,
                                      Destination, Url, Options>);
}
```

这个接口把常用的两参数调用和定制超时的调用放在一起。若单纯依靠形参位置，两个字符串很容易颠倒。角色类型能拦住已标明角色的实参交换，无法判断调用者是否把错误的字符串包装成了 `Url`。输入内容仍需由负责解析的一层校验。

队列按值接收参数。即使入队失败，调用者显式移入的对象也可能已经被移动。若失败后必须保留原输入，就要改变交接时机或退还数据。示例采用串行调用，内存分配失败按标准容器的异常约定传播。并发入队时需要让查重与写入处于同一同步边界。

## 主动验证误用

先让合法调用在目标标准下通过。再复制完整示例，每次在 `DownloadQueue q;` 后面只加入下面的一行，分别编译。前两行应因参数角色或数量错误被拒绝，第三行应因缺少时间单位被拒绝。

```text
(void)q.enqueue(Destination{"a.bin"}, Url{"server/a"});
(void)q.enqueue(Url{"server/a"});
Options bad; bad.timeout = 5000;
```

- 检查诊断确实指向预期的调用。漏头文件、拼写错误或未链接均不能证明接口安全。单靠警告升级成错误，也不能证明类型系统禁止了该调用。
- 用真实调用验证默认参数和重载。成员函数指针没有默认实参信息，所以上面的 `is_invocable` 检查明确提供了第三个参数。用只有两个参数的指针调用测试会产生误判。
- 检查遗漏与显式零值的差别。参见[任务报告](modeling.md)中的 `Report`。聚合初始化会给某些遗漏字段补零。若零合法而遗漏非法，要分别编译两个调用。
- 运行时可失败的操作，要断言结果和后续状态。对返回引用、指针或视图的接口，额外检查临时对象、容器失效和异步留存。见[对象模型与资源](objects.md)和[成对操作](raii.md)。

## 修改已有 API 时

找出普通调用、特殊选项和失败处理各一个现有使用点。核对参数顺序、默认行为、重载选择、错误含义、阻塞与所有权。新增重载可能改变旧调用的选择，修改默认实参后旧二进制也可能继续使用原值。需要 ABI 兼容时，保留旧入口并让它委托给唯一实现，按实际发布约束验证旧客户。只改内部实现时，避免无关的公开接口调整。

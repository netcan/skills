# 领域建模与容器选型

## 先把一条调用路径写完整

拿一个真实请求，从输入一直追到状态变更和查询。写出业务上必须始终成立的一句话。例如“任务只能完成一次，完成时必须同时记录结果码和耗时”。先试着让现有接口违反它。

| 调用端的迹象 | 风险 | 最小处理 |
|---|---|---|
| 构造后每处都按顺序调一串 setter | 构造和使用之间有半成品 | 让必需数据进入构造函数。输入可失败时先解析和校验，再交给工厂 |
| 多处读取状态、判断、写回关联字段 | 增加一个条件要同步改多处，失败可能只写了一半 | 把判断和提交放进拥有状态的操作，返回调用者需要的结果 |
| 把 setter 改成同义的 update，参数仍允许任意改状态 | 调用者仍需知道全部迁移规则 | 用调用者的目的命名，如 `finish(report)`，由实现检查能否执行 |
| 对每个字段只做原样读写，没有跨字段业务约束 | 机械的 getter/setter 暴露不稳定细节（违背 Tell, Don't Ask）；但在领域对象中直接暴露字段也会丧失演进弹性 | 无约束的边界 DTO/配置解析结果或固定 C 结构体可直接用具名成员；领域对象优先暴露稳定契约（即便稳定查询如 `get_id()` 也可配合类型别名隐藏表示），仅在需求确需变更稳定属性时提供 setter。已有公开 API、生成代码或绑定协议按兼容要求保留 |
| 只有一个表示“开启”的独立开关，需求允许随时切换 | 过度建模会让简单调用变复杂 | 允许 `set_enabled(bool)`。若切换涉及资源申请或失败，再表达启动和停止语义 |
| 成对出现 `has_x()/get_x()/set_x()` 或用 `""`/`-1`/`0xffffffff` 表示无效 | 把“值”和“是否有效”拆成两处维护，易读错或漏删标志 | 合并为 `std::optional<T>`（空间受限且值域允许时再考虑专用域外编码），删掉冗余有效标志及其样板 `get/set` |
| 私有函数里反复对指针参数判空并写不可达的错误分支 | 产生大量无法覆盖的防御性死代码 | 改用引用表达非空前提（事前条件），把空值检查收口到系统边界；返回引用时由实现保证合法性（事后条件） |
| 同为数值的不同业务量纲（如长度、体积）共用同一类型或无类型枚举 | 编译期无法拦截跨量纲误算或非法枚举值 | 用独立类型或不同模板参数（如 `Quantity<LengthUnit>`）做编译期隔离；纯离散值用 `enum class`，若有限值集合还需携带换算系数或行为，可用私有构造加静态工厂常量的封装值类型（投币模式 / Slug Pattern） |

读操作本身有价值。例如页面查询任务进度、日志读取 ID、序列化导出快照。让查询只返回必要信息。若把一串 setter 合为一个方法，仍要检查异常后的状态，以及并发下是否共享同一同步边界。

### 审查已有 `get/set` 与 `map` 时的举证步骤

重构旧代码时，不要凭“以后可能用到”或“算稳定属性”放过现有写法，先沿调用点取证再分类处理：

- **查 `get/set` 调用点**：① 构造后立刻按顺序调多个 `set` → 收进构造函数或工厂（构造面向 `Creator`，`setter` 面向 `Client`）；② 外部先 `get` 出字段或状态，判断/计算后再 `set` 回去 → 遵从 Tell, Don't Ask，把整段逻辑搬进拥有状态的对象，避免多处重复计算；③ 仅为 `value + valid_flag` 提供成对 `get/set` → 合并为 `std::optional<T>`；④ 无调用点或只做无约束透传 → 删除或收口；⑤ 确有外部调用点需要独立读/改且不破坏不变量的稳定属性 → 保留（可用类型别名隐藏 ID 等表示细节）。
- **查 `map` 的键来源与边界**：先列出代码里实际出现的键字面量、嵌套层数和跨函数传递边界。拿不出真实的动态/未知键来源时，封闭键集合改为具名成员；跨函数传递的裸 `map` 收进领域对象；**多级嵌套容器必须逐级命名封装**。

## 一条数据的字段和一批数据的索引分开选

先列举两个真实的键。若键是程序约定的字段名，错误拼写应该尽量在编译期被发现。若键是输入中的租户、任务编号或用户标签，要考虑它们在运行时如何增加、查找和删除。固定字段的边界配置记录也能装下动态集合，例如 `struct JobSpec { std::chrono::milliseconds timeout; std::vector<std::string> tags; };`；进入领域内部后，应按[接口、容器与角色](boundaries.md)把集合收进拥有业务规则的类型，避免裸容器在模块间透传。

对多级容器（如 `std::map<std::string, std::map<std::string, std::string>>`），每一级换表示（例如内层改为有序列表）都会波及所有读写代码。把每一级包成独立概念，对外只暴露需要查询或更新的领域操作：

```text
// 反例：裸多层字典四处传递，外层内层表示全部泄露
using ConfigMap = std::map<std::string, std::map<std::string, std::string>>;

// 改法：逐级封装，调用点不感知底层是 map 还是有序数组
struct ConfigSection {
    std::optional<std::string> get(std::string_view key) const;
private:
    std::map<std::string, std::string> items_;
};

struct ConfigFile {
    const ConfigSection* section(std::string_view name) const;
private:
    std::map<std::string, ConfigSection> sections_;
};
```

| 真实需求 | 先考虑 | 要检查的边界 |
|---|---|---|
| JSON、配置或协议中的固定字段 | 边界解析成具名类型，内部直接访问 | 区分缺失、零和错误格式。窄化前校验范围。单位转换只做一次 |
| 未知扩展字段必须原样透传 | 保留动态扩展区或原始表示 | 字典可能丢失重复键、原顺序或精确文本，先核对往返要求 |
| 数量固定、下标稠密 | `std::array` 或编译期表 | 枚举可能稀疏或带外部非法值，下标转换先校验 |
| 运行期增长、主要顺序扫描 | `std::vector` | 扩容导致旧地址失效，删除可能移动后续元素 |
| 少量数据、批量构建后多次查询 | 线性查找或排序后的连续数组。C++23 且库支持时可评估 `std::flat_map` | 计入维护排序、插入移动和迭代器失效的成本 |
| 动态键、区间查找或有序输出 | `std::map`。若只在导出时排序，另比较导出时排序的成本 | 约定比较规则、端点、重复键。需要同键多条时保留多值语义 |
| 动态键、频繁按键定位、无顺序要求 | `std::unordered_map` | 平均常数时间不能保证尾延迟。检查哈希和相等关系、扩容及内存预算 |

用 `find` 做允许缺失的读取。约定必须存在且允许异常时可用 `at`。若缺失即创建才使用 `operator[]`。区分“已存在就拒绝”的 `try_emplace` 和“已存在就覆盖”的 `insert_or_assign`。考虑替换容器前，检查是否有调用方长期持有地址或迭代器。哈希表重哈希会使迭代器失效，指向未删除元素的指针和引用仍有效。

## 把字符串字段表改成有序任务簿

任务按动态编号登记。读未知编号不能创建任务。需要从某个编号起查第一条已登记任务，所以保留有序索引。提交时必须同时给出结果码和耗时。耗时允许为零，负值无效。已完成的报告不能被第二次写入覆盖。

下面的反例会在读取时创建记录，也允许“已完成但没有报告”。若调用者还要解释空字符串、单位和重复完成，规则会继续分散。

```text
auto& fields = jobs[id];
if (fields["done"] != "true") {
    fields["done"] = "true";
    fields["code"] = code_text;
    fields["elapsed_ms"] = duration_text;
}
```

让任务簿负责查找，让任务负责完成规则。只有待完成和已完成两个状态，报告本身的有无就能表达状态，无需另存标志。下面用串行调用演示，假定单个任务编号非负且已在输入边界完成转换。

```cpp
#include <cassert>
#include <chrono>
#include <map>
#include <optional>
#include <type_traits>

using JobId = unsigned;
struct Report {
    Report(int result, std::chrono::milliseconds duration)
        : code(result), elapsed(duration) {}

    int code;
    std::chrono::milliseconds elapsed;
};

static_assert(!std::is_default_constructible_v<Report>);
static_assert(!std::is_constructible_v<Report, int>);

enum class Finish { ok, unknown, already_done, invalid_duration };

struct Job {
    [[nodiscard]] Finish finish(Report report) {
        if (report_) return Finish::already_done;
        if (report.elapsed.count() < 0) return Finish::invalid_duration;
        report_ = report;
        return Finish::ok;
    }

    std::optional<Report> report() const { return report_; }

private:
    std::optional<Report> report_;
};

struct Jobs {
    bool add(JobId id) { return jobs_.try_emplace(id).second; }

    [[nodiscard]] Finish finish(JobId id, Report report) {
        auto it = jobs_.find(id);
        if (it == jobs_.end()) return Finish::unknown;
        return it->second.finish(report);
    }

    std::optional<JobId> first_at_or_after(JobId id) const {
        auto it = jobs_.lower_bound(id);
        if (it == jobs_.end()) return std::nullopt;
        return it->first;
    }

    std::optional<Report> report_for(JobId id) const {
        auto it = jobs_.find(id);
        if (it == jobs_.end()) return std::nullopt;
        return it->second.report();
    }

private:
    std::map<JobId, Job> jobs_;
};

int main() {
    using namespace std::chrono_literals;
    Jobs jobs;
    auto added = jobs.add(9);
    assert(added);
    auto missing = jobs.finish(4, {0, 0ms});
    assert(missing == Finish::unknown);
    assert(!jobs.report_for(4) && jobs.first_at_or_after(4) == 9);

    added = jobs.add(4);
    assert(added && jobs.first_at_or_after(4) == 4);
    assert(jobs.first_at_or_after(5) == 9 && !jobs.first_at_or_after(10));
    auto bad = jobs.finish(4, {7, -1ms});
    assert(bad == Finish::invalid_duration && !jobs.report_for(4));
    auto done = jobs.finish(4, {0, 0ms});
    assert(done == Finish::ok);
    auto duplicate = jobs.finish(4, {7, 12ms});
    assert(duplicate == Finish::already_done);
    added = jobs.add(4);
    assert(!added);
    auto saved = jobs.report_for(4);
    assert(saved && saved->code == 0 && saved->elapsed == 0ms);
}
```

示例统一使用 `struct` 并将公开接口前置、私有实现后置（省去冗余 `public`，也避免混用关键字导致前向声明不一致）。这里 `Report` 作为构造后不再修改的值，用双参数构造函数区分“忘记提供耗时”和“耗时确实是零”。若只声明两个公开字段，聚合初始化 `Report{0}` 会把遗漏的耗时初始化为零。验证接口时，将 `Job job; job.finish({0});` 和 `Job job; job.finish({});` 分别放入独立的编译用例，确认两者都因无法构造报告而失败。保留上面的 `0ms` 正例。负耗时属于值域错误，由 `finish` 拒绝，随后仍能正常提交。

这里 `report_for` 只回答“有没有可展示的报告”，未知和未完成都返回空。若调用方必须区分两者，改用明确的查询结果。若以后允许取消且要记录原因，重新评估 `variant<Pending, Report, Cancelled>`。若只有一个调用点且任务无需独立维护规则，可把操作直接放到任务簿里。不要从这个例子推出每张表都要套两层类。

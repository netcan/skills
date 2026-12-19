# 让选择发生在合适的时刻

`if-else`、`switch-case`、重载、模板特化和虚函数本质上都在解决同一件事：**选择问题**。多态把“同一外表”留给调用者，把“选哪种形态”移走；C++ 的优势是能把这份选择放到**预处理期、编译期、链接期或运行期**。设计时先问清楚决定什么时候才知道、成本在哪里，再选合适的时刻，而不是条件反射地写模板或虚函数。

## 先问谁会增加什么

把选择从调用者移走后，谁来组合行为，什么时候知道选择结果？

| 真实的变化 | 从这里开始 | 代价 |
|---|---|---|
| 一处局部选择，选项封闭 | `if` 或穷尽的 `switch`，分支携带不同数据时考虑 `std::variant` | 加选项要审查所有分派点；若同一套枚举的 `switch-case` 多处散落，优先转成 `subtype` 多态 |
| 类型集合稳定，常加新操作 | 集中类型定义，按操作组织函数或访问者（`ad-hoc`/ADT） | 新类型可能触发大量重编译，且暴露数据结构 |
| 常加新类型、数据结构易变或需隐藏表示/开放外部注册 | 窄虚接口（`subtype` 多态），把数据和算法一起封装在各自实现内 | 间接调用、对象寿命；加操作需同步修改所有实现 |
| 算法稳定，比较、变换、分配等策略独立变化 | 传函数、谓词或策略值。编译期已知类型且需要保留具体能力时用模板 | 实例化量、诊断、头文件依赖 |
| 运行时新增实现，调用者只认识稳定操作 | 窄虚接口、函数指针或类型擦除，选择留在构造或注册处 | 间接调用、对象寿命、潜在分配和 ABI 约束 |

把收益说成具体改动。例如采用虚接口后，增加编码器只改实现和注册，同时隐藏各编码器的内部表示；新增导出操作则可能要改各个实现。若选项只在一个地方使用，一个局部判断往往足够。

**按投入产出比选择 OO、FP 与泛型。** 吸纳 FP 的组合思维（函数、策略、管道），但复杂度高的领域问题通常仍以 OO 封装变化和表示更稳妥；局部纯计算或编译期元编程收益更高时再选 FP。泛型会带来理解成本、晦涩诊断、代码膨胀、编译耗时和传染性——**非泛型技术能同等解决时，不要选择泛型**。

## 约束真正使用的表达式

1. 对意外重载写出实参类型、cv 和值类别。依次检查名字查找和 ADL、推导与替换、可行候选、转换及排序。用最小调用复现，别只读长诊断的最后一行。
2. 改变候选集合时优先重载或约束。函数模板不能偏特化，且函数模板全特化在重载决议中是“二等公民”（优先级：普通函数 > 基础模板 > 函数模板特化），优先用普通函数或基础模板重载；同时避免因懒得起名而写参数个数不同的重载。按类型选择表示或关联类型时再考虑类模板偏特化或 traits。**Type Traits 可作为非侵入式适配器**，让基本类型或第三方类型无需修改自身定义即可满足模板契约。SFINAE 只在替换的直接上下文中起作用。例如将依赖于 `T` 的成员调用放在尾置返回类型 `decltype(x.read())` 中，无此有效表达式时可排除该候选。若错误仅在实例化函数体时暴露，通常已经太迟。`if constexpr` 选择实现分支，函数仍参与重载。
3. C++17 可用 `std::void_t`、`std::is_invocable_r_v`、`std::enable_if_t`。C++20 可改用具名 concept 或 `requires`。若循环中用具名对象 `pred(item)`，按 `F&` 和真实的元素引用类型检查。对同时接受一个元素和“元素加索引”的谓词明确优先级，用仅有左值调用运算符的类型和无效返回值做正反编译用例。严格弱序等语义仍靠契约与测试。

## 从一份声明推导结构（动静结合）

**动静结合**是把静态结构与动态调度配合使用的手法：编译期按类型或序号按需生成固定资源与回调槽位，或用变参模板把嵌套步骤静态组合起来；运行期再用静态生成的算法完成动态分配、查询与调度。

将复杂推导拆为前一步输出能直接喂给后一步的变换（借鉴偏应用 `Curry`、串联组合 `Compose` / `pipeline` 和按需延迟求值的思路；只有类型列表等真正需要时才封装通用管道）。先写具体输入和期望结果，再决定用值还是类型。只计算值时先试 `constexpr` 函数。若结果决定类型、布局或合法性，可用类型列表，先把每个声明映射到一组类型，再展开、按首次出现去重，最后生成所需的元组或分派表。

假设一个模块有两条依赖路线，共用同一个 `cache` 服务：

```text
主路线 (primary) ──► auth, cache       （两个同时需要）
备用路线 (backup) ──► cache 或 disk     （运行期二选一）
```

我们要解决的是同一份声明里的两件事，**别混在一起**：

1. **编译期（静态去重清单）**：最多会用到哪些服务？合并去重得到 `{auth, cache, disk}`（共 3 项），这样只需为每个服务准备 **1** 个管理槽位，不用给 `cache` 建两份。
2. **运行期（动态引用计数）**：当前有几条路线在用 `cache`？两条都在用时计数为 2；`backup` 切去 `disk` 后计数降为 1，**`cache` 仍不能销毁**；两条都释放、计数归零时才能停止。

这里节点只是同类型的枚举值，所以按“非泛型能解决就不用泛型”的原则，先用 `constexpr` 函数完成编译期计算；只有当每个节点是不同的 C++ 类型、结果要直接决定 `std::tuple<Auth, Cache, Disk>` 这类对象布局时，才升级成类型列表去重。

```cpp
#include <array>
#include <cassert>
#include <cstddef>

enum class Service { auth, cache, disk };

template<std::size_t Max>
struct ServiceList {
    std::array<Service, Max> items{};
    std::size_t size = 0;

    constexpr void add(Service s) {
        for (std::size_t i = 0; i < size; ++i)
            if (items[i] == s) return;
        items[size++] = s;
    }

    constexpr std::size_t index_of(Service s) const {
        for (std::size_t i = 0; i < size; ++i)
            if (items[i] == s) return i;
        return size;  // 未登记
    }
};

constexpr auto collect_services(const std::array<Service, 2>& primary,
                                const std::array<Service, 2>& backup) {
    ServiceList<4> unique;
    for (auto s : primary) unique.add(s);
    for (auto s : backup) unique.add(s);
    return unique;
}

struct ServiceRefs {
    explicit constexpr ServiceRefs(const ServiceList<4>& table) : table_(table) {}

    constexpr void acquire(Service s) { ++refs_[index(s)]; }
    constexpr void release(Service s) {
        auto i = index(s);
        assert(refs_[i] > 0);
        --refs_[i];
    }
    constexpr int count(Service s) const { return refs_[index(s)]; }

private:
    constexpr std::size_t index(Service s) const {
        auto i = table_.index_of(s);
        assert(i < table_.size);
        return i;
    }

    ServiceList<4> table_;
    std::array<int, 4> refs_{};
};

int main() {
    constexpr std::array<Service, 2> primary{Service::auth, Service::cache};
    constexpr std::array<Service, 2> backup{Service::cache, Service::disk};

    // 编译期推导去重清单：{auth, cache, disk}
    constexpr auto unique = collect_services(primary, backup);
    static_assert(unique.size == 3);
    static_assert(unique.items[0] == Service::auth);
    static_assert(unique.items[1] == Service::cache);
    static_assert(unique.items[2] == Service::disk);

    // 重复声明同一路线也只保留 2 个槽位
    constexpr std::array<Service, 2> same_primary{Service::auth, Service::cache};
    static_assert(collect_services(primary, same_primary).size == 2);

    // 运行期跟踪实际占用：backup 切到 disk 后，cache 仍被 primary 持有
    ServiceRefs refs{unique};
    refs.acquire(Service::auth);
    refs.acquire(Service::cache);   // primary 持有
    refs.acquire(Service::cache);   // backup 当前也选了 cache
    assert(refs.count(Service::cache) == 2);

    refs.release(Service::cache);   // backup 从 cache 切换到 disk
    refs.acquire(Service::disk);
    assert(refs.count(Service::auth) == 1);
    assert(refs.count(Service::cache) == 1);  // 仍存活
    assert(refs.count(Service::disk) == 1);

    refs.release(Service::cache);   // primary 也释放后才归零
    assert(refs.count(Service::cache) == 0);
}
```

这里的容量 4 来自两个固定长度为 2 的输入。扩展为任意输入时，从声明推导上界或显式检查溢出。静态清单只说明“可能用到哪些槽位”，不代表当前活跃集合，也不能证明依赖无环或可达。若还需要追踪哪些路线发出了边，应从源节点声明另行推导。

真实资源管理里，每条边要记录自己是否已持有引用：同一分支重复构建时不应重复加计数；切换分支要成对释放旧目标并获取新目标；若获取新目标可能失败，按协议决定先准备后提交，或允许退回空态。

同理，路由表、指令分派和字段映射都可由一份声明派生索引与校验。若结构来自运行期配置，解析时构造并验证即可。反复出现稳定的组合语法才考虑 DSL。用典型规模比较编译耗时、产物体积、诊断可读性与运行收益。

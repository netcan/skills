# 让选择发生在合适的时刻

## 先问谁会增加什么

把选择从调用者移走后，谁来组合行为，什么时候知道选择结果？

| 真实的变化 | 从这里开始 | 代价 |
|---|---|---|
| 一处局部选择，选项封闭 | `if` 或穷尽的 `switch`，分支携带不同数据时考虑 `std::variant` | 加选项要审查所有分派点 |
| 类型集合稳定，常加新操作 | 集中类型定义，按操作组织函数或访问者 | 新类型可能触发大量重编译 |
| 算法稳定，比较、变换、分配等策略独立变化 | 传函数、谓词或策略值。编译期已知类型且需要保留具体能力时用模板 | 实例化量、诊断、头文件依赖 |
| 运行时新增实现，调用者只认识稳定操作 | 窄虚接口、函数指针或类型擦除，选择留在构造或注册处 | 间接调用、对象寿命、潜在分配和 ABI 约束 |

把收益说成具体改动。例如采用虚接口后，增加编码器只改实现和注册，新增导出操作则可能要改各个实现。若选项只在一个地方使用，一个局部判断往往足够。

## 约束真正使用的表达式

1. 对意外重载写出实参类型、cv 和值类别。依次检查名字查找和 ADL、推导与替换、可行候选、转换及排序。用最小调用复现，别只读长诊断的最后一行。
2. 改变候选集合时优先重载或约束。函数模板不能偏特化。按类型选择表示或关联类型时再考虑类模板偏特化或 traits。SFINAE 只在替换的直接上下文中起作用。例如将依赖于 `T` 的成员调用放在尾置返回类型 `decltype(x.read())` 中，无此有效表达式时可排除该候选。若错误仅在实例化函数体时暴露，通常已经太迟。`if constexpr` 选择实现分支，函数仍参与重载。
3. C++17 可用 `std::void_t`、`std::is_invocable_r_v`、`std::enable_if_t`。C++20 可改用具名 concept 或 `requires`。若循环中用具名对象 `pred(item)`，按 `F&` 和真实的元素引用类型检查。对同时接受一个元素和“元素加索引”的谓词明确优先级，用仅有左值调用运算符的类型和无效返回值做正反编译用例。严格弱序等语义仍靠契约与测试。

## 从一份声明推导结构

将复杂推导拆为前一步输出能直接喂给后一步的变换。先写具体输入和期望结果，再决定用值还是类型。只计算值时先试 `constexpr` 函数。若结果决定类型、布局或合法性，可用类型列表，先把每个声明映射到一组类型，再展开、按首次出现去重，最后生成所需的元组或分派表。

例子中第一条路线同时需要 B、C，第二条根据运行条件在 C、D 中选择。静态候选列表只记录一次 C，运行时两条路线都可能在使用它。节点仅有整数编号，用一个小型定长结果就能检验静态推导。

```cpp
#include <array>
#include <cassert>
#include <cstddef>

enum class Node { B, C, D };
using Route = std::array<Node, 2>;
constexpr Route forked{Node::B, Node::C};
constexpr Route either{Node::C, Node::D};

struct Candidates {
    std::array<Node, 4> nodes{};
    std::size_t size = 0;
    constexpr void add(Node n) {
        for (std::size_t i = 0; i < size; ++i)
            if (nodes[i] == n) return;
        nodes[size++] = n;
    }
};

constexpr Candidates direct(Route first, Route second) {
    Candidates out;
    for (auto n : first) out.add(n);
    for (auto n : second) out.add(n);
    return out;
}

int main() {
    constexpr auto all = direct(forked, either);
    static_assert(all.size == 3 && all.nodes[0] == Node::B &&
                  all.nodes[1] == Node::C && all.nodes[2] == Node::D);
    static_assert(direct(forked, forked).size == 2);
    auto uses = [](Node target, bool use_c) {
        int count = 0;
        for (auto n : forked) count += n == target;
        return count + (either[use_c ? 0 : 1] == target);
    };
    assert(uses(Node::C, true) == 2);
    assert(uses(Node::C, false) == 1);
}
```

这里容量 4 来自两个固定长度为 2 的输入。扩展为任意输入时从声明推导上界或显式检查溢出。候选集合不等于当前活跃集合，也不能证明图无环或节点可达。若还需要知道哪些节点发出边，应从源节点声明另行推导。

需要管理资源时，每条边记录是否已获得引用。相同分支重复构建应保持计数不变。切换分支要成对处理释放和获取，验证其中一条路线切走后共享目标仍有效。若构建新分支可能失败，按协议决定先准备后提交，或允许退回空态。

同理，路由表、指令分派和字段映射都可由一份声明派生索引与校验。若结构来自运行期配置，解析时构造并验证即可。反复出现稳定的组合语法才考虑 DSL。用典型规模比较编译耗时、产物体积、诊断可读性与运行收益。

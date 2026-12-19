# 从对象语义推导接口

## 沿调用链追到最后一次使用

对关键表达式分开记录声明类型、使用处的值类别、底层对象的所有者与销毁点。前两项影响重载和类型推导，第三项决定结果能否留存。

- 独立结果优先按值返回。同步借用用引用或视图，允许缺失的借用可用指针。多个责任方确实需要延长同一对象的寿命才共享所有权。复制 `string_view`、`span` 或迭代器只复制观察方式。
- 具名的 `T&& x` 在普通表达式中使用 `x` 是左值。`std::move` 只改变表达式类别。明确消费资源才使用它。推导出的转发引用在转交处用 `std::forward<T>`。重复回调每轮都按右值转出捕获值，第二轮可能拿到已被移走资源的对象。
- 容器扩容、擦除、解锁、协程挂起、任务延后都可能打破借用。把“现在读取”和“以后使用”分成两个需求。例如立即渲染使用视图，延迟日志获取自有字符串快照。重置并销毁原对象后再消费快照，检查内容、顺序和重复项。仅交付数据时，无需引入调度框架。

### 一个括号影响整个调用链

对普通变量名或未加括号的成员访问，`decltype` 取得声明类型。对一般表达式，左值、速亡值和纯右值分别对应 `T&`、`T&&` 和 `T`。`decltype(auto)` 沿用这套规则。若 `text` 是字符串成员，在普通非静态成员函数里，`return text;` 推导值，`return (text);` 推导引用。调用方用 `auto h = ...` 仍可能复制，`auto& h = ...` 才明确借用左值。

`const&` 可以绑定临时量。直接绑定有时延长临时对象寿命，经过函数返回引用再次绑定通常不会延长原对象寿命。例如 `const auto& x = identity(std::string{"x"});` 若 `identity` 原样返回引用参数，分号之后 `x` 已失效。公开接口可用引用限定符明确区分借用和取走。

```cpp
#include <cassert>
#include <string>
#include <type_traits>
#include <utility>

struct Label {
    std::string text;
    const std::string& get() const & noexcept { return text; }
    std::string get() && { return std::move(text); }
    std::string get() const && = delete;
};

template<class T, class = void>
constexpr bool can_get = false;
template<class T>
constexpr bool can_get<T, std::void_t<decltype(std::declval<T>().get())>> = true;

int main() {
    Label a{"old"};
    static_assert(std::is_same_v<decltype(a.get()), const std::string&>);
    static_assert(std::is_same_v<decltype(Label{"x"}.get()), std::string>);
    static_assert(!can_get<const Label&&>);
    const auto& alias = a.get();
    auto copy = a.get();
    a.text = "new";
    assert(alias == "new" && copy == "old");
    auto owned = Label{"temporary"}.get();
    assert(owned == "temporary");
}
```

若没有消费需求，可删除两种右值重载。链式切片可以按值保存中间视图，但若它仍借用外部缓冲区，继续追到底层所有者。

## 区分可调用、实际操作与代价

优先用 RAII 成员让编译器合成特殊成员。手写其中一个时，核对默认构造、复制与移动构造、复制与移动赋值、析构。

- 用户声明析构函数（包括 `= default`）会抑制隐式移动构造的生成。`std::is_move_constructible_v<T>` 仍可能因 `T(const T&)` 可接收右值而为真。用不可复制的成员、计数类型或具体重载证明实际路径。对 `const` 源做移动转换也可能匹配复制。
- 区分 C++17 同类型纯右值直接构造结果和具名局部变量的可选 NRVO。通常写 `return local;`，显式移动可能阻碍 NRVO。
- 一个资源句柄的移动构造可以取走指针并清空源，移动赋值可以交换两端。后者让源持有目标旧资源，不能一概期待源为空。推演非空目标、`p = p`、自移动和析构次数。若复制赋值先释放再读源，自赋值可能丢失资源。核实 `noexcept` 与成员实际行为一致。

### 操作失败时还能承诺什么

选一个中间步骤，让分配、解析、复制或外部调用失败。若约定失败不改变对象，先在局部 RAII 对象上准备新状态，最后用已知不抛的操作提交。若必须原地更新，预先校验输入，明确回滚或部分成功的边界。不可撤销的外部副作用需要单独处理。禁用异常时也要覆盖每个提前返回点。

## 初始化、有效性与表示

分别判断存储是否已分配、对象寿命是否已开始、值是否可读。自动局部变量 `int n;` 的初值不能直接读取，`int n{};` 为零。类有用户提供的默认构造时，`T{}` 也可能留下未初始化的成员。花括号会影响 `initializer_list` 重载和窄化。手工管理存储时检查对齐、构造失败、状态发布、旧引用和销毁责任。

把合法状态写入类型。例如长度和体积使用不同类型，避免误相加。可缺失的值先选 `std::optional<T>`，若“无值”和“失败”含义不同，还要保留错误原因。输入校验放在窄化转换之前。

有空间硬约束才考虑域外编码。八位有符号数若只允许 [-127,127]，可在实现内部保留 -128 表示缺失。扩展到 [-128,127] 后，256 个编码不能表示 257 种状态，需要额外状态或更宽表示。用全部编码及缺失值验证往返，测量目标 ABI 下的尺寸和对齐。

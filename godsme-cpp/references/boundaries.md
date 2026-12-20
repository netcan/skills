# 接口、容器与角色

## 从调用点发现泄露的规则

先写一段理想调用，再检查调用者是否重复传入已知类型、计算偏移、按固定顺序设置字段、记住释放动作。把机械工作交给实现，保留有成本、有副作用、有业务歧义的选择。

例如，多消费者队列暴露 `if (q.ready(now)) q.pop();`，两个调用即使各自加锁，中间也可能被另一消费者抢走任务。若承诺原子领取，提供 `q.take_ready(now)`，让队列在同一同步边界内选择、移除并维护索引。再增加“预览某租户的就绪任务”时，复用就绪判断，别复用领取的副作用。执行客户谓词前要问清是否持锁、是否允许重入或保留引用。

检验封装时，改变表示，看调用方是否仍正确。数据结构虽比算法稳定，但稳定的业务 API 比数据结构更稳定。读取稳定的 ID 合理，若每处都拆 ID 位域判断状态，就把判断收回。不要把裸容器（如 `std::list<Student>`）当参数四处传递，而应将其封装为单一领域概念（如 `SchoolClass`）；外部需要筛选或统计时，优先通过极简回调或 Visitor 访问，避免暴露底层容器或返回用意不明的数据子集。即使只读容器也可能泄露顺序、布局和迭代器失效规则。把集合必须保证的规则留在集合里，只有报表才理解的条件交给报表。

## 两个独立的变化方向

查找需要同时回答“哪些位置有效”和“什么算命中”。连续存储可遍历有效长度。稀疏存储删除中间项后，元素数量已经不能当作索引上界。把有效槽位的判断留在容器，把匹配规则交给谓词。下面的 `contains` 复用查找，返回的索引表示物理位置。

```cpp
#include <array>
#include <cassert>
#include <cstddef>
#include <optional>

struct Slots {
    void erase(std::size_t i) { cells_.at(i).reset(); }

    template<class Matches>
    std::optional<std::size_t> find_if(Matches matches) const {
        for (std::size_t i = 0; i < cells_.size(); ++i) {
            if (cells_[i] && matches(*cells_[i])) return i;
        }
        return std::nullopt;
    }

    bool contains(int value) const {
        return find_if([value](int x) { return x == value; }).has_value();
    }

private:
    using Cell = std::optional<int>;
    std::array<Cell, 3> cells_{4, 6, 9};
};

int main() {
    Slots s;
    s.erase(1);
    assert(!s.contains(6) && s.contains(9));
    assert(s.find_if([](int n) { return n % 2 != 0; }) == 2);
    assert(s.find_if([](int) { return true; }) == 0);
    s.erase(0);
    s.erase(2);
    assert(!s.find_if([](int) { return true; }));
}
```

若调用者只需要布尔值，把返回索引的能力留在内部。若底层已有更快的索引，允许直接查询。重复出现多种存储与多组算法组合时，再考虑复用扩展层或 mixin。验证相同的查找契约能否覆盖所有表示，特别是空集、重复值和首个命中的定义。

## 小类，大对象

类是为了**模块化**（按变化原因拆成高内聚的小角色类），对象是**领域概念的直接映射**（运行时承载完整身份的大对象）。先按变化原因划分类，再按身份和寿命组合对象。

1. 找出每个角色独立维护的不变量和需要的最小协作能力。避免按字段机械拆类，让协作者反复读写同一份内部状态。
2. 必须共享身份且同生共死的角色，合进同一个大对象，让构造/装配处决定组合方式，客户只接触所需操作。若各部分身份或寿命不同，则用成员/委托表达独立所有者。

例如，一个消息会话可由业务处理、调度、定时三个角色组成。创建入口决定阻塞还是非阻塞，返回同一种会话句柄。业务只能发消息。调度器通过内部的可恢复接口唤醒会话。定时器在会话退出时清理。切换调度方式应只影响装配和调度实现，无需重写消息处理。

### 用非公开多重继承组合内部角色

继承树倒置把各自承担业务的角色组合到同一个对象里。最终对象只装配依赖、选择对外操作，业务规则仍由角色维护。**角色之间需要协作，不代表外部调用者需要把对象转换成任一角色。** 对每个基类分别选择访问级别，尤其注意 `struct` 省略继承访问符时默认公开。

| 需求 | 选择 | 检验方式 |
| --- | --- | --- |
| 组合对象内部需要角色实现 | `private` 继承，按需用 `using` 公开个别操作 | 客户能调用选定的操作，不能隐式转成角色，也不能直接调用内部写操作 |
| 中间装配类需要把角色留给后续派生类使用 | `protected` 继承，把依赖限制在继承层次内 | 派生类能继续装配，普通调用者仍不能直接转换。不要为假想的扩展预留访问权 |
| 客户确实要经由某个基类操作对象 | 单独评估 `public` 继承，验证可替换性 | 能用基类契约解释所有公开行为，其他实现角色继续隐藏 |
| 某部分要独立生存、运行时替换，或仅需调用它的公开方法 | 成员、显式借用或委托 | 独立说明其所有权和替换时机，无需开放继承关系 |

下面的会话按约定只记录最近一次非零结果。客户可以上报执行结果、查询最近失败，但不能绕过执行规则直接改写记录。`Worker` 通过一个内部访问函数获得所需角色，`Session` 在有访问权的位置完成转换。

```cpp
#include <cassert>
#include <optional>
#include <type_traits>

struct FailureLog {
    void record(int code) { last_ = code; }
    std::optional<int> last_failure() const { return last_; }

private:
    std::optional<int> last_;
};

struct Worker {
    void complete(int code) {
        if (code != 0) failure_log().record(code);
    }

protected:
    ~Worker() = default;

private:
    virtual FailureLog& failure_log() = 0;
};

struct Session final : private Worker, private FailureLog {
    using Worker::complete;
    using FailureLog::last_failure;

private:
    FailureLog& failure_log() override { return *this; }
};

static_assert(!std::is_convertible_v<Session&, Worker&>);
static_assert(!std::is_convertible_v<Session&, FailureLog&>);

int main() {
    Session a, b;
    assert(!a.last_failure());
    a.complete(7);
    a.complete(0);
    assert(a.last_failure() == 7);
    assert(!b.last_failure());
}
```

单独尝试 `Session s; s.record(0);`，应因访问受限而编译失败。这里 `protected` 修饰的是析构函数，限制通过基类直接销毁对象。只有写在基类列表中的访问符才决定继承方式。`Session` 已经是 `final`，没有后续装配者，两个实现角色都用 `private`。

已有项目若需要用宏收敛重复的角色访问函数，常见写法如下（少量装配直接写明依赖即可）：

```cpp
#define USE_ROLE(Role)  virtual Role& get_##Role() = 0
#define IMPL_ROLE(Role) Role& get_##Role() override { return *this; }
```

使用这类宏时，把 `USE_ROLE`/`IMPL_ROLE` 放在 `private:` 或 `protected:` 下，检查展开后的访问级别与返回对象寿命；若需要只读访问，补充对应的 `const` 重载，避免用 `const_cast` 返回可变引用。

### 组合时仍要核对的约束

- **构造和销毁。** 角色访问函数可以省去互存引用的装配步骤。示例中的非虚直接基类仍按基类列表顺序构造、逆序析构。等对象完整建立后再开始跨角色调用，退出时先处理在途回调。
- **内存和性能。** 组合对象可以整体放入对象池，成员组合也能做到。对目标平台测量对象大小、分配次数、局部性和实际热点，不能仅凭继承方式推断收益。
- **重复基类。** 先判断重复的角色是否需要独立状态。若需要共享同一份状态，明确唯一所有者，再比较显式委托和虚继承的构造责任。
- **回调与遗留类型。** 内部回调可通过私有继承实现，由对象自己注册。对已有的 C 结构体，优先用显式适配器。即使派生类没有新增数据成员，也不能据此把普通基类对象当成派生对象使用。

## 何时保留直接依赖

把“实例是否唯一”和“如何访问服务”分开。进程级只读事实可以直接查询。若会话配置开始分化、并行测试互相污染，或关闭顺序让回调访问已销毁服务，引入局部所有者或注入所需能力。避免为了替换一处全局读取而传遍整个上下文。

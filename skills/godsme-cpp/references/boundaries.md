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
2. 必须共享身份且同生共死的角色，合进同一个大对象，让构造/装配处决定组合方式，客户只接触所需角色接口。若各部分身份或寿命不同，则用成员/委托表达独立所有者。

例如，一个消息会话可由业务处理、调度、定时三个角色组成。创建入口决定阻塞还是非阻塞，返回同一种会话句柄。业务只能发消息。调度器通过内部的可恢复接口唤醒会话。定时器在会话退出时清理。切换调度方式应只影响装配和调度实现，无需重写消息处理。

### 多角色共享身份时：继承树倒置优于委托

当多个角色共享同一对象身份与寿命，且最终组合对象类**不含自身业务逻辑**（仅做角色装配，不对基类形成白盒耦合）时，**多重继承（继承树倒置）优于委托**：

- **组合与调用更简洁**：无需为每个角色编写转发（Middle Man）或角色 getter，对象自动转为各角色接口；代价是语言上无法阻止客户看见具体角色基类，需靠约定只按抽象角色访问。
- **内存与装配成本更低**：角色间依赖改用纯虚工厂方法（不持有引用成员），无论依赖多少其他角色都只共享一个 `vptr`，消除角色构造顺序问题；每个角色获取函数在对象类只需实现一次（`Once For All`），外部角色也在对象构造时注入一次即可。
- **菱形继承不用 `virtual` 继承**：先避免不合理的菱形；若设计上自然产生，每个角色需要独立副本时就各自保留，需要共享数据时则改用委托。
- **何时改回委托**：角色拥有独立身份或不同生命周期时，或性能剖析确实证明热点处直接引用优于虚函数 getter 时。

```cpp
struct Notifier {
    virtual void notify(int code) = 0;
    virtual ~Notifier() = default;
};

struct Worker {
    void run(int code) { get_notifier().notify(code); }
    virtual ~Worker() = default;

private:
    virtual Notifier& get_notifier() = 0;  // 仅声明依赖，不占引用成员空间
};

struct Logger : Notifier {
    void notify(int code) override { last_code = code; }
    int last_code = 0;
};

struct Session : Worker, Logger {
private:
    Notifier& get_notifier() override { return *this; }  // Once For All
};
```

若代码库里这类角色装配很普遍，可用一对薄宏收敛样板（例如 `#define USE_ROLE(Role) virtual Role& get_##Role() = 0`、`#define IMPL_ROLE(Role) Role& get_##Role() override { return *this; }`）；若需要只读访问，再补充对应的 `const` 重载。

在内存受限的系统中，可以把组合后的大对象作为整体放入对象池，避免为每个小角色单独分配内存并提升数据局部性。选型时在目标平台比较对象大小、分配次数和访问成本。构造和析构期间，避免调用依赖其他角色已就绪的虚函数。

### 私有继承：内部 IS-A，外部隐藏

`private` 继承在外部隐藏了基类关系，但在类内部仍然保有 `IS-A` 关系。它适合以下场景：

- **实现内部回调接口（“越狱”）**：如对象自身 `private` 继承定时器或监听接口并把 `this` 注册给服务，既不污染公开 API，也避免额外派生类或 `friend` 破坏封装。
- **部分暴露接口（反扩展）**：用 `using Base::f;` 复用所需方法，省去机械的委托转发代码。
- **隐藏仅内部协作的角色**：在多角色对象中 `private` 继承内部角色（外部不可见，其他角色仍通过 `USE_ROLE` 获取）。
- **封装遗留 C 结构体**：无权修改共享头文件时，在子系统边界内通过无额外数据的 `private` 继承补充封装方法；若涉及强转跨越边界，须核对布局、严格别名和对象寿命约束。

公开继承要兑现外部可替换性。无论公有还是私有继承，都要检查回调注册时对象是否已构造完、注销后是否仍有在途回调，以及重复基类和销毁顺序的影响。

## 何时保留直接依赖

把“实例是否唯一”和“如何访问服务”分开。进程级只读事实可以直接查询。若会话配置开始分化、并行测试互相污染，或关闭顺序让回调访问已销毁服务，引入局部所有者或注入所需能力。避免为了替换一处全局读取而传遍整个上下文。

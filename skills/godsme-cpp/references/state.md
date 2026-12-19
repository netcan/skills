# 状态归属与隐藏依赖

## 用寿命和共享范围定位问题

对同一份数据，分别设想换一个请求、连接、租户、工作线程或进程。在哪个边界之前应当保留历史，跨过哪个边界就应该重新开始？再从调用点追到实际读写的存储，核对两者是否一致。

例如，连接上的最后一个序号在重连后应清空，同一服务下的累计包数在重连后应保留。两份数据即使总在同一个函数中更新，也有不同的所有者。

| 看到的实现 | 要检验的假设 | 最小改法 |
|---|---|---|
| 文件作用域的 `g_config` 或匿名命名空间里的可变表 | 同一进程能否同时运行两套配置？限制名字可见性仍会共享存储 | 启动时构造配置。仅需一个值时传该值，需要稳定版本时传只读快照 |
| 函数内可变 `static`、类的静态成员 | 新实例是否会继承旧实例的历史？局部静态对象的初始化保护不覆盖后续读写 | 临时结果放回局部变量，跨调用历史交给所属实例 |
| `thread_local` 当前用户或任务 | 线程池会复用工作线程，任务也可能跨线程恢复 | 用户和任务信息随请求传递。只需线程隔离的临时缓冲区可保留，检查重入和内存上限 |
| `Singleton::instance()` 或 `GlobalContext::get()` | 业务真的要求唯一实例吗？每个调用者都需要自己找到它吗？ | 在入口构造一次，把调用者确实需要的对象或函数传进去 |
| 全局缓存或互斥锁 | 缓存键能区分租户和配置版本吗？所有读写是否遵循同一协议？ | 把缓存、失效规则和同步放在同一所有者内，公开能维护一致性的操作 |

## 让接口暴露真正的依赖

- 只用一次的输入，例如当前时刻，可直接传值。持续使用的连接池等服务由应用或会话持有，使用者可借用具体对象。只有确有替换需求时才引入抽象接口。
- 若一串中间函数只是转传同一个参数，检查能否在靠近调用处组装操作，或把行为移到拥有数据的对象。不要用统一的服务查找器掩盖传递成本。
- 保留外部 ABI 或回调签名时，优先使用已有的用户数据参数或回调对象。没有上下文入口且只能注册一个回调时，把必要的全局桥接限制在适配层，明确注册冲突、注销、在途回调和销毁顺序。
- 区分“只创建一份”和“允许任意代码访问”。只读常量表可直接共享。对公开的 `const` 指针或句柄，继续追到被指对象。只读句柄仍可能修改共享对象。
- 评审时报告可复现的串扰、生命周期错误或缺失的同步契约。不要仅凭 `g_` 前缀判错，也不要为消除前缀改写无关模块。

## 并发与可变性：优先 Shared Nothing，而非强制不可变

对 C++ 这类严格求值语言，并发真正需要的是 **Shared Nothing**，而不是处处付出拷贝与分配代价的不可变数据结构。

- **线程间通过消息通信共享状态**：与其让多线程共享同一可变对象再靠复杂锁协调，不如让每个对象/执行单元独占内部可变状态，跨线程通过消息传递数据或所有权（`Do not communicate by sharing memory; instead, share memory by communicating`）。
- **局部可变状态无害且更快**：函数内栈上局部变量被各线程天然隔离，原地修改不破坏引用透明性与线程安全；状态密集型算法无需为了形式上的“纯函数”强行构造不可变副本。
- **递归与迭代按场景选**：不要教条排斥循环；更贴近问题且满足栈深与性能约束的写法优先。

## 每条连接独立去重，每个服务共享统计

假定一条连接内的序号严格递增，首个序号可以为零，重连会建立新对象。下面的写法让所有连接共用同一段历史。

```text
std::optional<Seq> g_last;
bool accept(Seq n) {
    if (g_last && n <= *g_last) return false;
    g_last = n;
    return true;
}
```

连接 A 收到 7 后，连接 B 的第一个 0 会被误拒。把变量移进函数并加上 `static` 会保留相同的问题。即使加锁，这个串行反例也成立。

下面让连接拥有自己的序号，服务在创建连接时提供统计对象。示例假定同一服务的调用串行执行。统计对象先创建、后销毁。

```cpp
#include <cassert>
#include <cstdint>
#include <optional>

using Seq = std::uint64_t;
struct Stats { std::uint64_t accepted = 0; };

struct Connection {
    explicit Connection(Stats& stats) : stats_(stats) {}
    Connection(const Connection&) = delete;
    Connection& operator=(const Connection&) = delete;

    bool accept(Seq n) {
        if (last_ && n <= *last_) return false;
        last_ = n;
        ++stats_.accepted;
        return true;
    }

private:
    Stats& stats_;
    std::optional<Seq> last_;
};

int main() {
    Stats service, other_service;
    {
        Connection a{service}, b{service}, c{other_service};
        bool first = a.accept(7);
        bool independent = b.accept(0);
        bool duplicate = a.accept(7);
        bool other = c.accept(0);
        assert(first && independent && !duplicate && other);
        assert(service.accepted == 2 && other_service.accepted == 1);
    }

    Connection reconnected{service};
    bool restarted = reconnected.accept(0);
    assert(restarted && service.accepted == 3);
    assert(other_service.accepted == 1);
}
```

这里在同一线程交错执行，能发现函数静态变量和线程局部变量造成的串扰。若多个线程分别处理不同连接，共享统计也必须同步。若同一连接可被并发调用，还要串行化检查与更新序号的整个操作。仅把计数器换成原子变量无法保证去重正确。

## 真正需要进程级状态时

判断单例或全局访问的尺子是**稳定性**而非形式教条：耦合的根源不在“全局”或“唯一”，而在暴露了不稳定的实现细节、职责膨胀成上帝类，或实例数未来可能从 1 变为 N。若服务本身单一职责、API 稳定且本质上进程唯一（例如日志），强行层层依赖注入反而增加复杂度和指针开销，需权衡得失。确需进程级单例时，优先用局部静态对象返回引用（`static Foo& instance()`），避免动态分配失败和调用端判空；先说清共享它解决的实际需求（例如外部库只允许进程级初始化一次），然后检查三件事。

1. 谁负责初始化和失败处理？并发首次调用能否看到半初始化的状态？
2. 哪些读写需要一起生效？选择串行执行器、锁或满足该契约的原子操作。测试两个独立使用者是否恰好共享预期的部分。
3. 退出时先停止接收新任务，再取消或等待在途工作，最后释放依赖。验证迟到回调和重复关闭。若协议只允许初始化一次，使用独立进程隔离相关测试，避免加入仅供测试重置的全局后门。

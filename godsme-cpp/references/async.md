# 把业务流程、状态和执行上下文分开

## 先写两条轨迹

画最短的成功路径和一条打断它的路径。标记事件由谁产生、在哪个执行上下文修改什么状态、谁保有数据、失败时谁撤销。业务重点是按步骤达成目标时，让步骤顺序直接可读。重点是某状态允许哪些事件时，优先显式状态和转移。几条普通函数调用能表达的流程无需引擎。

例如“校验 → 等待批准 → 写入”。同步步骤成功就推进，等待时保存当前步骤并交还控制。只把匹配当前请求的批准交给等待步骤，完成后继续。校验失败、等待中取消、完成后重复批准，都不能执行额外写入。若多种流程都有这些语义，集中处理推进逻辑，让步骤自身只负责业务。结构在编译期固定时可以展开嵌套的顺序步骤，前提是不会丢失局部的取消和清理边界。

区分暂停、无关事件、业务失败、请求停止和强制终止。用测试确认哪些事件被忽略、哪些应报告协议错误。参考事务调度协议，明确区分两类终止：

- **协作式停止（如 `stop(...)`）**：转入停止中状态（如 `STOPPING`），允许在途子步骤继续接收必要事件并完成清理（仍可返回“继续等待”），最终按停止原因收尾。
- **强制终止（如 `kill(...)`）**：立即清理并直接进入终态（如 `DONE`），不等待异步回报；进入终态后再收到推进事件应报告协议错误，与运行中忽略无关事件区分。

若每个执行单元能独占自己的状态，可用 [Shared Nothing](state.md) 和消息通信。若消息携带指向共享数据的指针或视图，仍要验证底层对象的寿命和同步。高频事件路径若为了性能有意保留重复，用同一份行为测试约束两条路径，再用相同输入测吞吐和尾延迟。

## 跟踪一次可能超时的等待

1. 注册普通等待和带超时的等待时，共享注册逻辑。计时器是附加策略。若先注册处理器再启动计时器，第二步失败要能撤回注册，或按公开协议报告降级。
2. 标出执行上下文。可以让计时线程只投递带请求编号的事件，让所属执行器串行裁决结果、超时和取消。若工作线程必须直接裁决，锁内完成状态和载荷交接，锁外通知。单个原子标志不能自动保护普通载荷、观察者队列或并发提交。
3. 分开考虑决定结果、撤销注册、执行回调。先移除旧等待再通知，防止回调重入时误删新请求。检查事件投递失败、邮箱关闭和已经排队的任务。弱引用仅保护它指向的对象，检查其他捕获的 `this` 和引用。重复回调还需检查第一次调用后捕获值是否已被移走。
4. 若结果借用消息体，证明最后一次读取发生在消息销毁之前。无法证明时交付拥有数据的值或能保持有效的句柄。

## 用可控制的顺序验证

下面只处理单线程串行事件，约定最先处理的匹配事件获胜。每次注册使用新编号，并且同时只允许一个等待。若业务按真实截止时刻裁决，需在接收结果时核对时间，不能只看事件顺序。

```cpp
#include <cassert>
#include <functional>
#include <utility>

enum class Outcome { done, timeout, cancelled };

struct Wait {
    bool start(unsigned id, std::function<void(Outcome)> callback) {
        if (notify_ || !callback) return false;
        id_ = id;
        notify_ = std::move(callback);
        return true;
    }

    bool finish(unsigned id, Outcome result) {
        if (!notify_ || id != id_) return false;
        auto callback = std::exchange(notify_, nullptr);
        callback(result);
        return true;
    }

private:
    unsigned id_ = 0;
    std::function<void(Outcome)> notify_;
};

int main() {
    Wait w;
    int calls = 0;
    auto second = [&](Outcome r) { ++calls; assert(r == Outcome::timeout); };
    auto first = [&](Outcome r) {
        ++calls;
        assert(r == Outcome::done);
        bool started = w.start(2, second);
        assert(started);
    };
    bool started = w.start(1, first);
    assert(started);
    bool completed = w.finish(1, Outcome::done);
    assert(completed && calls == 1);
    bool stale = w.finish(1, Outcome::timeout);
    assert(!stale && calls == 1);
    bool timed_out = w.finish(2, Outcome::timeout);
    bool late = w.finish(2, Outcome::done);
    assert(timed_out && !late && calls == 2);
}
```

示例将回调从等待对象中移出，通知前注册槽已经为空。若旧事件仍可能到达，编号不能被复用。生产代码还应定义编号回绕、销毁时的取消责任和回调抛错后的处理。

| 追加的测试顺序 | 观察点 |
|---|---|
| 注册 → 取消 → 结果 | 取消语义符合协议，迟到结果不触发第二次通知 |
| 注册成功 → 计时或投递失败 | 错误可见，无孤立回调或永远等待的句柄 |
| 析构 → 已排队回调 | 不访问失效对象，资源只清理一次 |
| 两个线程同时提交 | 载荷与结果匹配，无数据竞争，回调允许重入 |

优先用假时钟、屏障或手动推进事件。顺序测试只说明这些交错下的行为。存在真实共享写入时，在支持的平台用并发压力测试和 ThreadSanitizer 补充验证。

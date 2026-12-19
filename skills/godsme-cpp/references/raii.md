# RAII 与成对操作

## 从调用方欠下的清理责任入手

遇到两个看似配对的函数，先问一句。第一个调用成功后，如果此处立即返回，必须补做什么？若答案是释放、解锁、注销或恢复原状态，尽量让对象持有这份责任。若只是取得范围两端，例如迭代器 `begin()/end()`，保留原接口。

| 底层协议 | C++ 调用端优先使用 | 关键约束 |
|---|---|---|
| 锁定与解锁 | `std::lock_guard`、`std::scoped_lock`，需延迟加锁或显式解锁时用 `std::unique_lock` | 缩小临界区，检查锁内的外部回调和挂起点 |
| 创建与销毁、打开与关闭 | 容器、文件流、带匹配删除器的 `std::unique_ptr` 或专用句柄 | 分清拥有和借用。不能用默认的 `delete` 释放 C 库分配的资源 |
| 开始与结束、压栈与出栈 | 具名的作用域守卫 | 只在成功开始后结束，嵌套时逆序退出 |
| 临时启用、替换当前值 | 进入时保存旧值，离开时恢复 | 进入前可能已经启用，退出时直接禁用会破坏外层状态 |
| 注册与注销、启动与停止 | 外层对象持有订阅或运行句柄 | 注销后仍可能有在途回调。明确等待、取消和线程要求 |
| 提交、刷新或关闭可能失败 | 显式返回结果的操作，析构负责协议允许的兜底清理 | 区分失败后仍持有资源、已被消耗、结果未知三种情况 |

只在一处需要短小的退出动作，可用项目已有的作用域工具，或在标准库支持时用 C++23 的 `std::scope_exit`（`<scope>`）。给守卫起名字，确认它捕获的对象活得更久。若同一种配对多处出现，把协议封装成类型，避免让每个调用者重复注册清理。

## 把必须记住的 end 收回实现

反例中，新增一个返回点或让 `draw()` 抛异常都会漏掉结束动作。

```text
trace.begin();
if (!ready) return;
draw();
trace.end();
```

下面用嵌套深度模拟跟踪区间。入口返回守卫，调用者只负责选择作用域。外部库若固定提供 C 接口，可在守卫构造和析构中调用其原始函数，保留底层 ABI。

```cpp
#include <cassert>
#include <stdexcept>
#include <type_traits>

struct Trace {
    struct Section {
        Section(const Section&) = delete;
        Section& operator=(const Section&) = delete;
        Section(Section&&) = delete;
        Section& operator=(Section&&) = delete;
        ~Section() noexcept { --owner_.depth_; }

    private:
        friend struct Trace;
        explicit Section(Trace& owner) noexcept : owner_(owner) {
            ++owner_.depth_;
        }

        Trace& owner_;
    };

    Trace() = default;
    Trace(const Trace&) = delete;
    Trace& operator=(const Trace&) = delete;
    [[nodiscard]] Section begin_section() & noexcept { return Section{*this}; }
    int depth() const noexcept { return depth_; }

private:
    int depth_ = 0;
};

void render(Trace& trace, bool ready, bool fail) {
    auto section = trace.begin_section();
    if (!ready) return;
    if (fail) throw std::runtime_error("draw");
}

int main() {
    static_assert(!std::is_copy_constructible_v<Trace::Section>);
    static_assert(!std::is_move_constructible_v<Trace::Section>);
    Trace trace;
    {
        auto outer = trace.begin_section();
        assert(trace.depth() == 1);
        render(trace, true, false);
        assert(trace.depth() == 1);
        render(trace, false, false);
        assert(trace.depth() == 1);
        try {
            render(trace, true, true);
            assert(false);
        } catch (const std::runtime_error&) {
            assert(trace.depth() == 1);
        }
    }
    assert(trace.depth() == 0);
}
```

C++17 的同类型纯右值可以直接构造返回对象，因而这个守卫可以禁止移动。成员函数的 `&` 限定避免从临时 `Trace` 借用。调用者仍需让 `Trace` 活得比守卫久。`[[nodiscard]]` 能提示直接丢弃返回值的误用，但无法保证作用域选得正确。若项目禁止异常，保留提前返回测试，用错误码模拟失败。

## 让提交结果可见，让未提交的事务自动回滚

下面的模拟连接有明确的契约。开始失败没有资源需要释放。提交成功结束事务。提交失败仍允许回滚，回滚不会抛异常。一个连接同时只允许一个事务。真实接口若有不同契约，按其实际结果决定是否仍有清理责任。

```cpp
#include <cassert>
#include <optional>
#include <type_traits>
#include <utility>

struct Db {
    bool active = false;
    bool allow_commit = true;
    int commits = 0;
    int rollbacks = 0;

    bool begin() noexcept {
        if (active) return false;
        active = true;
        return true;
    }
    bool commit() noexcept {
        assert(active);
        if (!allow_commit) return false;
        active = false;
        ++commits;
        return true;
    }
    void rollback() noexcept {
        assert(active);
        active = false;
        ++rollbacks;
    }
};

struct Transaction {
    [[nodiscard]] static std::optional<Transaction> start(Db& db) noexcept {
        if (!db.begin()) return std::nullopt;
        return Transaction{db};
    }

    Transaction(const Transaction&) = delete;
    Transaction& operator=(const Transaction&) = delete;
    Transaction(Transaction&& other) noexcept
        : db_(std::exchange(other.db_, nullptr)) {}
    Transaction& operator=(Transaction&&) = delete;

    [[nodiscard]] bool commit() noexcept {
        if (!db_ || !db_->commit()) return false;
        db_ = nullptr;
        return true;
    }
    ~Transaction() noexcept {
        if (db_) db_->rollback();
    }

private:
    explicit Transaction(Db& db) noexcept : db_(&db) {}

    Db* db_;
};

bool save(Db& db, bool valid) {
    auto tx = Transaction::start(db);
    if (!tx || !valid) return false;
    return tx->commit();
}

int main() {
    static_assert(!std::is_copy_constructible_v<Transaction>);
    static_assert(std::is_nothrow_move_constructible_v<Transaction>);
    Db db;
    bool ok = save(db, false);
    assert(!ok && !db.active && db.rollbacks == 1);
    db.allow_commit = false;
    ok = save(db, true);
    assert(!ok && !db.active && db.rollbacks == 2 && db.commits == 0);
    db.allow_commit = true;
    {
        auto original = Transaction::start(db);
        assert(original);
        auto rejected = Transaction::start(db);
        assert(!rejected && db.active && db.rollbacks == 2);
        Transaction owner{std::move(*original)};
        original.reset();
        assert(db.active && db.rollbacks == 2);
        ok = owner.commit();
        assert(ok);
        ok = owner.commit();
        assert(!ok);
    }
    assert(!db.active && db.commits == 1 && db.rollbacks == 2);
}
```

- 先完成能失败的获取，随即把责任交给不会抛出的守卫。若构造中途抛出，未构造完成的对象不会执行自己的析构。用已构造的 RAII 成员逐项接管资源。
- 独占责任默认禁拷贝。确实需要转移时，使源对象立即放弃清理责任。若允许移动赋值，还要定义怎样处置目标原有资源。这里直接禁用移动赋值。
- 不能只靠是否有异常决定回滚。错误码和提前返回也可能表示失败。析构不能替调用者报告提交结果。若回滚失败需要上报，提供显式操作和符合项目错误策略的非抛出兜底。
- 生命周期跨作用域时，把令牌交给真正的所有者。例如异步请求由请求对象持有订阅，不能让发起函数返回时的局部守卫立刻注销。若完成动作必须异步等待，提供显式完成路径，并定义析构时允许的取消行为。

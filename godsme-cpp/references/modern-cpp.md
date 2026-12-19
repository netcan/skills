# Modern C++ 编码与兼容边界

袁英杰本人倾向采用最新 C++ 特性（其公开项目也随编译器支持从 C++11 演进到 C++17、C++20）。本技能把 **C++17** 选作默认工程基线。判断改写是否值得，先问能否让接口更难误用、让资源责任更清楚，或让编译器检查原来只能靠约定保证的条件。

## 先确认目标能用什么

- 新项目或独立示例从 C++17 起步。已有工程检查具体构建目标、编译命令、最低支持版本和 CI。公共头文件还要考虑使用它的下游目标。不要只看本机编译器版本。
- 语言模式和标准库能力分别确认。目标支持 C++20/23 时，若能更直接地表达约束（如 `std::span`、Concepts、`std::expected`、`std::scope_exit`），优先按需采用。但在仅支持 C++17 的环境不要直接使用这些更高版本设施；需要跨版本时优先复用项目已有设施。
- 已有目标低于 C++17 时，按项目契约交付兼容改动。若用户明确要求升级，核对依赖、下游和构建矩阵。局部功能不应顺带改变整仓编译选项。

## 把约定转换成类型和操作

下表针对普通业务代码。审查时指出具体风险，改动集中在当前任务触及的行为。

| 发现的写法 | 优先表达 | 必须核对 |
| --- | --- | --- |
| `NULL`、整数零表示空指针，必需输入层层判空 | 空指针用 `nullptr`，必需借用用 `T&` 或 `const T&` | 边界先验证输入。允许缺失的非拥有关系可以用指针。引用本身不延长所有者寿命 |
| C 风格强转 `(T)x` | 先消除类型错配，确需转换时用意图明确的具名转换 | `static_cast` 不负责检查数值范围。符号、溢出、精度和对象实际类型需另行验证 |
| `malloc/free`、裸拥有指针、手写 `new/delete` | 默认用值、容器和 RAII，独占堆对象按需用 `std::make_unique` | 让分配与释放方式匹配。不要仅为避免裸指针就引入共享所有权 |
| C 数组、裸缓冲区加长度 | 固定长度用 `std::array`，动态拥有用 `std::vector`，借用连续序列可用项目视图或 C++20 的 `std::span` | 区分容量和有效长度。对二进制内容可用 `std::byte`。检查扩容、对齐和失效条件 |
| 手动拼接字符数组、靠末尾零字符确定长度 | 拥有文本用 `std::string`，同步只读借用用 `std::string_view` | 视图未必以零结尾，可能含内嵌零。传给只接受 C 字符串的函数前明确转换和截断策略 |
| `memset` 清对象、`memcpy` 复制业务对象 | 构造、成员初始化、复制或移动，批量填充用 `fill` | 原始字节复制需核对类型、对象寿命、长度和重叠。对象内存布局不能直接当可移植协议 |
| 常量宏、函数式宏、无作用域枚举 | `constexpr`、普通函数、模板、`enum class` | 头文件中的共享常量按需用 `inline constexpr`。**仅在 C++ 语言本身无法表达时使用宏**（如声明式 DSL、角色样板 `USE_ROLE`/`IMPL_ROLE` 见[接口、容器与角色](boundaries.md)、测试宏、条件编译和平台适配），并封装在库或适配层 |
| 哨兵值、状态码加多个出参、`void*` 业务载荷 | 返回具名结果。正常缺失用 `std::optional`，有限异构状态用 `std::variant` 和 `std::visit` | 如果调用者需要按原因恢复，就保留错误信息。对固定 ABI 或调用方提供的存储，明确写入数量和失败语义 |

`struct`、自由函数、普通循环和非拥有指针都有合理用途。若简单函数就能完整表达业务，不必增加类层次或模板。不要为了换语法而改变原接口的所有权、出错方式或性能契约。

在性能、空间或实时性受限的系统中（如电信与嵌入式场景），还要同步考虑**尽早失败**与零异常约束：可能禁止异常和 RTTI（改用状态码、结果类型、`std::optional` 或 `std::expected`），并按规格预分配或使用对象池来避免运行期动态分配失败和碎片；底层内存池与侵入式类型擦除确需 `placement new` 或 `reinterpret_cast` 时，同样收口在基础设施层并验证对齐、寿命与析构次数。

## 从文本解析下载服务器端口

假设配置只接受完整的十进制数字串，允许前导零，范围是 1 到 65535。调用者只关心有没有合法端口。下面的接口要求调用者准备输出对象，并假定输入以零结尾。

```text
int parse_port(const char* text, int* out);
```

若实现用 `atoi`，输入 `"80x"` 可能被当成 80。把参数改成视图之后，还必须确保解析只读取视图所覆盖的字符。下面的测试同时验证了两点。

```cpp
#include <cassert>
#include <charconv>
#include <cstdint>
#include <optional>
#include <string_view>
#include <system_error>

[[nodiscard]] std::optional<std::uint16_t> parse_port(std::string_view text) {
    if (text.empty()) return std::nullopt;

    std::uint16_t port{};
    const auto last = text.data() + text.size();
    const auto [end, error] = std::from_chars(text.data(), last, port, 10);
    if (error != std::errc{} || end != last || port == 0)
        return std::nullopt;
    return port;
}

int main() {
    using namespace std::string_view_literals;
    assert(parse_port("1") == 1);
    assert(parse_port("0080") == 80);
    assert(parse_port("65535") == 65535);
    assert(!parse_port({}));
    assert(!parse_port("0"));
    assert(!parse_port("65536"));
    assert(!parse_port("-1"));
    assert(!parse_port("+80"));
    assert(!parse_port(" 80"));
    assert(!parse_port("80x"));
    assert(!parse_port("80\0x"sv));

    constexpr auto digits = "8080"sv;
    assert(parse_port(digits.substr(0, 2)) == 80);
}
```

直接解析到目标整数类型，可以在转换处检查溢出。只查错误码会放过合法前缀后面的垃圾字符。只查结束位置会漏掉越界。这里的端口范围是业务约定，若另一个接口允许用零表示自动选端口，就要调整该规则。

### 保留 C 接口时

假如旧调用者必须继续使用上面的签名，把它保留在边界。先校验两个指针，确认输入满足以零结尾的前提，再调用 `parse_port`。仅在成功时写入输出并映射到原有状态码。若调用方能提供长度，按长度构造视图。只有裸指针时无法安全推断任意缓冲区的长度。

同理，C 库返回的资源要在获取后交给匹配释放函数的 RAII 对象。C 回调要求的上下文指针留在注册与回调适配处，核实注销后是否仍有在途调用。避免异常越过不支持 C++ 异常的调用边界。

## 按需要选择现代特性

- 解包有清晰语义的结果时用结构化绑定。明确要复制还是借用。重要返回值用 `[[nodiscard]]`，调用点仍需处理失败。
- 编译期分支用 `if constexpr`，参数包归约可用折叠表达式。推导能去掉重复类型信息时考虑类模板实参推导，检查结果类型和寿命。
- 目标支持 C++20/23 时，可用 Concepts/`requires` 代替复杂 SFINAE、用 `std::span` 代替指针加长度、在无歧义处使用指定初始化器、用 `std::expected` 表达值或错误。
- 已有通用调用需求时，`std::invoke` 可统一可调用对象和成员指针，`std::apply` 可展开元组。一个普通调用已经足够时就保持原样。
- 涉及资源、借用或多态/泛型约束时，分别参阅 [RAII](raii.md)、[对象语义](objects.md) 和 [多态与泛型](polymorphism.md)。

## 验证改动

先按项目原有构建方式验证。对独立示例，可在支持这些选项的 Clang 或 GCC 上追加以下检查。

```sh
c++ -std=c++17 -Wall -Wextra -Wpedantic -Wold-style-cast -Wzero-as-null-pointer-constant example.cpp -o example
./example
```

只把这些选项用于支持它们的目标。检查新诊断和实际边界行为。若有 C 兼容入口，追加原调用方式的回归测试，覆盖失败时输出是否保持不变、重复释放和借用失效等相关风险。

# godsme-cpp

一个用于 C++ 开发、重构和代码审查的 Codex 技能。

[阅读技能说明与设计原则](skills/godsme-cpp/SKILL.md) · [浏览专题与 C++ 示例](skills/godsme-cpp/references/)

## 使用

安装后，在新的 Codex 会话中输入类似这样的请求。

```text
$godsme-cpp 审查当前 diff，指出最容易误用的接口，给出触发问题的调用和最小修复。
```

使用 DeepSeek 等模型时，若宿主工具只支持自定义指令，可将 [SKILL.md](skills/godsme-cpp/SKILL.md) 的正文放入项目指令，再按需附上其中链接的参考文件。

## 本地安装与维护

在 macOS 或 Linux 上，首次安装可将技能目录链接到 Codex。若目标位置已有同名技能，先核对已有内容。

```sh
git clone https://github.com/netcan/godsme-cpp.git
cd godsme-cpp
skills_dir="${CODEX_HOME:-$HOME/.codex}/skills"
mkdir -p "$skills_dir"
target="$skills_dir/godsme-cpp"
if [ ! -e "$target" ] && [ ! -L "$target" ]; then
    ln -s "$(pwd)/skills/godsme-cpp" "$target"
fi
```

链接指向本地工作区。直接编辑 `skills/godsme-cpp/`，在新会话中试用。移动仓库时需要更新链接。若不使用符号链接，也可单独复制这个目录，技能运行无需联网。

在仓库根目录执行以下命令，从已提交的版本生成独立技能包。

```sh
git archive --format=zip --output=../godsme-cpp.zip HEAD:skills godsme-cpp
```

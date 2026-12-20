# netcan/skills

个人维护的 Codex 技能集合。每个技能都位于 `<技能名>/`，可单独安装和使用。

| 技能 | 用途 | 参考 |
| --- | --- | --- |
| [godsme-cpp](godsme-cpp/SKILL.md) | C++ 开发、重构和代码审查 | [专题与 C++ 示例](godsme-cpp/references/) |
| [rsi-docs](rsi-docs/SKILL.md) | 通过文档检索、跨仓核验和经验复用支持 Agent 递归自我改善（RSI） | [核验流程](rsi-docs/references/) · [模板](rsi-docs/assets/) |

## 使用

安装后，可在新的 Codex 会话中直接调用。

```text
$godsme-cpp 审查当前 diff，指出最容易误用的接口，给出触发问题的调用和最小修复。
$rsi-docs 查一下回放时间戳的设计记录，核对两个仓库的当前实现，只报告差异。
$rsi-docs 把已验证的取舍更新到现有主题，未确认的原因单独记入取证记录。
```

使用 DeepSeek 等模型时，若宿主工具只支持自定义指令，可将对应技能的 `SKILL.md` 正文放入项目指令，再按需附上其中链接的参考文件。

## 本地安装与维护

在 macOS 或 Linux 上，可将技能目录链接到 Codex。下面安装两项技能，只需一项时在循环中保留相应名称。已有同名文件或链接时跳过。

```sh
git clone https://github.com/netcan/skills.git
cd skills
skills_dir="${CODEX_HOME:-$HOME/.codex}/skills"
mkdir -p "$skills_dir"
for skill in godsme-cpp rsi-docs; do
    target="$skills_dir/$skill"
    if [ ! -e "$target" ] && [ ! -L "$target" ]; then
        ln -s "$(pwd)/$skill" "$target"
    fi
done
```

链接指向本地工作区。直接编辑对应技能目录，在新会话中试用。移动仓库时需要更新链接。若不使用符号链接，也可单独复制这个目录，技能运行无需联网。

安装 `rsi-docs` 不会创建文档仓。默认路径为 `~/docs`，可通过项目配置或环境变量 `SOFTWARE_DOCS_ROOT` 指定其他位置。辅助脚本仅需 Python 3.9+ 和 Git。

要让 Agent 在日常开发中主动维护文档仓，可在项目或全局 `AGENTS.md` 中加入这条指令。

> 开发、修复、重构、排障和实验时主动使用 `$rsi-docs`。开始前检索并核验已有知识，结束前对照改动和验证结果，主动修正过期结论、按需回写可复用经验。纯查询和只读审查不写入。

在仓库根目录执行对应命令，从已提交的版本生成独立技能包。

```sh
git archive --format=zip --output=../godsme-cpp.zip HEAD godsme-cpp
git archive --format=zip --output=../rsi-docs.zip HEAD rsi-docs
```

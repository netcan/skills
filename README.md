# netcan/skills

个人维护的 Codex 技能集合。每个技能都位于 `<技能名>/`，可单独安装和使用。

| 技能 | 用途 | 参考 |
| --- | --- | --- |
| [godsme-cpp](godsme-cpp/SKILL.md) | C++ 开发、重构和代码审查 | [专题与 C++ 示例](godsme-cpp/references/) |
| [software-docs](software-docs/SKILL.md) | 检索和维护本地软件文档、核对跨仓版本、沉淀验证经验 | [核验流程](software-docs/references/) · [模板](software-docs/assets/) |

## 使用

安装后，在新的 Codex 会话中按需调用。

```text
$godsme-cpp 审查当前 diff，指出最容易误用的接口，给出触发问题的调用和最小修复。
$software-docs 查一下回放时间戳的设计记录，核对两个仓库的当前实现，只报告差异。
$software-docs 把已验证的取舍更新到现有主题，未确认的原因单独记入取证记录。
```

使用 DeepSeek 等模型时，若宿主工具只支持自定义指令，可将对应技能的 `SKILL.md` 正文放入项目指令，再按需附上其中链接的参考文件。

## 本地安装与维护

在 macOS 或 Linux 上，可将技能目录链接到 Codex。下面安装两项技能，只需一项时在循环中保留相应名称。已有同名文件或链接时跳过。

```sh
git clone https://github.com/netcan/skills.git
cd skills
skills_dir="${CODEX_HOME:-$HOME/.codex}/skills"
mkdir -p "$skills_dir"
for skill in godsme-cpp software-docs; do
    target="$skills_dir/$skill"
    if [ ! -e "$target" ] && [ ! -L "$target" ]; then
        ln -s "$(pwd)/$skill" "$target"
    fi
done
```

链接指向本地工作区。直接编辑对应技能目录，在新会话中试用。移动仓库时需要更新链接。若不使用符号链接，也可单独复制这个目录，技能运行无需联网。

安装 `software-docs` 不会创建文档仓。首次使用时可以指定已有文档仓路径，或确认初始化位置。辅助脚本仅需 Python 3.9+ 和 Git。

在仓库根目录执行对应命令，从已提交的版本生成独立技能包。

```sh
git archive --format=zip --output=../godsme-cpp.zip HEAD godsme-cpp
git archive --format=zip --output=../software-docs.zip HEAD software-docs
```

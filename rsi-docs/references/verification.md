# 来源、有效性和验证

## 先写清结论适用的版本

核心文档在正文前放 YAML 元数据。按来源逐项记录，单仓也使用 `sources` 数组。下面是演示数据，使用时换成核实过的版本组合。

```yaml
---
title: 相机回放的时间戳与帧顺序
status: active
verified_at: 2026-12-20
tags: [camera, replay, timestamp]
sources:
  - repo: camera-service
    branch: main
    commit: "abc1234"
    paths: [src/replay/, tests/replay/]
  - repo: camera-driver
    branch: develop
    commit: "def5678"
    paths: [src/capture/]
---
```

- 用稳定且可区分同名项目的标识，避免带凭据的 URL。每项 `paths` 是代码仓内的相对路径，包含相关测试和构建配置。正文配上关键符号。分支用于定位，提交 ID 用于复现，优先记录完整哈希。分离 HEAD 时可省略 `branch`。
- `active` 只覆盖已核实的范围。`unverified` 记录待确认事项，未核实时省略 `verified_at`。`archived` 记录历史。日期是实际核验日期。若只检查了一节，单独注明该节的证据，别让整篇看起来刚验证过。
- 不同分支或版本组合结论不同时，按适用条件分节或拆文档，相互链接。不能用 A 分支静默覆盖 B 分支。仅涉及外部规范时可省去代码来源，写明协议、版本和条款。

## 逐仓核对

先将稳定仓库标识对应到用户提供的本地检出目录，核对根目录、项目身份和分支。不要根据文档自动下载仓库或切换用户工作区。每项来源分别运行[检查工具](../scripts/doc_repo.py)。从技能目录执行，参数来自所选文档，路径换为实际路径。

```sh
python3 scripts/doc_repo.py check /work/camera-service abc1234 --branch main --path src/replay/ --path tests/replay/
python3 scripts/doc_repo.py check /work/camera-driver def5678 --branch develop --path src/capture/
```

工具只读 Git 元数据和路径差异，不解析 YAML，不推断业务结论。省略 `--path` 检查全仓。路径使用正斜线，按字面匹配。逐次保存或查看输出，单仓需要复核时仍继续检查其余来源。

| 退出码 | 含义 | 下一步 |
| --- | --- | --- |
| 0 · `no-diff` | 所查范围未发现差异 | 检查范围外依赖、构建产物、设备、输入和协议是否变化 |
| 1 · `review` | 路径变化、记录提交不是当前祖先，或指定了 `--branch` 但当前分支不匹配（含分离 HEAD） | 阅读相关差异，核对符号和行为。未指定 `--branch` 且分离 HEAD 恰好位于记录提交且无差异时返回 0。未能确认祖先关系时也按需复核 |
| 2 · `unavailable` 或参数错误 | 仓库、对象、路径或工具不可用（含 `--path` 在记录提交尚不存在） | 检查路径映射、浅克隆、缺失提交、路径拼写（或是否为后来新增）和参数，说明缺口。不能据此判定已过期或仍有效 |

输出中的 `committed` 比较锚点和当前 HEAD，`staged` 比较 HEAD 和索引，`unstaged` 比较索引和工作区，`untracked` 列出未被忽略的新文件。忽略的生成物、外部依赖、其他目录和真实部署情况需要另查。源仓只有部分可用时，只确认能核实的部分。

没有 Python 时在各代码仓根目录执行等价检查。把演示提交和路径换成实际值。

```sh
git status --short --branch --untracked-files=all
git rev-parse HEAD
git merge-base --is-ancestor abc1234 HEAD
git --literal-pathspecs diff --name-status abc1234 HEAD -- src/replay/ tests/replay/
git --literal-pathspecs diff --cached --name-status HEAD -- src/replay/ tests/replay/
git --literal-pathspecs diff --name-status -- src/replay/ tests/replay/
```

若验证依赖未提交代码，注明基准提交、相关改动和实际输入。不要把工作区结果归给干净的 HEAD。提交后核对最终变更与测试时的差异，必要时重跑。

## 依据问题选证据

| 要回答的问题 | 应查依据 |
| --- | --- |
| 当前实现 | 指定版本的源文件、关键符号、构建开关和实际工作区 |
| 预期行为 | 已确认的需求、协议版本、适用条款和验收条件 |
| 运行事实 | 具体版本组合、环境、输入、回放或设备日志 |
| 设计动机 | 当时的决策记录、评审、提交说明及实际限制 |
| 性能变化 | 同环境、负载、构建参数的基线与对照，包含样本量、波动和异常值 |

先对齐版本与条件，再处理冲突。纯查询和只读审查只报告差异。开发中核实文档过期时，主动更新受影响的段落。代码违反需求时保留需求，记录偏差和复现方法。测试预期也可能过期，核对它来自何处。意图不明时说明分歧和最小补证动作。

例如协议要求回放顺序递增，但某个设备出现乱序。一次复现只证明该条件下发生过乱序。要判断是否是驱动换算错误，可比较同一帧在采集、转换和播放三个位置的时间单位及排序。用独立期望构造回归样本，避免从待测实现直接生成期望。若新用例不能覆盖硬件时序，另留真实设备验证。

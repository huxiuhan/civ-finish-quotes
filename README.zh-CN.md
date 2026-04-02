# Civ Finish Quotes

[English README](./README.md)

`civ-finish-quotes` 是一个面向智能体环境的、平台中立的收尾语录 skill 与工具库，用于在真正完成一项任务后，追加一段 Civilization 风格的仪式化名言。

它适用于 Codex、Claude Code、OpenCode 等环境：如果你只想安装 skill，可以直接使用；如果你想维护语录库、重建数据集或继续扩展，它也能作为一个完整的开源项目来使用。

## 快速安装

如果你只想使用这个 skill，把本仓库放到你的 agent skills 或 tooling 目录中，或者在发布后直接从 GitHub 源安装，并让运行时读取 [SKILL.md](./SKILL.md) 即可。

运行时依赖都是本地的、离线的：

- skill 定义在 [SKILL.md](./SKILL.md)
- agent 元数据在 [agents/openai.yaml](./agents/openai.yaml)
- 运行时语录库在 [assets/quotes/approved_quotes.jsonl](./assets/quotes/approved_quotes.jsonl)

对大多数用户来说，这样就够了。重建语录库是可选的维护动作。

## Showcase

下面是中文与英文环境中的实际效果示例：

| 中文 | English |
| --- | --- |
| ![中文收尾示例 1](./example-screenshots/e1-cn.png) | ![英文收尾示例 1](./example-screenshots/e2-en.png) |
| ![中文收尾示例 2](./example-screenshots/e3-cn.png) | ![英文收尾示例 2](./example-screenshots/e4-en-v2.png) |

## 示例

输入 payload：

```json
{
  "task_summary": "完成了架构重构，并交付了新的系统构建版本。",
  "deliverable_type": "code",
  "completion_class": "engineering",
  "completion_mode": "build",
  "keywords": ["architecture", "refactor", "system", "build"],
  "user_language": "zh-CN",
  "recent_quote_ids": []
}
```

本地渲染：

```bash
python3 ./scripts/render_finish_quote.py \
  --library ./assets/quotes/approved_quotes.jsonl \
  --input-json '<JSON_PAYLOAD>'
```

典型输出：

```text
----------

"看见一个人踩到香蕉皮滑倒，就像看见一个理性构造的系统突然被卷入一台打着旋的机器。"
-- Marshall McLuhan, Understanding Media: The Extensions of Man
```

## 工作方式

运行时流程尽量保持简单：

1. 判断当前是否真的是一个值得收尾的实质性任务。
2. 组装一个紧凑的请求 payload，包含任务摘要、完成类别、完成方式、关键词和用户语言。
3. 从内置的 approved 语录库中排序并选择候选语录。
4. 输出简短、庄重的语录块，包含正文、作者和出处。

选择器做了几层保护，避免明显误命中：

- 会跳过寒暄和过于琐碎的完成态
- 会在返回语录前应用相关性下限
- 优先选择与用户语言匹配的展示文本
- 在同一运行环境下，若存在其他合格候选，会尽量避免 24 小时滚动窗口内重复使用同一条 quote
- 会优先把本地历史写到用户缓存目录；如果运行环境受限，则自动回退到仓库内的 `.cache/`
- 默认过滤不适合普通任务收尾的高风险主题

## 运行时支持

这个仓库以 GitHub 为主分发源，但运行时本身是平台中立的。核心契约就是 [SKILL.md](./SKILL.md)、本地 Python 脚本和 JSONL 资产文件。

- Codex / OpenAI 风格环境：作为普通 skill 安装，并在任务最终收尾前调用
- Claude Code 风格环境：复用同一套渲染器与 payload 结构，接入 finish-hook 或 post-task 指令流
- OpenCode 风格环境：把这个仓库当作本地 skill 包，并在收尾步骤执行脚本

## 仓库结构

- [SKILL.md](./SKILL.md)：可安装的 skill 说明
- [scripts/render_finish_quote.py](./scripts/render_finish_quote.py)：最终收尾渲染器
- [scripts/select_quote.py](./scripts/select_quote.py)：语录排序与过滤逻辑
- [scripts/build_quote_library.py](./scripts/build_quote_library.py)：维护者使用的语录库重建脚本
- [assets/quotes/approved_quotes.jsonl](./assets/quotes/approved_quotes.jsonl)：内置运行时语录库
- [assets/quotes/raw_candidates.jsonl](./assets/quotes/raw_candidates.jsonl)：标准化后的候选池
- [references/quote-schema.md](./references/quote-schema.md)：请求与语录数据结构说明

## 关于这个仓库

这个仓库同时面向两类用途：

- 想直接安装并使用收尾语录能力的用户
- 想维护、审核、重建和扩展语录库的贡献者

它不是一个通用 skill 标准本身，而是一个容易移植、基于文件与脚本的参考实现。

## 分发方式

GitHub 是这个项目的主分发源。

- 可以直接把仓库作为 project-local 或 user-local 的安装来源
- 也适合被 GitHub 驱动的 skill 索引或安装工作流收录
- 后续发布应以 GitHub 仓库为唯一事实来源，而不是 zip 快照副本

## 开发

运行测试：

```bash
python3 -m unittest discover -s tests
```

这个仓库面向两类使用方式：

- 普通用户可以直接安装 skill，并使用仓库内置的 approved 语录库
- 维护者可以审核原始候选语录，并重建运行时语录库

## License

MIT

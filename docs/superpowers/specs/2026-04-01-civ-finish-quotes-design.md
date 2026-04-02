---
title: Civ Finish Quotes Skill Design
date: 2026-04-01
status: draft
---

# 文明式任务完成语录 Skill 设计

## 已确认目标

- 做一个可安装的 skill，让安装了它的 agent 在完成明显的长任务后，自动进行一次“文明式”收尾播报。
- 触发条件采用混合判断：既要像长任务，又要有清晰完成信号。
- 语录只使用真实名言，不临场现编。
- 语录采集在制作期联网完成，运行期离线检索。
- 检索方式采用混合检索：先按标签缩小范围，再用关键词或语义特征选择。
- 展示语言按用户当前语言输出。
- 语录总量不追求太多，优先质量。
- 允许部分二手来源，但要标注可信度。
- 第一版优先覆盖的完成类型为：
  - 科技突破
  - 工程建造
  - 治理组织
  - 艺术思想

## 方案选择

已选路线：`skill + 本地语录库 + 本地检索脚本`

原因：

- 比纯说明型 skill 更稳定。
- 比系统级 hook 或插件更容易落地。
- 能在离线运行时保持一致的命中质量。
- 方便后续扩充语录库和调整匹配策略。

## 设计 1：架构与触发链路

### 总体思路

这个能力作为一个正常可安装的 skill 提供，但它的行为目标不是回答一个单独问题，而是在 agent 准备结束一个明显的长任务时，执行一次标准化的文明式收尾流程。

### 触发链路

1. agent 按正常流程分析任务、制定计划并完成执行。
2. 在输出最终收尾内容之前，skill 要求 agent 做一次“完成态检查”。
3. 只有同时满足以下条件才触发文明式收尾：
   - 这是一个明显的长任务：存在多步骤计划，不属于随手一句即可完成的小回复。
   - 这是一个明确完成态：存在交付物、改动、总结、验证结果，或明确的完成声明。
4. 一旦触发，agent 将“任务摘要 + 完成类型 + 用户当前语言”交给本地检索器。
5. 检索器先按标签筛选候选语录，再按关键词或语义特征选出最贴切的一条。
6. skill 使用固定模板组织收尾播报：
   - 庄重引导语
   - 名言正文
   - 作者与出处
   - 与当前任务结果呼应的一句收束语

### 预期文件结构

```text
civ-finish-quotes/
├── SKILL.md
├── agents/
│   └── openai.yaml
├── scripts/
│   └── select_quote.py
├── references/
│   └── quote-schema.md
└── assets/
    └── quotes/
        └── quotes.jsonl
```

### 边界说明

- 第一版不追求系统级强制 hook，而是做成“安装后默认遵循的收尾协议”。
- 自动感来自稳定的触发条件和本地检索流程，而不是宿主平台底层拦截。
- 如果后续宿主平台支持 plugin 或 hook，再考虑增加更硬的全局触发版本。

## 设计 2：语录数据结构与采集清洗标准

### 对现有样本的判断

当前仓库中的三份材料分别承担不同角色：

- `civ-cn-quotes.md`：提供“文明感”的题材分层与中文语气样本。
- `civ6-quotes.md`：提供中英对照样本，帮助定义成品输出的仪式感与篇幅。
- `quotes.csv`：提供大规模候选语录池，但字段过少，只适合做候选源，不适合直接作为运行期语录库。

对 `quotes.csv` 的初步观察：

- 总量接近 50 万条，但只有 `quote / author / category` 三列。
- `author` 字段经常混合作者名与作品名，不能直接当成规范作者字段。
- 存在重复、超长鸡汤、空作者、匿名、现代励志站式高频作者等噪声。
- 关键词直接检索会严重误命中，例如 “power / build / truth / people” 会被爱情、励志、泛哲理内容污染。

因此，`quotes.csv` 的定位应为：

- 作为候选原料池。
- 先粗筛，再结构化，再人工复核。
- 只有通过复核的条目才能进入运行期离线语录库。

### 运行期成品库的数据结构

运行期不直接读取原始 CSV，而是读取一份清洗后的 `quotes.jsonl`。每条记录建议包含以下字段：

```json
{
  "id": "q_architecture_0001",
  "quote_original": "We shape our buildings; thereafter they shape us.",
  "quote_display": {
    "zh-CN": "我们塑造建筑，随后建筑也塑造我们。",
    "en": "We shape our buildings; thereafter they shape us."
  },
  "author": {
    "display": "Winston Churchill",
    "normalized": "winston-churchill"
  },
  "source": {
    "title": "Speech to the House of Commons",
    "container": "House of Commons Debates",
    "year": 1943,
    "detail": "October 28, 1943",
    "kind": "speech"
  },
  "provenance": {
    "source_tier": "primary",
    "source_note": "primary transcript verified",
    "collected_from": "manual-curation",
    "review_status": "approved"
  },
  "classification": {
    "era_domains": ["engineering", "governance"],
    "completion_modes": ["build", "institution"],
    "subdomains": ["architecture", "civic-order"],
    "tone": ["ceremonial", "constructive", "civilizational"],
    "keywords": ["build", "architecture", "society", "shape"]
  },
  "retrieval": {
    "brevity_score": 0.88,
    "ceremony_score": 0.92,
    "clarity_score": 0.86,
    "task_fit_hints": ["build-system", "design-structure", "refactor-foundation"],
    "embedding_text": "engineering build architecture society shaping institutions"
  },
  "constraints": {
    "min_task_size": "medium",
    "avoid_for": ["bugfix-trivial", "chat-smalltalk"]
  }
}
```

### 字段设计原则

- `quote_original` 是唯一可信文本基准，始终保留。
- `quote_display` 存运行期常用语言版本；如果目标语言缺失，可在运行时翻译，但翻译结果不覆盖原文。
- `author` 与 `source` 必须拆开，避免把 “作者, 作品名” 混成一个字符串。
- `provenance` 单独记录可信度，不把“是否可信”隐含在备注里。
- `classification` 专门服务检索，不与出处信息混用。
- `retrieval` 专门服务排序，不与业务标签混用。
- `constraints` 用于控制误触发，避免短任务也选到过于隆重的语录。

### 建议的完成类型分类

为贴近 agent 长任务收尾，第一版推荐把 `civilization-like` 场景固定到 4 个主类：

- `science`
  - 适用：分析、研究、定位根因、提出原理性结论、完成技术突破
- `engineering`
  - 适用：实现功能、重构结构、搭建模块、交付工具或系统
- `governance`
  - 适用：制定规范、设计流程、权限治理、项目组织、稳定性与秩序建设
- `art-thought`
  - 适用：写作、命名、文案、知识组织、设计理念、表达与洞见

在主类之下再加 `completion_modes`：

- `breakthrough`
- `build`
- `organization`
- `insight`

运行时实际检索优先使用：

`主类 + 完成方式 + 任务关键词`

而不是直接靠自由文本硬搜全库。

### 从 quotes.csv 到成品库的清洗分层

推荐采用五层漏斗：

#### 第 1 层：基础清洗

- 去重：按 `quote_normalized + author_normalized` 去重。
- 归一化空白、标点、引号。
- 删除空作者、`Anonymous`、明显占位作者。
- 删除极短句和极长段落。

建议阈值：

- 少于 45 个字符的先排除。
- 多于 240 个字符的先排除。

原因：

- 太短往往缺少仪式感。
- 太长在任务完成播报中会拖慢节奏。

#### 第 2 层：出处可拆解性筛选

对 `author` 字段做拆解：

- 优先识别 `作者, 作品` 结构。
- 拆出 `author_display` 与 `source.title`。
- 无法稳定拆解且作者不明的条目降级或剔除。

保留优先级：

- 有作者且能提取作品或场合。
- 有作者但无明确作品。
- 仅有作者别名或匿名来源的条目原则上不进第一版。

#### 第 3 层：文明气质筛选

目标不是“好名言”，而是“适合完成一件像文明项目那样的事之后说出来的名言”。

优先保留：

- 讲建造、秩序、创造、知识、技艺、责任、远见、制度、思想的句子。
- 语气有总结感、宣示感、见证感、完成感的句子。
- 单句清楚、落点稳、有重量但不矫饰的句子。

优先剔除：

- 爱情、失恋、泛励志、社交媒体鸡汤。
- 过度私密、日记化、情绪化的第一人称长段。
- 太依赖上下文的小说对白。
- 明显搞笑梗图式段子。

#### 第 4 层：场景映射

给通过第三层的条目打上运行时标签：

- `era_domains`
- `completion_modes`
- `subdomains`
- `tone`
- `task_fit_hints`

例如：

- “我们塑造建筑，随后建筑也塑造我们”  
  适合 `engineering + build`
- “财富不在于多得，而在于少欲”  
  更像 `governance + organization`
- “没有数学，你什么也做不了”  
  适合 `science + breakthrough`
- “写作意味着分享”  
  适合 `art-thought + insight`

#### 第 5 层：人工精选入库

第一版不追求自动全量入库，而是：

- 先从大库筛出一批高潜候选。
- 再人工复核 200 到 500 条。
- 最终只保留 80 到 150 条真正适合任务完成播报的语录。

这能显著提高第一版命中质量，也更符合“少而精”的目标。

### 推荐的质量标准

每条入库语录至少满足：

- 有稳定作者名。
- 最好有作品、演讲、访谈或出版来源。
- 能归入四个主类之一。
- 能归入四种完成方式之一。
- 长度适合播报。
- 不依赖前后文也能独立成立。
- 朗读出来有“完成一项工程 / 思想 / 制度 / 创造”的重量感。

### 与 agent 任务结束语场景的匹配规则

运行时不要直接问“这句话好不好”，而要问“这句话像不像这次任务的结尾”。

建议检索上下文至少包含：

- 任务最终摘要
- 本次产出物类型
- 是否有计划步骤完成
- 用户当前语言
- 当前收尾类型

收尾类型的判断建议：

- 完成新功能、搭系统、搭脚本、重构模块：`engineering/build`
- 完成分析、研究、定位、模型设计：`science/breakthrough`
- 完成规范、流程、组织、权限、治理：`governance/organization`
- 完成写作、表达、命名、策划、设计理念：`art-thought/insight`

然后由检索器：

1. 先按 `主类 + 完成方式` 过滤。
2. 再按任务关键词提升相近条目。
3. 再按 `ceremony_score + brevity_score + clarity_score` 排序。
4. 最后随机取前几名中的一条，避免重复感。

### 对 quotes.csv 的最终定位建议

第一版不建议“全量清洗成成品库”，而建议分成两份：

- `raw_candidates.jsonl`
  - 从 `quotes.csv` 清洗出来的结构化候选池
- `approved_quotes.jsonl`
  - 真正供 skill 运行时检索的精选库

这样做的好处是：

- 原始大库的噪声不会污染运行时体验。
- 后续可以继续扩库，不会破坏已验证的高质量集合。
- 人工精选和自动预筛职责分离。

## 待确认设计

- 设计 3：离线检索与匹配策略
- 设计 4：收尾文案模板与多语言输出
- 设计 5：验证方式与扩库维护流程

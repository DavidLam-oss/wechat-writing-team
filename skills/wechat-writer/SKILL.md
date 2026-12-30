---
name: wechat-writer
version: 4.1.0
description: 微信公众号写作全流程通用框架 Skill (v4.1.0)。采用「框架层与个人资产解耦（EXTEND.md）」架构，支持快慢双车道（Fast / Deep Track）、零依赖 Python 契约门（scripts/lint.py）、独立只读子代理审校（L3/L4 + 陌生读者冷启动 + 事实保真核对）、文风真迹锚点（Few-shot）、剪藏找料、素材发芽（/sprout / /harvest）与标准化归档发布。当用户要求写公众号文章、访谈挖掘、整理素材、外部素材发芽或归档发布时触发。
triggers:
  - /write
  - /写作
  - /interview
  - /访谈
  - /sprout
  - /发芽
  - /harvest
  - /收获
parameters:
  - name: title
    type: string
    required: false
    description: 文章标题（/write 模式必填；独立 /sprout / /harvest 时可作目标项目标题）
  - name: topic
    type: string
    required: false
    description: 访谈话题（/interview 模式必填）
  - name: project
    type: string
    required: false
    description: 目标项目标题（独立 /sprout / /harvest 推荐填写）
  - name: fast
    type: boolean
    default: false
    description: 启用轻快车道（适合随笔、短评、已有完整草稿/高成熟度素材）
  - name: from-stage
    type: integer
    default: 0
    description: 从指定阶段继续 (0:Interview, 1:Plan, 2:Draft, 3:Production, 4:Archive)
---

# WeChat Writer v4.1.0（通用写作框架）

**设计哲学**：软的能力还给模型（推理、叙事、品味），硬的校验收归代码（`lint.py` 契约门 + `archive.py` 归档），审校交给零上下文偏误的独立只读子代理。

> **运行环境**：Python 3.10+，纯标准库实现，macOS / Windows / Linux 通用。工作区根由 `scripts/workspace.py` 解析（`--workspace` > `WECHAT_WORKSPACE` > 当前目录/稿件向上结构标记 `articles/` + `published/` 或 `.obsidian/`）。首次使用建议先运行 `python3 scripts/config_check.py --workspace <你的工作区>`。

---

## 0. 启动前必做：加载个人配置层 (`EXTEND.md`)

本 Skill 将**通用流程框架**与**作者个人资产**完全解耦：
1. 启动时**首先读取同级目录的 `EXTEND.md`**（若不存在，可按 `EXTEND.example.md` 初始化，或直接使用工作区 `<workspace>/knowledge/` 与通用默认规则）。
2. 遵循 **渐进式披露（Progressive Disclosure）**：
   - `<workspace>/knowledge/team_memory.md`（精简跨篇原则 ≤20 条）：可全量读取。
   - `published_article_index.md`、`素材库.md`、`experience_log.md`：**严禁全量读入上下文**，仅按本次主题关键词搜索按需抽取。
   - `knowledge/style_anchors/README.md`：起草前按文章类型**只读 1 篇**最贴近的真迹代表作对齐语感。
   - 静态校验规则（Tags 白名单、专题阶段、禁词、摘要字数）以 `<workspace>/knowledge/profile_config.json` 为**单一真相源**（可从 `knowledge/profile_config.example.json` 复制），由 `lint.py` / `archive.py` 自动加载。

---

## 1. 工作区与车道分流（Track Router）

所有项目产物收口在 `<workspace>/articles/Project_[Title]/`（详见 `references/io_schema.md`）：
- `_source/`：原始素材、`Raw_[Title].md`、`Clips_[主题].md`、`Seeds/`
- 核心交付物：`01_Plan.md`（深度车道）→ `02_Draft.md` → `03_Production.md` → `<workspace>/published/[Title].md` + `published/zpicture.assets/`

| 入口 / 模式 | 适用场景 | 执行路径 |
| :--- | :--- | :--- |
| **`/interview`** | 想法模糊，冷启动挖掘 | 首席记者 (Lyra) 5–10 轮高保真苏格拉底追问 → 落盘 `_source/Raw_[Title].md`（保留口语原汁原味，禁止总结润色）→ 进入 `/write` |
| **`/sprout` / `/harvest`** | 只有感想缺外部案例、或热点嫁接 | 绑定 `Project_[Title]`，按 `references/routine_sprout.md` 分类拦截（`concept` 必追问、`trend` 走定位卡四问嫁接通道）→ 生成 `_source/Seeds/Seed_[Topic].md`（晋升长期库经 `scripts/material_store.py` 确认） |
| **`/write --fast`（轻快车道）** | 随笔、短评、工具快评、已有完整草稿/成熟访谈 | 跳过 `01_Plan.md` 与独立 SEO 报告 → 简短核对「人机边界 + 核心观点 + **前 150 字陌生读者抓手**」→ 直接起草 `02_Draft.md` → `lint.py` + 独立审校 → 包装归档 |
| **`/write`（深度车道，默认）** | 教程、方法论、深度复盘、现象拆解 | 完整 Stage 1 → Stage 2 → Stage 3 → Stage 4 |

> 若用户输入素材已经很完整或明显属于短随笔，Agent 应主动建议走 **轻快车道**，不强迫跑重型仪式。

---

## 2. 核心流水线（Deep Track）

> 角色分工见 `references/core_personas.md`。**v4.0 起默认由 Agent 直接撰写/修改规范 Markdown**，不再强制绕道旧 JSON 纯渲染脚本（`cleaner.py` / `research.py` / `review_toolkit.py` 仅作向下兼容保留）。

### Stage 1: 策划 (`01_Plan.md`) —— 主编

1. **初始化 & 剪藏找料 (Clip Scan)**：
   - 建项目目录，将原始素材归入 `_source/`。
   - 若 `<workspace>/knowledge/_inbox/` 存在：**只扫 frontmatter**（`title`/`date`/`tags`），按定位卡支柱与本次主题筛出 0–5 篇再读全文，摘入 `_source/Clips_[主题].md`（允许 0 条，禁止硬凑）。
2. **选题质检 & 人机边界**：
   - 在 `01_Plan.md` 写入精炼的 **选题质检卡**（好奇感 / 信息增量 / 共鸣感至少 2 项成立；不足则先 `/interview` 或 `/sprout`）与 **人机边界卡**（明确作者亲历 vs AI 可辅助 vs 禁止虚构）。
3. **按需调研（SEO & 事实核查）**：
   - 仅当选题具备搜索长尾价值（教程、工具、问题解答）时，按 `references/wechat_index_research.md` 做微信指数调研，将结论写入 `01_Plan.md` 的 **SEO 决策卡**（`采用 / weak-signal / skip SEO化`）；随笔/个人复盘可直接标 `skip SEO化`。
   - 需要核验的数据/案例直接联网核查，带来源链接写入 `01_Plan.md` 的事实核查表。
4. **骨架与主线回扣**：
   - 判定文章类型（现象解读 / 方法论 / 产品体验 / 调查实验 / 工具分享），结合定位卡、按关键词检索出的旧文内链（`[[标题]]`）与 Seed，制定大纲、每节主线回扣点与首尾呼应设计（参考 `references/template_01_plan.md`）。

🏁 **Checkpoint 1 (STOP)**：请用户确认 `01_Plan.md` 后再动笔。

---

### Stage 2: 撰写与审校 (`02_Draft.md`) —— 主笔 + 代码门禁 + 独立审校子代理

1. **初稿撰写**：
   - 读取 `01_Plan.md`（或轻快车道素材）、`EXTEND.md` 绑定的风格指南，以及 `style_anchors/README.md` 中**最贴近类型的 1 篇代表作**对齐语感。
   - 严守「人机边界卡」与「SEO 决策卡」（`skip SEO化` 时禁止硬塞词）。
   - 旧文引用使用 `[[标题]]`；图片保留尺寸参数 `![中文描述|400](url)` 并替换默认乱码文件名。
   - 直接落盘 `02_Draft.md`。
2. **Step 2A · 契约门硬检 (`scripts/lint.py`)** ⚡ 必跑：
   - 运行 `python3 skills/wechat-writer/scripts/lint.py <项目>/02_Draft.md --workspace <工作区>`。
   - 退出码非 `0`（命中 L1 禁词、破折号、双引号、坏图片 alt 等）→ 直接原地修完并重跑，直到 `PASS`。
3. **Step 2B · 独立只读子代理审校（罗永浩）** ⚡ 必跑：
   - 按 `references/subagent_critic.md` 派发**零历史上下文只读子代理**，聚焦三件事：① 对照 `_source/` 做数字/时间线/亲历**保真核对**；② L3 内容成立度（含**陌生读者冷启动必答**）；③ L4 老友感终审。
   - 主笔根据返回的 Top 3–5 优先修改清单直接修订 `02_Draft.md`，修完再跑一次 `lint.py` 确认无回归。

🏁 **Checkpoint 2 (STOP)**：请用户审核 `02_Draft.md`。定稿后如需配图，提示转 `/draw`。

---

### Stage 3: 包装 (`03_Production.md`) —— 制作人

1. 生成 4 个候选标题（SEO 关键词型 / 情绪共鸣型 / 问题共鸣型 / 反常识型；注意移动端前 18–22 字防截断）+ 英文 `slug`。
2. 按 `EXTEND.md` 与 `profile_config.json` 规则产出对话式 `excerpt`（50–100 字）、**转发语**（朋友圈 1 条 + 微信群 1 条，短句口语、可直接复制）、合规 `tags`、可选专题字段与完整 Frontmatter 预览，写入 `03_Production.md`。

🏁 **Checkpoint 3**：确认最终标题与包装信息。

---

### Stage 4: 归档发布 (`published/[Title].md`) —— 制作人

1. **终检门禁**：
   - 运行 `lint.py` 附带 `--frontmatter-json` 对 `02_Draft.md` 与最终 Frontmatter 做发布前总检；若正文无图，暂停提醒用户确认。
2. **确定性归档**：
   - 调用 `python3 skills/wechat-writer/scripts/archive.py <archive_json> --workspace <工作区>`：
     - 校验 Frontmatter 与所有本地/外链图片资产完整性（`article_assets.py`）；
     - 输出 `<workspace>/published/[Title].md` 并合并图片至 `published/zpicture.assets/`；
     - 更新 `<workspace>/conductor/published_article_index.md`（保留原 `articles/Project_[Title]/` 目录）；
     - 生成待确认记忆建议（用户明确同意后经 `scripts/memory_store.py` 写入 `team_memory.md`）。

---

## 3. 脚本工具箱与参考索引

| 脚本 / 文档 | 职责 | 说明 |
| :--- | :--- | :--- |
| `scripts/lint.py` | **L1 契约门 Linter**（零依赖） | 禁词/标点/加粗密度/段长/图片 alt/Frontmatter 校验 |
| `scripts/archive.py` | **确定性发布归档**（零依赖） | Frontmatter 校验 + 图片资产校验复制 + 索引更新 |
| `scripts/config_check.py` | 首次运行环境与工作区检测 | `python3 scripts/config_check.py --workspace <dir>` |
| `scripts/workspace.py` | 跨平台工作区根解析 | 显式 > 环境变量 > 结构标记 |
| `scripts/material_store.py` / `memory_store.py` | 长期素材与团队记忆落盘 | 需用户确认后执行 |
| `EXTEND.example.md` | **作者个人资产挂载模板** | 复制为 `EXTEND.md` 配置个人定位、风格与规则 |
| `references/subagent_critic.md` | 独立只读审校子代理 SOP | 零上下文偏误 L3/L4 + 保真核对 |
| `references/io_schema.md` | 目录、交付物与脚本契约 | — |

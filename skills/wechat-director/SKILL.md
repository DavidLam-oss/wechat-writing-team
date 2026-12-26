---
name: wechat-director
version: 3.0.0
description: 微信公众号视觉导演通用框架 Skill (v3.0.0)。采用「通用流程与个人品牌解耦（EXTEND.md）」架构，支持默认电影感 + 认知草图 + 真实截图位的虚实分镜、现代自然语言 Prompt 体系、出图渠道显式确认（原生生图优先 / API 兜底）、多模态 Vision QA 视觉自检 + 脚本规格验收双闭环，以及确定性后处理（比例裁切、3.35:1 封面拼合、压缩、COS 上传与正文注入）。
triggers:
  - /draw
  - /visual
  - /配图
parameters:
  - name: input_file
    type: string
    required: true
    description: 文章草稿路径 (02_Draft.md) 或已归档文章路径
---

# WeChat Director v3.0.0（通用视觉导演框架）

**核心使命**：用品牌一致的视觉叙事为文章赋能，把「生图创作与看图自检」交给现代多模态能力，把「规格验收、裁切拼图、压缩上传与注入」交给确定性脚本。

> **运行环境**：
> - 脚本需要 **Python 3.10+**；封面拼接与尺寸校验需要 **Pillow**。
> - 图片默认保存在项目 `zpicture.assets/` 目录（归档后运行请显式传 `--output-dir`）。
> - 工作区根（`conductor/api_keys.json` 基准）由 `scripts/workspace.py` 解析：**`--workspace` 显式 > `WECHAT_WORKSPACE` 环境变量 > 当前目录 / `--brief` 结构标记 > 报错**。

---

## 0. 启动前必做：加载个人视觉资产 (`EXTEND.md`)

1. 首先读取同级目录的 `EXTEND.md`（若不存在，可按 `EXTEND.example.md` 复制初始化，或沿用内置扁平矢量贴纸示例设定）。
2. Prompt 写法与 Vision QA 核对表见 `references/visual_prompts.md`；分镜双格式与脚本契约见 `references/io_schema.md`。

---

## 1. 三类视觉槽位（双镜头 + 虚实结合）

1. **默认电影感镜头 (`默认电影感`)**：主视觉封面（Part A）、人物情绪、故事推进、生活/办公现场与留白段落。
2. **认知草图第二镜头 (`认知草图`)**：教程原理、工作流、方法分层、常见坑与抽象概念。保持同一品牌画风与 IP（白板解释视角，一图一低科技隐喻 + 3–5 处短中文标注），绝不换画风或画成复杂 PPT。
3. **真实截图位 (`[真实截图位]`)**：具体软件操作步骤、配置界面、数据后台与真实聊天记录。分镜阶段直接标明 `(类型: 真实截图位)` 与截图指引，**不强行用 AI 伪造软件 UI**，脚本自动跳过。

> 若用户明确指定镜头（如「全用认知草图」「插图 2 换电影感」），始终优先服从用户指定。

---

## 2. 四步工作流

### Step 1: 虚实分镜设计 (Storyboard)

通读输入文章，按情绪节奏与认知锚点规划适量视觉位（1500–2500 字通常 3–6 张内文图 + 2 张封面组件）：

- **Part A · 主视觉封面 (`2.35:1`)**：电影感构图，无文字，**不提供 `Context`**。
- **Part B · 侧边栏 (`1:1`)**：**微信群/朋友圈转发时唯一展示的缩略图**。提取 Part A 主色调作纯色高对比背景 + **4–6 个超大清晰中文汉字**分上下两行居中排版（严禁英文与杂乱元素），**不提供 `Context`**。
- **Part C · 内文配图 (`3:4`) / 真实截图位**：
  - AI 插图须标明 `(IP形象: 是/否)`、`(视觉模式: 默认电影感|认知草图)` 与原文精确锚点 `> Context: "上一段落最后一句"`；
  - 真实截图位标明 `(类型: 真实截图位)` 与截图指引。

**输出交付物**：支持同级目录 `Storyboard.md`（人类审阅友好）或结构化 `storyboard.json`（零正则解析风险），Prompt 采用面向现代模型的**自然语言叙事写法**（见 `references/visual_prompts.md`）。
- **格式铁律（强制）**：`Storyboard.md` 中**每一条 Prompt 必须单独包裹在 ```` ```text ```` 代码块内**，**严禁使用 `>` 引用块**——既方便一键复制粘贴，也是 `scripts/brief_parser.py` 确定性解析的唯一契约（标题层级须严格遵循 `### Part A/B/C:` 与 `#### 插图 N:`）。
- **落盘即自检（强制）**：写入 `Storyboard.md` 后，**立即运行** `python3 skills/wechat-director/scripts/brief_parser.py <Storyboard.md>`，确认输出任务数与规划的 AI 图片数一致后再向用户汇报。

---

### Step 2: 出图渠道决策 (Check) —— 强制显式确认，不可跳过

**禁止**因「只有一个可用 provider」就自动静默消费额度。每次 `/draw` 必须：
1. 运行 `scripts/config_check.py` 或 `scripts/visualize.py --list-providers --workspace <工作区>` 只读展示可用渠道；
2. 向用户确认出图方式：
   - **当前 Agent / 平台原生生图工具（推荐）** → 落盘 `zpicture.assets/`
   - **已保存的第三方 API**（`conductor/api_keys.json`：`--provider auto` 固定顺序 `gpt-image2` → `gemini`；`gemini-web` 需显式指定且需 `bun` + vendor）
   - **手动填入图片 / 只保留分镜**

---

### Step 3: 生图执行 (Execution)

- **原生生图路径**：由 Agent 逐张生成（`IP形象: 是` 时传入 `EXTEND.md` 指定的 `assets/IP_Reference.png`），落盘至 `<项目>/zpicture.assets/`（`cover-main.jpg`、`cover-sidebar.jpg`、`illustration-01.jpg` …）。
- **脚本 API 兜底路径**：运行 `scripts/visualize.py --brief <Storyboard.md|storyboard.json> --provider <选定渠道> --workspace <工作区>` 先落盘到本地 `zpicture.assets/` 等待验货。

---

### Step 4: Vision QA 视觉自检 + 规格验收 + 确定性后处理 ⚡

1. **Vision QA 视觉自检（必做）**：
   - Agent 用原生多模态视觉能力**逐张看图**，对照 `references/visual_prompts.md` §三 核查 4 项：① 品牌风格与 IP 外观一致；② 侧边栏 4–6 汉字与认知草图短标注零错字、一眼可读；③ 构图安全不裁头/不切字；④ 克制留白未滑向复杂 PPT 或伪 UI。
   - 不达标则针对性修正 Prompt 重绘（单图最多重试 2 次）。
2. **脚本规格验收（Agent / 平台出图时必跑）**：
   ```bash
   python3 skills/wechat-director/scripts/validate_images.py \
     <项目>/zpicture.assets --brief <项目>/Storyboard.md
   ```
3. **确定性后处理与注入**：
   ```bash
   python3 skills/wechat-director/scripts/visualize.py \
     --brief <项目>/Storyboard.md \
     --draft <项目>/02_Draft.md \
     --upload-only \
     --workspace <工作区>
   ```
   - 脚本完成：**比例裁切 → 3.35:1 组合封面拼接 (`cover-combined.jpg`) → 可选 TinyPNG 压缩 → 可选 COS 上传 → 按 `Context` 注入正文**。
   - 退出码：`0` = 全部成功；`1` = 运行期失败（含任一任务未产出）；`2` = 参数错误。

---

## 3. 脚本工具箱

| 脚本 / 文件 | 职责 | 说明 |
| :--- | :--- | :--- |
| `EXTEND.example.md` | **个人视觉品牌配置模板** | 复制为 `EXTEND.md` 挂载自有画风与 IP |
| `scripts/visualize.py` | CLI 入口 + 确定性后处理与 API 编排 | 支持 `--upload-only` / `--list-providers` / `--workspace` |
| `scripts/brief_parser.py` | 双格式分镜解析器 | 兼容 `Storyboard.md` 与 `storyboard.json`，自动跳过真实截图位 |
| `scripts/validate_images.py` | 齐图与尺寸比例硬验收 | `image_validation.py` 为规格单一来源 |
| `scripts/director_core.py` | 基础设施（日志、比例常量、路径、哈希） | `workspace.py` 跨平台解析工作区 |
| `scripts/config_check.py` | 环境与渠道只读检测 | 不生成、不收费 |
| `scripts/providers/` | `gpt_image2.py`（含重试加固）与 `gemini.py` | — |
| `tests/test_visualize.py` | 行为护栏单元测试（34 条） | `python3 -m unittest discover -s tests` |

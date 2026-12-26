# WeChat Director I/O Schema (v3.0 — 开源便携版)

## 📁 输入规范 (Input)

1. **草稿或归档文章** (`<workspace>/articles/Project_[Title]/02_Draft.md` 或 `published/[Title].md`)
2. **个人视觉配置** (`EXTEND.md` + `assets/IP_Reference.png`)

## 📄 分镜规范（支持 `Storyboard.md` 与 `storyboard.json` 双格式）

### 格式 A：`Storyboard.md`（人类审阅友好，向下兼容）

```markdown
## Visual Storyboard

### Part A: 主视觉 cover-main (2.35:1)
(IP形象: 是)
(视觉模式: 默认电影感)
```text
[自然语言 Prompt：宽银幕 2.35:1 场景叙事...]
```

### Part B: 侧边栏 cover-sidebar (1:1)
(IP形象: 否)
(视觉模式: 默认电影感)
```text
[自然语言 Prompt：1:1 纯色高对比背景 + 4-6 个清晰中文汉字上下两行排版...]
```

### Part C: 内文配图 illustration
#### 插图 1: 本地仓库与云端橱窗分工
(IP形象: 是)
(视觉模式: 认知草图)
```text
[自然语言 Prompt：3:4 认知草图叙事...]
```
> Context: "原文上一段落的最后一句（用于唯一锚定插入点）"

#### 插图 2: 插件配置界面实拍
(类型: 真实截图位)
> 截图指引：打开设置页，展示同步参数配置区（脚本自动跳过，不调用 AI 生图）
> Context: "原文上一段落的最后一句"
```

### 格式 B：`storyboard.json`（零正则解析风险，推荐复杂分镜使用）

```json
{
  "title": "文章标题",
  "tasks": [
    {
      "type": "cover-main",
      "use_ip": true,
      "lens": "default-cinematic",
      "prompt": "宽银幕 2.35:1 ..."
    },
    {
      "type": "cover-sidebar",
      "use_ip": false,
      "lens": "typography-card",
      "prompt": "1:1 纯色深蓝背景，居中两行超大白字：本地写作 / 云端橱窗..."
    },
    {
      "type": "illustration",
      "description": "本地仓库与云端橱窗分工",
      "use_ip": true,
      "lens": "cognitive-sketch",
      "prompt": "3:4 竖屏认知草图...",
      "context": "原文上一段落的最后一句"
    },
    {
      "type": "screenshot",
      "description": "插件配置界面实拍",
      "guide": "打开设置页展示参数",
      "context": "原文上一段落的最后一句"
    }
  ]
}
```
> `type: "screenshot"` 或 Markdown 中的 `(类型: 真实截图位)` / `[真实截图位]` 会被 `brief_parser.py` 自动跳过。

---

## 🛠️ 脚本契约 (`scripts/visualize.py`)

```bash
# 查看可用渠道（只读）
python3 skills/wechat-director/scripts/visualize.py --list-providers --workspace <工作区>

# 模式 1（推荐）：原生生图 + Vision QA + validate_images.py 验收后，仅走确定性后处理与注入
python3 skills/wechat-director/scripts/visualize.py \
  --brief <项目>/Storyboard.md \
  --draft <项目>/02_Draft.md \
  --upload-only \
  --workspace <工作区>

# 模式 2：脚本 API 生图兜底（先落盘本地 zpicture.assets/ 供 Vision QA 验货）
python3 skills/wechat-director/scripts/visualize.py \
  --brief <项目>/Storyboard.md \
  --provider auto \
  --workspace <工作区>
```

### 真实行为契约（与代码 100% 对齐）
- **输出目录**：默认 `<项目>/zpicture.assets/`（支持 `--output-dir` 覆盖）。
- **Provider 路由**：
  - `--provider auto`（默认）：固定顺序为 **`gpt-image2` → `gemini`**，失败自动回退。
  - `--provider gemini-web`：仅在显式指定时使用，不进入 `auto`；需 `vendor/baoyu-danger-gemini-web` 与本机 `bun`，按图逐次调用；首次需运行 `--gemini-web-login`。
- **后处理链路**：比例裁切（Pillow）→ 3.35:1 组合封面拼接（`cover-combined.jpg`）→ 可选 TinyPNG 压缩 → 可选 COS 上传 → 按 `Context` 锚点注入正文。
- **退出码**：`0` = 全部任务产出成功；`1` = 运行期失败（配置/文件缺失、无任务或任一任务失败）；`2` = 参数用法错误。

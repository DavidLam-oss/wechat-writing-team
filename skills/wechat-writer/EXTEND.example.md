# WeChat Writer 个人配置模板 (EXTEND.example.md)

> 复制本文件为同级目录的 `EXTEND.md`（已被 `.gitignore` 忽略），按你的公众号定位与发布习惯填写。
> 通用框架（`SKILL.md`、`references/`、`scripts/`）会自动读取你的配置，升级框架源码时零冲突。

## 1. 作者身份与定位
- **作者**：[你的名字 / 笔名]
- **账号定位卡**：`<workspace>/knowledge/account_positioning.md`（可选）
- **默认基调**：[例如：平和、自然、从容，像同行或老友聊天]

## 2. 个人资产路径绑定（位于你的文章工作区 `<workspace>/knowledge/`）
| 资产类型 | 推荐路径 | 读取策略 |
| :--- | :--- | :--- |
| **规则配置（单一真相源）** | `<workspace>/knowledge/profile_config.json` | 供 `scripts/lint.py` 与 `scripts/archive.py` 自动加载（可从技能目录 `knowledge/profile_config.example.json` 复制） |
| **个人风格指南** | `<workspace>/knowledge/style_guide.md` | 起草与审校参考 |
| **文风真迹锚点（Few-shot）** | `<workspace>/knowledge/style_anchors/README.md` | 按文章类型**只读 1 篇**代表作对齐语感 |
| **跨篇长期记忆** | `<workspace>/knowledge/team_memory.md` | 精简通用原则（≤20 条），可全量读 |
| **历史单篇复盘** | `<workspace>/knowledge/experience_log.md` | **按关键词检索，禁止全量读** |
| **已发布文章索引** | `<workspace>/conductor/published_article_index.md` | **按关键词检索，禁止全量读** |
| **私有灵感素材库** | `<workspace>/knowledge/素材库.md` | **按关键词检索，禁止全量读** |
| **剪藏库（可选）** | `<workspace>/knowledge/_inbox/` | 只扫 frontmatter，筛出 0–5 篇再读正文 |

## 3. 发布特化规则（可选）
- **Frontmatter 规则**：在 `profile_config.json` 中配置 `allowed_tags`（留空则不限制标签白名单）、`excerpt_min`/`excerpt_max` 与自定义专题字段。
- **下游排版发布**：[例如：Obsidian WeChat Converter / md2wechat / 公众号原生编辑器]

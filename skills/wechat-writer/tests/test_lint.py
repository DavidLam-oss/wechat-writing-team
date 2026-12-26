#!/usr/bin/env python3
import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

LINT_PATH = Path(__file__).resolve().parents[1] / "scripts" / "lint.py"
SPEC = importlib.util.spec_from_file_location("oss_wechat_writer_lint", LINT_PATH)
lint = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(lint)


class LintScriptTest(unittest.TestCase):
    def setUp(self):
        self.cfg = lint.deep_merge(
            lint.DEFAULT_CONFIG,
            {
                "frontmatter": {
                    "allowed_tags": ["Obsidian", "知识管理", "效率工具"],
                    "obsidian_required_tag": "Obsidian",
                    "allowed_obsidian_sections": ["publishing", "sync-backup"],
                }
            },
        )

    def test_clean_article_passes(self):
        md = """---
title: "测试文章"
date: "2026-12-26"
excerpt: "这是一篇用来验证契约门脚本的干净测试文章，整体语气温和自然，不使用任何禁用词或禁用标点，字数刚好落在规定区间内。"
tags: ["Obsidian", "知识管理"]
---
今天上午打开电脑的时候，顺手把这周的笔记整理了一遍。

![本地笔记整理后的目录结构|400](https://example.com/a.jpg)

我一直觉得，写东西最重要的是「说人话」，把真实踩过的坑摊开讲清楚就行。
"""
        res = lint.lint_markdown(md, config=self.cfg)
        self.assertTrue(res["passed"])
        self.assertEqual(res["errors"], [])
        self.assertEqual(res["warnings"], [])

    def test_catches_l1_phrases_em_dash_and_quotes(self):
        md = """说白了，这就是一个“重大突破”——本质上改变了工作流。

![正常示意图|400](https://example.com/a.jpg)
"""
        res = lint.lint_markdown(md, config=self.cfg)
        codes = {e["code"] for e in res["errors"]}
        self.assertFalse(res["passed"])
        self.assertIn("L1-PHRASE", codes)
        self.assertIn("L1-EM-DASH", codes)
        self.assertIn("L1-QUOTES", codes)

    def test_ignores_code_blocks_wikilinks_inline_code_and_urls(self):
        md = """这里提到了一个命令 `echo "说白了——测试"`，参考 [[Obsidian 入门57：多端同步方案|入门 57]]，访问 https://example.com/a?x="1" 即可。

```python
# 说白了，代码块里的 "双引号" 和 —— 破折号都不应该报错
x = "本质上"
```

![命令行运行效果截图|400](https://example.com/ok.png)
"""
        res = lint.lint_markdown(md, config=self.cfg)
        self.assertTrue(res["passed"], res["errors"])
        self.assertEqual(res["errors"], [])
        self.assertEqual(res["warnings"], [])

    def test_catches_bad_image_alt_names(self):
        md = """正文一段。

![Gemini_Generated_Image_123|400](https://example.com/a.png)
![CleanShot 2026-12-12|400](https://example.com/b.png)
![](https://example.com/c.png)
"""
        res = lint.lint_markdown(md, config=self.cfg)
        alt_errors = [e for e in res["errors"] if e["code"] == "L1-IMAGE-ALT"]
        self.assertEqual(len(alt_errors), 3)

    def test_catches_frontmatter_whitelist_and_obsidian_rules(self):
        md = """---
title: "Obsidian 测试指南"
excerpt: "太短"
tags: ["自造标签", "知识管理"]
obsidianSection: "wrong-section"
---
正文。

![清晰插图|400](https://example.com/ok.png)
"""
        res = lint.lint_markdown(md, config=self.cfg)
        codes = {e["code"] for e in res["errors"]}
        self.assertIn("FM-TAGS-WHITELIST", codes)
        self.assertIn("FM-OBSIDIAN-TAG", codes)
        self.assertIn("FM-OBSIDIAN-SECTION", codes)
        warn_codes = {w["code"] for w in res["warnings"]}
        self.assertIn("FM-EXCERPT-RANGE", warn_codes)

    def test_workspace_profile_config_resolution(self):
        with tempfile.TemporaryDirectory() as d:
            ws = Path(d)
            (ws / "articles").mkdir()
            (ws / "published").mkdir()
            (ws / "knowledge").mkdir()
            (ws / "knowledge" / "profile_config.json").write_text(
                json.dumps({"lint": {"forbidden_phrases": ["自定义禁词"]}}, ensure_ascii=False),
                encoding="utf-8",
            )
            loaded = lint.load_config(workspace=str(ws))
            res = lint.lint_markdown(
                "这里命中了自定义禁词。\n\n![示意图](a.png)\n", config=loaded
            )
            self.assertFalse(res["passed"])
            self.assertEqual(res["errors"][0]["code"], "L1-PHRASE")

    def test_generic_default_config_without_whitelist(self):
        md = """---
title: "Generic Post"
excerpt: "这是一段给开源通用用户准备的测试摘要，长度控制在五十到一百字之间，不绑定任何私有标签白名单配置，用来验证框架层解耦。"
tags: ["任意自定义标签", "技术随笔"]
---
正文内容干净自然。

![通用示意图|400](https://example.com/ok.png)
"""
        res = lint.lint_markdown(md, config=lint.DEFAULT_CONFIG)
        self.assertTrue(res["passed"], res["errors"])
        self.assertEqual(res["errors"], [])

    def test_cli_exit_codes(self):
        with tempfile.TemporaryDirectory() as d:
            bad = Path(d) / "bad.md"
            bad.write_text("说白了，这有问题。\n", encoding="utf-8")
            r_bad = subprocess.run(
                [sys.executable, str(LINT_PATH), str(bad)],
                capture_output=True,
                text=True,
                timeout=30,
            )
            self.assertEqual(r_bad.returncode, 2)

            warn_only = Path(d) / "warn.md"
            warn_only.write_text("这里没有图，但没有硬错误。\n", encoding="utf-8")
            r_ok = subprocess.run(
                [sys.executable, str(LINT_PATH), str(warn_only)],
                capture_output=True,
                text=True,
                timeout=30,
            )
            self.assertEqual(r_ok.returncode, 0)
            r_strict = subprocess.run(
                [sys.executable, str(LINT_PATH), str(warn_only), "--strict"],
                capture_output=True,
                text=True,
                timeout=30,
            )
            self.assertEqual(r_strict.returncode, 1)


if __name__ == "__main__":
    unittest.main()

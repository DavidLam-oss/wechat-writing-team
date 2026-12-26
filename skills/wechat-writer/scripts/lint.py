#!/usr/bin/env python3
"""
lint.py - WeChat Writer L1 Contract Gate (契约门 · 开源便携版)

零外部依赖（仅 Python 标准库）。
将确定的机械检查（禁词黑名单、标点规范、加粗密度、段长、图片 alt、Frontmatter 合规）
从 LLM 提示词上收为确定性代码门禁。

配置查找顺序:
  1. --config 显式指定
  2. <workspace>/knowledge/profile_config.json（工作区个人配置）
  3. <skill>/knowledge/profile_config.json（技能同级覆盖）
  4. 内置通用 DEFAULT_CONFIG

退出码:
  0  无阻塞性错误（--strict 下同时无告警）
  1  --strict 模式下存在告警，或输入/配置运行期错误
  2  存在 L1 阻塞性错误（必须修复后才可进入下一阶段）
"""
import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from console_encoding import configure_console
from workspace import resolve_workspace

configure_console()

DEFAULT_CONFIG = {
    "frontmatter": {
        "excerpt_min": 50,
        "excerpt_max": 100,
        "excerpt_hard_max": 120,
        "tags_min": 2,
        "tags_max": 4,
        "allowed_tags": [],
        "obsidian_required_tag": "",
        "allowed_obsidian_sections": [],
    },
    "lint": {
        "forbidden_phrases": [
            "说白了",
            "意味着什么",
            "这意味着",
            "本质上",
            "换句话说",
            "不可否认",
            "毋庸置疑",
            "不言而喻",
            "综上所述",
            "总而言之",
            "值得注意的是",
            "不难发现",
            "让我们来看看",
        ],
        "warning_patterns": [
            "不是.+?而是",
            "首先.+?其次.+?最后",
        ],
        "forbid_em_dash": True,
        "forbid_double_quotes": True,
        "warn_fullwidth_colon": True,
        "max_bold_span_chars": 45,
        "max_bold_spans_per_1000_chars": 6,
        "max_paragraph_chars": 220,
        "bad_image_alt_prefixes": [
            "Pasted image",
            "Screenshot",
            "CleanShot",
            "Rockshot",
            "IMG_",
            "Gemini_",
            "image",
            "未命名",
        ],
    },
}

MD_IMAGE_RE = re.compile(r"!\[([^\]]*)\]\(([^)]+)\)")
WIKI_IMAGE_RE = re.compile(r"!\[\[([^\]]+)\]\]")
WIKI_LINK_RE = re.compile(r"\[\[([^\]]+)\]\]")
MD_LINK_RE = re.compile(r"\[([^\]]*)\]\(([^)]+)\)")
INLINE_CODE_RE = re.compile(r"`[^`]*`")
HTML_TAG_RE = re.compile(r"<[^>]+>")
URL_RE = re.compile(r"https?://\S+")
BOLD_RE = re.compile(r"\*\*([^*]+)\*\*")
HEX_HASH_RE = re.compile(r"^[0-9a-fA-F_-]{8,}$")
IMG_EXT_RE = re.compile(r"\.(?:png|jpe?g|webp|gif|svg)$", re.IGNORECASE)


def deep_merge(base, override):
    result = dict(base)
    for k, v in (override or {}).items():
        if isinstance(v, dict) and isinstance(result.get(k), dict):
            result[k] = deep_merge(result[k], v)
        else:
            result[k] = v
    return result


def load_config(config_path=None, source_file=None, workspace=None):
    """Resolve profile_config.json: explicit > workspace/knowledge > skill/knowledge > defaults."""
    candidates = []
    if config_path:
        candidates.append(Path(config_path))
    else:
        ws_root, _ = resolve_workspace(source_file=source_file, explicit=workspace)
        if ws_root:
            candidates.append(ws_root / "knowledge" / "profile_config.json")
        candidates.append(
            Path(__file__).resolve().parent.parent / "knowledge" / "profile_config.json"
        )

    for path in candidates:
        if path.exists():
            raw = json.loads(path.read_text(encoding="utf-8"))
            return deep_merge(DEFAULT_CONFIG, raw)
    return deep_merge(DEFAULT_CONFIG, {})


def parse_frontmatter(text):
    """Extract simple YAML frontmatter dict and body start line (1-indexed)."""
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return {}, 1

    end_idx = None
    for i in range(1, len(lines)):
        if lines[i].strip() == "---":
            end_idx = i
            break

    if end_idx is None:
        return {}, 1

    fm = {}
    current_list_key = None
    for line in lines[1:end_idx]:
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if stripped.startswith("- ") and current_list_key:
            item = stripped[2:].strip().strip('"').strip("'")
            fm.setdefault(current_list_key, []).append(item)
            continue

        current_list_key = None
        if ":" not in stripped:
            continue
        key, raw_val = stripped.split(":", 1)
        key = key.strip()
        val = raw_val.strip()

        if val == "":
            fm[key] = []
            current_list_key = key
        elif val.startswith("[") and val.endswith("]"):
            try:
                fm[key] = json.loads(val)
            except Exception:
                inner = val[1:-1].strip()
                fm[key] = [
                    x.strip().strip('"').strip("'")
                    for x in inner.split(",")
                    if x.strip()
                ]
        else:
            if (val.startswith('"') and val.endswith('"')) or (
                val.startswith("'") and val.endswith("'")
            ):
                val = val[1:-1]
            fm[key] = val

    return fm, end_idx + 2


def strip_non_prose_inline(line):
    """Remove inline code, images, wiki links, URLs, HTML tags, and link targets."""
    s = INLINE_CODE_RE.sub("", line)
    s = MD_IMAGE_RE.sub("", s)
    s = WIKI_IMAGE_RE.sub("", s)
    s = WIKI_LINK_RE.sub("", s)
    s = MD_LINK_RE.sub(r"\1", s)
    s = HTML_TAG_RE.sub("", s)
    s = URL_RE.sub("", s)
    return s


def is_draft_metadata_blockquote(lines, start_idx):
    """Detect Draft header metadata blockquote (> **版本**: ...)."""
    keywords = ("**版本**", "**主笔**", "**创建时间**", "**Version**", "**Author**")
    chunk = []
    i = start_idx
    while i < len(lines) and (lines[i].strip().startswith(">") or lines[i].strip() == ""):
        chunk.append(lines[i].strip())
        i += 1
    joined = "".join(chunk)
    return any(k in joined for k in keywords)


def validate_frontmatter(fm, fm_cfg, title=""):
    errors = []
    warnings = []
    if not fm:
        return errors, warnings

    effective_title = title or str(fm.get("title", ""))
    excerpt_min = int(fm_cfg.get("excerpt_min", 50))
    excerpt_max = int(fm_cfg.get("excerpt_max", 100))
    excerpt_hard_max = int(fm_cfg.get("excerpt_hard_max", 120))
    tags_min = int(fm_cfg.get("tags_min", 2))
    tags_max = int(fm_cfg.get("tags_max", 4))
    allowed_tags = set(fm_cfg.get("allowed_tags", []))
    allowed_sections = set(fm_cfg.get("allowed_obsidian_sections", []))
    obsidian_required_tag = fm_cfg.get("obsidian_required_tag", "")

    if "excerpt" in fm:
        excerpt = "" if fm.get("excerpt") is None else str(fm.get("excerpt")).strip()
        n = len(excerpt)
        if n > excerpt_hard_max:
            errors.append({
                "code": "FM-EXCERPT-LIMIT",
                "line": 1,
                "message": f"摘要长度 {n} 字超过微信硬上限 {excerpt_hard_max} 字。",
            })
        elif n < excerpt_min or n > excerpt_max:
            warnings.append({
                "code": "FM-EXCERPT-RANGE",
                "line": 1,
                "message": f"摘要长度 {n} 字，建议控制在 {excerpt_min}-{excerpt_max} 字。",
            })

    if "tags" in fm:
        raw_tags = fm.get("tags")
        if not isinstance(raw_tags, list):
            errors.append({
                "code": "FM-TAGS-TYPE",
                "line": 1,
                "message": "Frontmatter tags 必须为列表。",
            })
            tags_list = []
        else:
            tags_list = [str(t).strip() for t in raw_tags if str(t).strip()]
            if not (tags_min <= len(tags_list) <= tags_max):
                errors.append({
                    "code": "FM-TAGS-COUNT",
                    "line": 1,
                    "message": f"Tags 数量为 {len(tags_list)}，要求 {tags_min}-{tags_max} 个。",
                })
            if allowed_tags:
                invalid = [t for t in tags_list if t not in allowed_tags]
                if invalid:
                    errors.append({
                        "code": "FM-TAGS-WHITELIST",
                        "line": 1,
                        "message": f"存在白名单外标签: {invalid}。",
                    })

        raw_section = str(fm.get("obsidianSection", "") or "").strip()
        if obsidian_required_tag:
            is_ob = (
                "obsidian" in effective_title.lower()
                or bool(raw_section)
                or any("obsidian" in t.lower() for t in tags_list)
            )
            if is_ob and obsidian_required_tag not in tags_list:
                errors.append({
                    "code": "FM-OBSIDIAN-TAG",
                    "line": 1,
                    "message": f"Obsidian 相关文章 tags 必须包含 '{obsidian_required_tag}'。",
                })
        if raw_section and allowed_sections and raw_section not in allowed_sections:
            errors.append({
                "code": "FM-OBSIDIAN-SECTION",
                "line": 1,
                "message": f"非法 obsidianSection: '{raw_section}'。",
            })

    return errors, warnings


def check_image_alt(alt_raw, line_no, bad_prefixes):
    """Validate image alt text (before optional |size suffix)."""
    display_alt = alt_raw.split("|", 1)[0].strip()
    if not display_alt:
        return {
            "code": "L1-IMAGE-ALT",
            "line": line_no,
            "message": "图片缺少 alt 描述（不允许空 alt）。",
        }
    lower_alt = display_alt.lower()
    for prefix in bad_prefixes:
        if lower_alt.startswith(prefix.lower()):
            return {
                "code": "L1-IMAGE-ALT",
                "line": line_no,
                "message": f"图片 alt 疑似默认/无意义文件名: '{display_alt}'。",
            }
    if HEX_HASH_RE.match(display_alt) or IMG_EXT_RE.search(display_alt):
        return {
            "code": "L1-IMAGE-ALT",
            "line": line_no,
            "message": f"图片 alt 疑似原始文件名或哈希: '{display_alt}'。",
        }
    return None


def lint_markdown(text, config=None, extra_frontmatter=None):
    cfg = deep_merge(DEFAULT_CONFIG, config or {})
    lint_cfg = cfg["lint"]
    fm_cfg = cfg["frontmatter"]

    fm, body_start_line = parse_frontmatter(text)
    if extra_frontmatter:
        fm = dict(fm, **extra_frontmatter)

    errors, warnings = validate_frontmatter(fm, fm_cfg)

    all_lines = text.splitlines()
    body_lines = all_lines[body_start_line - 1 :]

    in_code_fence = False
    in_html_comment = False
    skip_draft_meta = False

    forbidden_phrases = lint_cfg.get("forbidden_phrases", [])
    warning_patterns = [re.compile(p) for p in lint_cfg.get("warning_patterns", [])]
    forbid_em_dash = bool(lint_cfg.get("forbid_em_dash", True))
    forbid_double_quotes = bool(lint_cfg.get("forbid_double_quotes", True))
    warn_fullwidth_colon = bool(lint_cfg.get("warn_fullwidth_colon", True))
    max_bold_span_chars = int(lint_cfg.get("max_bold_span_chars", 45))
    max_bold_per_1k = float(lint_cfg.get("max_bold_spans_per_1000_chars", 6))
    max_para_chars = int(lint_cfg.get("max_paragraph_chars", 220))
    bad_prefixes = lint_cfg.get("bad_image_alt_prefixes", [])

    total_prose_chars = 0
    total_bold_spans = 0
    image_count = 0
    para_count = 0

    for idx, raw_line in enumerate(body_lines):
        line_no = body_start_line + idx
        stripped = raw_line.strip()

        if idx == 0 and stripped.startswith(">") and is_draft_metadata_blockquote(body_lines, 0):
            skip_draft_meta = True
        if skip_draft_meta:
            if stripped.startswith(">") or stripped == "":
                continue
            if stripped == "---":
                skip_draft_meta = False
                continue
            skip_draft_meta = False

        if stripped.startswith("```") or stripped.startswith("~~~"):
            in_code_fence = not in_code_fence
            continue
        if in_code_fence:
            continue

        if "<!--" in stripped:
            if "-->" not in stripped:
                in_html_comment = True
            continue
        if in_html_comment:
            if "-->" in stripped:
                in_html_comment = False
            continue

        if not stripped or stripped == "---":
            continue

        for m in MD_IMAGE_RE.finditer(raw_line):
            image_count += 1
            issue = check_image_alt(m.group(1), line_no, bad_prefixes)
            if issue:
                errors.append(issue)
        for m in WIKI_IMAGE_RE.finditer(raw_line):
            image_count += 1
            parts = m.group(1).split("|")
            target = parts[1] if len(parts) > 1 and not parts[1].strip().isdigit() else parts[0]
            issue = check_image_alt(target, line_no, bad_prefixes)
            if issue:
                errors.append(issue)

        if re.match(r"^\|[\s:\-|]+\|$", stripped):
            continue

        prose = strip_non_prose_inline(raw_line).strip()
        if not prose:
            continue

        is_heading = stripped.startswith("#")
        is_blockquote = stripped.startswith(">")
        is_list_item = bool(re.match(r"^(?:[-*+]|\d+\.)\s+", stripped))
        is_table_row = stripped.startswith("|") and stripped.endswith("|")

        clean_for_count = re.sub(r"[#>*_`~\s|]", "", prose)
        total_prose_chars += len(clean_for_count)
        if not is_heading and not is_table_row:
            para_count += 1
            if not is_list_item and not is_blockquote and len(clean_for_count) > max_para_chars:
                warnings.append({
                    "code": "L2-LONG-PARA",
                    "line": line_no,
                    "message": f"单段长度 {len(clean_for_count)} 字（超过 {max_para_chars} 字），手机阅读偏累。",
                })

        for bm in BOLD_RE.finditer(prose):
            bold_text = bm.group(1).strip()
            total_bold_spans += 1
            if len(bold_text) > max_bold_span_chars:
                warnings.append({
                    "code": "L2-BOLD-SPAN",
                    "line": line_no,
                    "message": f"加粗片段过长（{len(bold_text)} 字 > {max_bold_span_chars} 字），疑似过度结构化。",
                })

        for phrase in forbidden_phrases:
            if phrase in prose:
                errors.append({
                    "code": "L1-PHRASE",
                    "line": line_no,
                    "message": f"命中禁用词「{phrase}」",
                })

        if forbid_em_dash and "——" in prose:
            errors.append({
                "code": "L1-EM-DASH",
                "line": line_no,
                "message": "命中禁用标点「——」（请改用逗号或句号）。",
            })

        if forbid_double_quotes and any(q in prose for q in ('"', "“", "”")):
            errors.append({
                "code": "L1-QUOTES",
                "line": line_no,
                "message": "正文中出现双引号（请改用中文直角引号「」或不加引号）。",
            })

        if warn_fullwidth_colon and "：" in prose:
            is_bold_lead_list = is_list_item and bool(re.match(r"^(?:[-*+]|\d+\.)\s+\*\*[^*]+\*\*：", stripped))
            if not is_heading and not is_blockquote and not is_table_row and not is_bold_lead_list:
                warnings.append({
                    "code": "L1-COLON",
                    "line": line_no,
                    "message": "正文出现中文冒号「：」，建议改为逗号或分句。",
                })

        for pat in warning_patterns:
            m = pat.search(prose)
            if m:
                warnings.append({
                    "code": "L1-PATTERN",
                    "line": line_no,
                    "message": f"疑似 AI 模板句式「{m.group(0)[:24]}」",
                })

    bold_density = (
        round(total_bold_spans / max(total_prose_chars / 1000.0, 0.5), 2)
        if total_prose_chars > 0
        else 0.0
    )
    if total_prose_chars >= 500 and bold_density > max_bold_per_1k:
        warnings.append({
            "code": "L2-BOLD-DENSITY",
            "line": 0,
            "message": f"全文加粗密度过高（共 {total_bold_spans} 处，约 {bold_density}/千字，上限 {max_bold_per_1k}/千字）。",
        })

    if image_count == 0:
        warnings.append({
            "code": "L1-NO-IMAGE",
            "line": 0,
            "message": "正文尚未插入任何图片（归档前需确认是否先配图）。",
        })

    return {
        "passed": len(errors) == 0,
        "errors": errors,
        "warnings": warnings,
        "stats": {
            "prose_chars": total_prose_chars,
            "paragraphs": para_count,
            "images": image_count,
            "bold_spans": total_bold_spans,
            "bold_per_1k_chars": bold_density,
        },
    }


def format_report(result, file_path):
    lines = []
    status = "PASS" if result["passed"] else "FAIL"
    stats = result["stats"]
    lines.append(f"Contract Gate [{status}] {Path(file_path).name}")
    lines.append(
        f"Stats: {stats['prose_chars']} chars | {stats['paragraphs']} paras | "
        f"{stats['images']} images | {stats['bold_spans']} bold ({stats['bold_per_1k_chars']}/1k)"
    )

    if result["errors"]:
        lines.append(f"\nErrors ({len(result['errors'])} — 必须修复):")
        for e in result["errors"]:
            loc = f"L{e['line']}" if e["line"] else "DOC"
            lines.append(f"  - [{e['code']}] {loc}: {e['message']}")

    if result["warnings"]:
        lines.append(f"\nWarnings ({len(result['warnings'])} — 建议检查):")
        for w in result["warnings"]:
            loc = f"L{w['line']}" if w["line"] else "DOC"
            lines.append(f"  - [{w['code']}] {loc}: {w['message']}")

    if not result["errors"] and not result["warnings"]:
        lines.append("\nAll L1/density checks passed cleanly.")

    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(
        description="WeChat Writer L1 Contract Gate (契约门 Linter)"
    )
    parser.add_argument("markdown_file", help="Path to Draft or Published Markdown file")
    parser.add_argument("--workspace", help="Optional workspace root for profile_config.json")
    parser.add_argument("--config", help="Optional explicit path to profile_config.json")
    parser.add_argument(
        "--frontmatter-json",
        help="Optional JSON file containing frontmatter dict to validate",
    )
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Treat warnings as non-zero exit (exit code 1)",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        dest="as_json",
        help="Output machine-readable JSON",
    )
    args = parser.parse_args()

    md_path = Path(args.markdown_file)
    if not md_path.exists():
        print(f"Error: File not found: {md_path}", file=sys.stderr)
        sys.exit(1)

    try:
        config = load_config(
            config_path=args.config,
            source_file=str(md_path),
            workspace=args.workspace,
        )
        extra_fm = None
        if args.frontmatter_json:
            fm_data = json.loads(Path(args.frontmatter_json).read_text(encoding="utf-8"))
            extra_fm = fm_data.get("frontmatter", fm_data)
        text = md_path.read_text(encoding="utf-8")
        result = lint_markdown(text, config=config, extra_frontmatter=extra_fm)
    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)

    if args.as_json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print(format_report(result, md_path))

    if result["errors"]:
        sys.exit(2)
    if args.strict and result["warnings"]:
        sys.exit(1)
    sys.exit(0)


if __name__ == "__main__":
    main()

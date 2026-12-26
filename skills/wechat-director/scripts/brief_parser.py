#!/usr/bin/env python3
"""WeChat Director —— Storyboard 双格式解析器（支持 Storyboard.md 与 storyboard.json）。"""
import json
import re
from pathlib import Path

from director_core import (ASPECT_RATIOS, check_ip_requirement, clean_prompt,
                           sanitize_filename)

SCREENSHOT_MARKER_RE = re.compile(
    r'(?:类型\s*[:：]\s*真实截图位?|\[真实截图位?\]|screenshot\s*slot)',
    re.IGNORECASE,
)


def extract_context(text_block):
    match = re.search(r'>\s*Context\s*[:：]\s*["“](.*?)["”]', text_block, re.IGNORECASE | re.DOTALL)
    if match:
        return match.group(1).strip()
    match = re.search(r'>\s*Context\s*[:：]\s*(.+)', text_block, re.IGNORECASE)
    if match:
        return match.group(1).strip()
    return None


def _parse_json_brief(file_path):
    """解析结构化 storyboard.json（零正则漂移风险，自动跳过 screenshot 槽位）。"""
    path = Path(file_path)
    data = json.loads(path.read_text(encoding="utf-8"))

    raw_title = data.get("title") or path.parent.name or path.stem
    title = sanitize_filename(str(raw_title))

    tasks = []
    illustration_count = 0

    for item in data.get("tasks", []):
        if not isinstance(item, dict):
            continue
        task_type = str(item.get("type", "illustration")).strip().lower()
        if task_type in ("screenshot", "real-screenshot", "capture"):
            continue

        prompt = clean_prompt(str(item.get("prompt", "")))
        if not prompt:
            continue

        if task_type == "cover-main":
            dims = ASPECT_RATIOS["cover-main"]
            tasks.append({
                "type": "cover-main",
                "prompt": prompt,
                "width": dims["width"],
                "height": dims["height"],
                "suffix": "cover-main",
                "use_ip": bool(item.get("use_ip", False)),
                "context": None,
            })
        elif task_type == "cover-sidebar":
            dims = ASPECT_RATIOS["cover-sidebar"]
            tasks.append({
                "type": "cover-sidebar",
                "prompt": prompt,
                "width": dims["width"],
                "height": dims["height"],
                "suffix": "cover-sidebar",
                "use_ip": bool(item.get("use_ip", False)),
                "context": None,
            })
        else:
            illustration_count += 1
            dims = ASPECT_RATIOS.get(task_type, ASPECT_RATIOS["illustration"])
            raw_desc = str(item.get("description", "") or "")
            description = re.sub(r'[<>:"/\\|?*]', '', raw_desc).strip()
            context = item.get("context")
            if isinstance(context, str):
                context = context.strip() or None
            tasks.append({
                "type": "illustration",
                "prompt": prompt,
                "width": dims["width"],
                "height": dims["height"],
                "suffix": item.get("suffix") or f"illustration-{illustration_count:02d}",
                "use_ip": bool(item.get("use_ip", False)),
                "context": context,
                "description": description,
            })

    return title, tasks


def parse_visual_brief(file_path):
    path = Path(file_path)
    if path.suffix.lower() == ".json":
        return _parse_json_brief(path)

    with open(path, "r", encoding="utf-8") as f:
        content = f.read()

    # 1. Base title from filename
    filename_title = sanitize_filename(path.stem)
    title = filename_title

    # 2. Fallback: If filename is generic "Storyboard", use parent directory name (Project Name)
    if title.lower() == "storyboard":
        parent_dir = path.parent.name
        if parent_dir:
            title = sanitize_filename(parent_dir)

    # 3. Override: Explicit frontmatter title has highest priority
    fm_match = re.search(r'^title:\s*"(.+?)"', content, re.MULTILINE)
    if fm_match:
        title = sanitize_filename(fm_match.group(1))

    tasks = []

    # 1. Main Cover
    if "cover-main" in content or "主视觉" in content:
        section_match = re.search(r'###\s*Part\s*A[:：][^\n]*主视觉.*?(?=###\s*Part\s*B|##|\Z)', content, re.DOTALL | re.IGNORECASE)
        if section_match:
            section_text = section_match.group(0)
            prompt_match = re.search(r'```(?:\w+)?\n(.*?)```', section_text, re.DOTALL)
            if prompt_match:
                prompt = clean_prompt(prompt_match.group(1))
                if prompt:
                    dims = ASPECT_RATIOS["cover-main"]
                    tasks.append({
                        "type": "cover-main", "prompt": prompt,
                        "width": dims["width"], "height": dims["height"],
                        "suffix": "cover-main",
                        "use_ip": check_ip_requirement(section_text),
                        "context": None
                    })

    # 2. Sidebar Cover
    if "cover-sidebar" in content or "侧边栏" in content:
        section_match = re.search(r'###\s*Part\s*B[:：][^\n]*侧边栏.*?(?=##|\Z)', content, re.DOTALL | re.IGNORECASE)
        if section_match:
            section_text = section_match.group(0)
            prompt_match = re.search(r'```(?:\w+)?\n(.*?)```', section_text, re.DOTALL)
            if prompt_match:
                prompt = clean_prompt(prompt_match.group(1))
                if prompt:
                    dims = ASPECT_RATIOS["cover-sidebar"]
                    tasks.append({
                        "type": "cover-sidebar", "prompt": prompt,
                        "width": dims["width"], "height": dims["height"],
                        "suffix": "cover-sidebar",
                        "use_ip": check_ip_requirement(section_text),
                        "context": None
                    })

    # 3. In-article Illustrations
    illustration_count = 0
    for match in re.finditer(r'###\s*Part\s*C[:：][^\n]*内文配图.*?(?=###\s*Part\s*[A-Z]|\Z)', content, re.DOTALL | re.IGNORECASE):
        section_text = match.group(0)
        for block in re.finditer(r'####\s*插图\s*\d+.*?(?=####\s*插图|##|\Z)', section_text, re.DOTALL):
            block_text = block.group(0)

            if SCREENSHOT_MARKER_RE.search(block_text):
                continue

            desc_match = re.match(r'####\s*插图\s*\d+[:：]?\s*(.*)', block_text)
            description = ""
            if desc_match:
                description = re.sub(r'[<>:"/\\|?*]', '', desc_match.group(1)).strip()

            prompt_match = re.search(r'```(?:\w+)?\n(.*?)```', block_text, re.DOTALL)
            if not prompt_match: continue

            prompt = clean_prompt(prompt_match.group(1))
            if not prompt: continue

            illustration_count += 1
            dims = ASPECT_RATIOS["illustration"]
            context = extract_context(block_text)

            tasks.append({
                "type": "illustration",
                "prompt": prompt,
                "width": dims["width"],
                "height": dims["height"],
                "suffix": f"illustration-{illustration_count:02d}",
                "use_ip": check_ip_requirement(block_text),
                "context": context,
                "description": description
            })

    return title, tasks


if __name__ == "__main__":
    import sys

    if len(sys.argv) < 2:
        print("Usage: python3 brief_parser.py <Storyboard.md|storyboard.json>", file=sys.stderr)
        sys.exit(2)

    brief_path = Path(sys.argv[1])
    if not brief_path.exists():
        print(f"Error: File not found: {brief_path}", file=sys.stderr)
        sys.exit(1)

    parsed_title, parsed_tasks = parse_visual_brief(brief_path)
    if not parsed_tasks:
        print(
            f"❌ Parse failed: 0 tasks found in {brief_path.name}. "
            "Check headings (### Part A/B/C:, #### 插图 N:) and fenced ```text code blocks.",
            file=sys.stderr,
        )
        sys.exit(1)

    print(f"✅ Parsed '{parsed_title}': {len(parsed_tasks)} task(s)")
    for t in parsed_tasks:
        ctx_flag = "yes" if t.get("context") else "no"
        print(f"  - {t['suffix']} | {t['type']} | ip={t['use_ip']} | ctx={ctx_flag} | prompt_len={len(t['prompt'])}")

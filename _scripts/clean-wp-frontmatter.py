#!/usr/bin/env python3
"""Clean front matter in posts imported from WordPress.

Line-based on purpose (no YAML round trip), so titles, dates and permalinks
stay byte-identical. For each imported post (has a `guid:` key) it:

- keeps only id, title, date, author, layout, permalink, categories, tags
- drops the WordPress editor junk (including `excerpt: [""]`, which rendered
  as the meta description "[""]")
- adds `description` (plain text from the lead, max ~155 chars)
- adds `image` (first local upload that exists on disk)
- adds `rating` (WordPress score 0-5 converted to 0-10) and `movie`
- fixes `/wp-content/uploads//` double slashes in the body

Usage: python3 _scripts/clean-wp-frontmatter.py _posts/*.md
"""
import html
import json
import os
import re
import sys

KEEP = ["id", "title", "date", "author", "layout", "permalink", "categories", "tags"]
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MAX_DESC = 155


def split_blocks(fm_lines):
    blocks, cur = [], None
    for line in fm_lines:
        m = re.match(r"^([A-Za-z0-9_-]+):", line)
        if m:
            cur = [m.group(1), [line]]
            blocks.append(cur)
        elif cur is not None:
            cur[1].append(line)
    return blocks


def first_item(block_lines):
    if not block_lines:
        return ""
    head = block_lines[0].split(":", 1)[1].strip()
    if head:
        return head.strip("'\"").strip()
    for line in block_lines[1:]:
        m = re.match(r"^\s*-\s*(.*)$", line)
        if m:
            return m.group(1).strip().strip("'\"").strip()
    return ""


def plain(text):
    text = re.sub(r"\{%.*?%\}", " ", text, flags=re.S)
    text = re.sub(r"<!--.*?-->", " ", text, flags=re.S)
    text = re.sub(r"!\[[^\]]*\]\([^)]*\)", " ", text)
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", text)
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"[*_#>`]+", "", text)
    text = html.unescape(text)
    return re.sub(r"\s+", " ", text).strip()


META_LINE = re.compile(
    r"^(originaltittel|norsk tittel|kategori|sjanger|spilletid|regiss|med|premiere|"
    r"aldersgrense|land|utgitt|manus|skuespillere|med)[^:]{0,12}:",
    re.I,
)


def make_description(body):
    lead = body.split("<!--more-->", 1)[0] if "<!--more-->" in body[:3000] else ""
    candidates = []
    for para in re.split(r"\n\s*\n", lead) + re.split(r"\n\s*\n", body):
        lines = [l for l in para.split("\n") if not META_LINE.match(plain(l))]
        t = plain("\n".join(lines))
        if len(t) >= 40:
            candidates.append(t)
    if not candidates:
        candidates.append(plain(body))
    text = candidates[0]
    if len(text) <= MAX_DESC:
        return text
    cut = text[:MAX_DESC]
    cut = cut[: cut.rfind(" ")] if " " in cut else cut
    return cut.rstrip(" ,.;:–-") + "…"


def find_image(body):
    for src in re.findall(r'src="(/wp-content/uploads/[^"]+)"', body):
        path = src.split("?", 1)[0]
        if os.path.isfile(os.path.join(ROOT, path.lstrip("/"))):
            return path
    return ""


def process(path):
    raw = open(path, encoding="utf-8").read()
    if not raw.startswith("---\n"):
        return False
    end = raw.index("\n---\n", 4)
    fm_lines = raw[4:end].split("\n")
    body = raw[end + 5 :]
    blocks = split_blocks(fm_lines)
    keys = {b[0]: b[1] for b in blocks}
    if "guid" not in keys:
        return False

    body = body.replace("/wp-content/uploads//", "/wp-content/uploads/")

    out = []
    for key in KEEP:
        if key in keys:
            out.extend(keys[key])
            if key == "title":
                out.append("description: " + json.dumps(make_description(body), ensure_ascii=False))
                img = find_image(body)
                if img:
                    out.append("image: " + img)
    score = first_item(keys.get("pyre_overall_score"))
    try:
        score = float(score)
    except ValueError:
        score = 0
    if score > 0:
        rating = score * 2
        out.append("rating: " + (str(int(rating)) if rating == int(rating) else str(rating)))
        movie = first_item(keys.get("pyre_movie_title"))
        if movie:
            out.append("movie: " + json.dumps(movie, ensure_ascii=False))

    new = "---\n" + "\n".join(out) + "\n---\n" + body
    if new != raw:
        open(path, "w", encoding="utf-8").write(new)
        return True
    return False


if __name__ == "__main__":
    changed = sum(process(p) for p in sys.argv[1:])
    print(f"changed {changed} files")

#!/usr/bin/env python3
"""Tidy front matter of posts (body untouched). Idempotent.

- drops the WordPress `id`
- fixed key order: title, description, image, thumb, hero, date, author, layout,
  permalink, categories, tags, rating, movie, streaming (unknown keys last)
- categories: only names from _data/kategorier.yml (case fixed); `Ukategorisert`
  dropped; anything else (actors, topics that leaked in) is moved to tags;
  posts left without a category get `Annet`; sorted with `Anmeldelser` first
- tags: no duplicates (case-insensitive), no trailing dot (except `Jr.`),
  all-lowercase tags capitalised
- author: first letter capitalised

Usage: python3 _scripts/clean-frontmatter.py _posts/*.md
"""
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ORDER = ["title", "description", "image", "thumb", "hero", "date", "author",
         "layout", "permalink", "categories", "tags", "rating", "movie", "streaming"]
SPECIAL = {"hbo": "HBO", "imdb": "IMDb", "tv": "TV", "cgi": "CGI", "dvd": "DVD", "biff": "BIFF"}
SMALL = {"of", "the", "and", "in", "a", "an", "to", "for", "on", "at", "og", "i", "på", "av", "fra", "med", "til", "de", "la"}

VALID = []
with open(os.path.join(ROOT, "_data", "kategorier.yml"), encoding="utf-8") as f:
    for l in f:
        m = re.match(r'- name: "(.*)"', l)
        if m:
            VALID.append(m.group(1))
VALID_LC = {v.lower(): v for v in VALID}


def unq(s):
    s = s.strip()
    if len(s) >= 2 and s[0] == s[-1] and s[0] in "'\"":
        s = s[1:-1].replace("''", "'") if s[0] == "'" else s[1:-1]
    return s


def q(s):
    if re.fullmatch(r"[A-Za-zÆØÅæøå0-9][A-Za-zÆØÅæøå0-9 .\-]*", s) and not re.fullmatch(r"(?i)(true|false|null|yes|no|on|off|~|[0-9.]+)", s) and not s.endswith(" "):
        return s
    return "'" + s.replace("'", "''") + "'"


def nice_tag(t):
    t = re.sub(r"\s+", " ", t.strip())
    if re.search(r"\.$", t) and not t.endswith(" Jr."):
        t = t[:-1].rstrip()
    if t == t.lower() and any(c.isalpha() for c in t):
        words = t.split(" ")
        out = []
        for i, w in enumerate(words):
            if w in SPECIAL:
                out.append(SPECIAL[w])
            elif i and w in SMALL:
                out.append(w)
            else:
                out.append(w[:1].upper() + w[1:])
        t = " ".join(out)
    return t


def process(text):
    lines = text.split("\n")
    if lines[0] != "---":
        return text
    end = next(i for i in range(1, len(lines)) if lines[i] == "---")
    blocks, order = {}, []
    cur = None
    for l in lines[1:end]:
        if not l.strip():
            continue
        m = re.match(r"^([A-Za-z_]+):(.*)$", l)
        if m:
            cur = m.group(1)
            blocks[cur] = [l]
            order.append(cur)
        elif cur:
            blocks[cur].append(l)

    def items(key):
        return [unq(re.sub(r"^\s*-\s*", "", l)) for l in blocks.get(key, [])[1:] if l.strip().startswith("-")]

    cats, tags = items("categories"), items("tags")
    new_cats, moved = [], []
    for c in cats:
        v = VALID_LC.get(c.strip().lower())
        if v == "Ukategorisert" or c.strip().lower() == "ukategorisert":
            continue
        if v:
            if v not in new_cats:
                new_cats.append(v)
        else:
            moved.append(c)
    if not new_cats:
        new_cats = ["Annet"]
    new_cats.sort(key=lambda c: (c != "Anmeldelser", VALID.index(c)))
    seen, new_tags = set(), []
    for t in tags + moved:
        t = nice_tag(t)
        if t and t.lower() not in seen:
            seen.add(t.lower())
            new_tags.append(t)

    if "categories" in blocks or "layout" in blocks:
        blocks["categories"] = ["categories:"] + ["  - " + q(c) for c in new_cats]
        if "categories" not in order:
            order.append("categories")
    if new_tags:
        blocks["tags"] = ["tags:"] + ["  - " + q(t) for t in new_tags]
        if "tags" not in order:
            order.append("tags")
    elif "tags" in blocks:
        del blocks["tags"]
    if "author" in blocks:
        a = unq(blocks["author"][0].split(":", 1)[1])
        if a and a[0].islower():
            a = a[0].upper() + a[1:]
        blocks["author"] = ["author: " + q(a)] if not blocks["author"][0].split(":", 1)[1].strip().startswith(('"', "'")) else ['author: "%s"' % a]
    blocks.pop("id", None)

    keys = [k for k in ORDER if k in blocks] + [k for k in order if k in blocks and k not in ORDER]
    head = ["---"]
    for k in keys:
        head += blocks[k]
    head.append("---")
    return "\n".join(head + lines[end + 1:])


def main(paths):
    n = 0
    for p in paths:
        old = open(p, encoding="utf-8").read()
        new = process(old)
        if new != old:
            open(p, "w", encoding="utf-8").write(new)
            n += 1
    print("changed", n, "of", len(paths))


if __name__ == "__main__":
    main(sys.argv[1:])

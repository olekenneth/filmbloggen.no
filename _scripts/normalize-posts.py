#!/usr/bin/env python3
"""Normalise post bodies imported from WordPress / Word.

Front matter is never touched. For each post body it:

- converts leftover HTML (p, div, span, br, h1-h6, strong/b, em/i) to markdown
  and drops the invisible WordPress `mcePaste` junk and HTML comments;
- rebuilds the fact box (Kategori/Regi/Med/Spilletid ...) as canonical lines
  `**Nøkkel:** verdi` with a hard line break, so the lines stop collapsing into
  one paragraph (also handles bold/nbsp/`****` variants and one-line boxes);
- turns lone YouTube links into `{% include youtube.html id="..." %}`;
- removes leftovers such as stray `</p>`, `</strong>`, empty `****`, nbsp.

Idempotent. Usage: python3 _scripts/normalize-posts.py _posts/*.md
"""
import re
import sys
from html.parser import HTMLParser

KEYMAP = [
    (r"original\s*tittel", "Originaltittel"),
    (r"kategori(?:er)?", "Sjanger"),
    (r"sjanger", "Sjanger"),
    (r"regi(?:ss[øo]r(?:er)?)?", "Regi"),
    (r"manus", "Manus"),
    (r"(?:med|skuespillere)(?:\s*\([^)]*\))?", "Skuespillere"),
    (r"spilletid|varighet", "Spilletid"),
    (r"aldersgrense", "Aldersgrense"),
    (r"premiere|norgespremiere", "Premiere"),
    (r"land|nasjonalitet", "Land"),
]
ORDER = ["Originaltittel", "Sjanger", "Regi", "Manus", "Skuespillere",
         "Spilletid", "Aldersgrense", "Premiere", "Land"]
KEYS = "|".join(k for k, _ in KEYMAP)
LINE_RE = re.compile(r"^[\s*_]*(%s)[\s*_]*:[\s*_]*(.*)$" % KEYS, re.I)
SPLIT_RE = re.compile(r"(?:(?<=^)|(?<=[\s*_.,;]))[\s*_]*(%s)[\s*_]*:" % KEYS, re.I)

BLOCK = {"p", "div"}
HEAD = {"h1", "h2", "h3", "h4", "h5", "h6"}
BOLD = {"strong", "b"}
ITAL = {"em", "i"}
TRIGGER = re.compile(r"</?(p|div|span|br|h[1-6]|strong|b|em|i|font)\b", re.I)


class Conv(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=False)
        self.bufs = [[]]
        self.kinds = []
        self.block = 0
        self.bold = 0
        self.ital = 0
        self.skip = 0

    def emit(self, s):
        if not self.skip:
            self.bufs[-1].append(s)

    def push(self, kind):
        self.kinds.append(kind)
        self.bufs.append([])

    def pop(self, kind):
        if kind not in self.kinds:
            return None
        while self.kinds[-1] != kind:
            self.kinds.pop()
            inner = "".join(self.bufs.pop())
            self.bufs[-1].append(inner)
        self.kinds.pop()
        return "".join(self.bufs.pop())

    @staticmethod
    def wrap(txt, mark):
        out = []
        for part in re.split(r"(\n{2,})", txt):
            core = part.strip()
            if not core or part.startswith("\n"):
                out.append(part)
                continue
            lead = part[: len(part) - len(part.lstrip())]
            trail = part[len(part.rstrip()):]
            if core.startswith(mark) and core.endswith(mark) and len(core) > 2 * len(mark):
                out.append(part)
            else:
                out.append(lead + mark + core + mark + trail)
        return "".join(out)

    def handle_starttag(self, tag, attrs):
        if tag == "div" and any(k == "class" and "mcePaste" in (v or "") for k, v in attrs):
            self.skip += 1
            self.push("skipdiv")
            return
        if self.skip:
            if tag == "div":
                self.push("skipinner")
            return
        if tag in BLOCK:
            self.block += 1
            self.emit("\n\n")
            self.kinds.append(tag)
            self.bufs.append([])
        elif tag in HEAD:
            self.block += 1
            self.push(tag)
        elif tag in BOLD:
            self.bold += 1
            self.push("bold")
        elif tag in ITAL:
            self.ital += 1
            self.push("ital")
        elif tag == "br":
            self.emit("  \n")
        elif tag in ("span", "font"):
            pass
        elif tag == "img":
            raw = self.get_starttag_text()
            raw = re.sub(r'\s+style="[^"]*"', "", raw)
            self.emit(raw)
        else:
            self.emit(self.get_starttag_text())

    def handle_startendtag(self, tag, attrs):
        if tag == "br":
            if not self.skip:
                self.emit("  \n")
        elif tag == "img":
            if not self.skip:
                raw = re.sub(r'\s+style="[^"]*"', "", self.get_starttag_text())
                self.emit(raw)
        elif tag in ("span", "div", "p", "strong", "em", "b", "i"):
            if tag in ("p", "div"):
                self.emit("\n\n")
        else:
            if not self.skip:
                self.emit(self.get_starttag_text())

    def handle_endtag(self, tag):
        if self.skip:
            if tag == "div":
                k = self.kinds.pop()
                self.bufs.pop()
                if k == "skipdiv":
                    self.skip -= 1
            return
        if tag in BLOCK:
            if tag in self.kinds:
                inner = self.pop(tag)
                self.block = max(0, self.block - 1)
                self.emit(inner)
            self.emit("\n\n")
        elif tag in HEAD:
            inner = self.pop(tag)
            if inner is not None:
                self.block = max(0, self.block - 1)
                txt = re.sub(r"[*]+", "", inner)
                txt = re.sub(r"\s+", " ", txt).strip()
                if txt:
                    self.emit("\n\n## " + txt + "\n\n")
        elif tag in BOLD:
            inner = self.pop("bold")
            if inner is not None:
                self.bold = max(0, self.bold - 1)
                self.emit(inner if self.bold else self.wrap(inner, "**"))
        elif tag in ITAL:
            inner = self.pop("ital")
            if inner is not None:
                self.ital = max(0, self.ital - 1)
                self.emit(inner if self.ital else self.wrap(inner, "_"))
        elif tag in ("span", "font"):
            pass
        else:
            self.emit("</%s>" % tag)

    def handle_data(self, data):
        if self.skip:
            return
        if self.block:
            data = re.sub(r"[ \t\r\f\v]*\n\s*", " ", data)
        self.emit(data)

    def handle_entityref(self, name):
        self.emit("&%s;" % name)

    def handle_charref(self, name):
        self.emit("&#%s;" % name)

    def handle_comment(self, data):
        pass

    def result(self):
        while len(self.bufs) > 1:
            self.kinds.pop()
            inner = "".join(self.bufs.pop())
            self.bufs[-1].append(inner)
        return "".join(self.bufs[0])


def html_to_md(body):
    body = re.sub(r"<!--.*?-->", "", body, flags=re.S)
    if not TRIGGER.search(body):
        return body
    c = Conv()
    c.feed(body)
    c.close()
    out = c.result()
    out = "\n".join(l.lstrip() if not l.lstrip().startswith(("{%",)) else l.lstrip()
                    for l in out.split("\n"))
    return out


def canon_key(raw):
    raw = re.sub(r"\s+", " ", raw.strip())
    for pat, name in KEYMAP:
        m = re.fullmatch(pat, raw, re.I)
        if m:
            extra = re.search(r"\(([^)]*)\)", raw)
            if name == "Skuespillere" and extra:
                return "Skuespillere (%s)" % extra.group(1)
            return name
    return raw.capitalize()


def clean_val(v):
    v = v.replace("\xa0", " ")
    v = re.sub(r"</?[a-z][^>]*>", "", v)
    v = v.replace("*", "")
    v = re.sub(r"\s+", " ", v).strip()
    v = re.sub(r"^[\s:]+", "", v)
    return v.strip()


def plain(line):
    return re.sub(r"[\s*_]+", "", line)


def split_fact_line(line):
    """Return [(key, value)] if the line holds fact fields, else None."""
    probe = line.replace("\xa0", " ")
    ms = list(SPLIT_RE.finditer(probe))
    if not ms:
        return None
    if ms[0].start() > 0 and not re.fullmatch(r"[\s*_]*", probe[: ms[0].start()]):
        return None
    pairs = []
    for i, m in enumerate(ms):
        end = ms[i + 1].start() if i + 1 < len(ms) else len(probe)
        pairs.append((canon_key(m.group(1)), clean_val(probe[m.end():end])))
    return pairs


def fix_fact_box(body):
    lines = body.split("\n")
    i = 0
    out = []
    n = len(lines)
    while i < n:
        pairs = split_fact_line(lines[i])
        if pairs is None or lines[i].lstrip().startswith("|"):
            out.append(lines[i])
            i += 1
            continue
        group = list(pairs)
        j = i + 1
        end = i
        while j < n:
            if plain(lines[j]) == "":
                j += 1
                continue
            p2 = split_fact_line(lines[j])
            if p2 is None:
                break
            group += p2
            end = j
            j += 1
        keys = {k.split(" (")[0] for k, _ in group}
        if len(keys) < 2:
            out.append(lines[i])
            i += 1
            continue
        seen = {}
        for k, v in group:
            if k not in seen or (not seen[k] and v):
                seen[k] = v
        order = [k for k in ORDER if k in seen]
        order += [k for k in seen if k not in order and not k.startswith("Skuespillere (")]
        # keep Skuespillere (variant) right after Skuespillere
        res = []
        for k in order:
            res.append((k, seen[k]))
            if k == "Skuespillere":
                res += [(kk, vv) for kk, vv in seen.items() if kk.startswith("Skuespillere (")]
        if "Skuespillere" not in seen:
            res += [(kk, vv) for kk, vv in seen.items() if kk.startswith("Skuespillere (")]
        while out and out[-1].strip() == "":
            out.pop()
        out.append("")
        for k, v in res:
            out.append(("**%s:** %s" % (k, v)).rstrip() + "  " if v else "**%s:**  " % k)
        if out:
            out[-1] = out[-1].rstrip()  # last line needs no hard break
        out.append("")
        i = end + 1
    return "\n".join(out)


YT = r"(?:https?:)?//(?:www\.)?(?:youtube\.com/watch\?(?:[^)\s]*&)?v=|youtu\.be/)([A-Za-z0-9_-]{11})[^)\s]*"
YT_LINE = re.compile(r"^\s*(?:Trailer kan ses )?\[[^\]]*\]\(%s\)[.!\s]*$" % YT, re.I)


def fix_youtube(body):
    out = []
    for line in body.split("\n"):
        m = YT_LINE.match(line)
        if m:
            out += ["", '{% include youtube.html id="' + m.group(1) + '" %}', ""]
        else:
            out.append(line)
    return "\n".join(out)


def final_cleanup(body):
    body = body.replace("\xa0", " ").replace("&nbsp;", " ")
    body = re.sub(r"</?(?:p|div|span|strong|em|br)\s*/?>", "", body)
    # links with empty text (WordPress leftovers), also when the text is only asterisks
    body = re.sub(r'\[[\s*]*\]\([^)\n]*\)', lambda m: "\n" if "\n" in m.group(0) else "", body)
    body = re.sub(r"\*{4,}", "", body)
    # bold-wrapped lone image links
    body = re.sub(r"\*\*(\[<img[^\n]*?\]\([^)\n]*\))\s*\n?\s*\*\*", r"\1", body)
    # lines with only asterisks/underscores
    body = re.sub(r"(?m)^[ \t]*[*_]+[ \t]*$", "", body)
    # empty anchors
    body = re.sub(r"<a [^>]*>(\s*)</a>", r"\1", body)
    # emphasis wrapped around a YouTube include, or trailing space inside whole-line italics
    body = re.sub(r"(?m)^[ \t]*[*_]+[ \t]*(\{% include youtube[^%]*%\})[ \t]*[*_]+[ \t]*$", r"\1", body)
    body = re.sub(r"(?m)^_([^_\n]*?\S)[ \t]+_$", r"_\1_", body)
    body = re.sub(r"(?m)^[ \t]+$", "", body)
    # trailing whitespace: keep exactly-two-space hard breaks only
    body = re.sub(r"(?m)(?<=\S)[ \t]{3,}$", "  ", body)
    body = re.sub(r"(?m)(?<=\S)[ \t]$", "", body)
    body = re.sub(r"\n{3,}", "\n\n", body)
    return body


TABLE_ROW = re.compile(r"^\s*\|\s*(%s)\s*\|\s*(.*?)\s*\|?\s*$" % KEYS, re.I)


def fix_tables(body):
    """Pipe tables used as fact boxes -> plain `Key: value` lines (fixed later)."""
    out = []
    for line in body.split("\n"):
        m = TABLE_ROW.match(line)
        if m:
            out.append("%s: %s" % (m.group(1), m.group(2)))
        elif re.match(r"^\s*\|[\s|:-]*\|?\s*$", line) and "|" in line:
            continue
        else:
            out.append(line)
    return "\n".join(out)


def fix_bold_spaces(body):
    """`**Word **next` and `** Word**` -> `**Word** next` / ` **Word**`."""
    res = []
    for line in body.split("\n"):
        parts = line.split("**")
        if len(parts) % 2 == 1 and len(parts) > 2 and "***" not in line:
            for k in range(1, len(parts) - 1, 2):
                core = parts[k].strip()
                if not core:
                    continue
                lead = parts[k][: len(parts[k]) - len(parts[k].lstrip())]
                trail = parts[k][len(parts[k].rstrip()):]
                parts[k - 1] += lead
                parts[k] = core
                parts[k + 1] = trail + parts[k + 1]
            line = "**".join(parts)
        res.append(line)
    return "\n".join(res)


def process(text):
    lines = text.split("\n")
    if lines[0].strip() != "---":
        return text
    end = next(i for i in range(1, len(lines)) if lines[i].strip() == "---")
    head = "\n".join(lines[: end + 1])
    body = "\n".join(lines[end + 1:])
    body = re.sub(r'<div class="mcePaste".*?</div>', "", body, flags=re.S)
    body = html_to_md(body)
    body = final_cleanup(body)
    body = fix_tables(body)
    body = fix_fact_box(body)
    body = fix_bold_spaces(body)
    body = fix_youtube(body)
    body = final_cleanup(body)
    body = body.strip("\n")
    return head + "\n" + body + "\n"


def main(paths):
    changed = 0
    for p in paths:
        with open(p, encoding="utf-8") as f:
            old = f.read()
        new = process(old)
        if new != old:
            with open(p, "w", encoding="utf-8") as f:
                f.write(new)
            changed += 1
    print("changed", changed, "of", len(paths))


if __name__ == "__main__":
    main(sys.argv[1:])

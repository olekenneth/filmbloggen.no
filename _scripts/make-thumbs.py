#!/usr/bin/env python3
"""Create card and hero images for posts and add them to the front matter.

For every post with an `image:` that exists on disk it writes
  assets/thumbs/<post-file-stem>.jpg      640x360  (cards)
  assets/thumbs/<post-file-stem>-l.jpg    1280x720 (hero; only if the source is wide enough)
and inserts `thumb:` (and `hero:`) right after `image:`. Idempotent: existing
files and keys are left alone. Needs Pillow.

Usage: python3 _scripts/make-thumbs.py _posts/*.md
"""
import os
import re
import sys

from PIL import Image, ImageOps

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "assets", "thumbs")


def save(src, dst, size):
    if os.path.exists(dst):
        return True
    with Image.open(src) as im:
        im = ImageOps.exif_transpose(im)
        if im.width < size[0] * 0.75:
            return False
        if im.mode in ("RGBA", "LA", "P"):
            im = im.convert("RGBA")
            bg = Image.new("RGB", im.size, (255, 255, 255))
            bg.paste(im, mask=im.split()[-1])
            im = bg
        else:
            im = im.convert("RGB")
        im = ImageOps.fit(im, size, Image.LANCZOS, centering=(0.5, 0.4))
        im.save(dst, "JPEG", quality=72, optimize=True, progressive=True)
    return True


def process(path):
    raw = open(path, encoding="utf-8").read()
    end = raw.index("\n---\n", 4)
    fm, body = raw[: end + 1], raw[end:]
    m = re.search(r"^image: (.+)$", fm, re.M)
    if not m:
        return False
    src = os.path.join(ROOT, m.group(1).strip().lstrip("/"))
    if not os.path.isfile(src):
        return False
    stem = os.path.splitext(os.path.basename(path))[0]
    add = []
    try:
        if save(src, os.path.join(OUT, stem + ".jpg"), (640, 360)) and not re.search(r"^thumb:", fm, re.M):
            add.append(f"thumb: /assets/thumbs/{stem}.jpg")
        if save(src, os.path.join(OUT, stem + "-l.jpg"), (1280, 720)) and not re.search(r"^hero:", fm, re.M):
            add.append(f"hero: /assets/thumbs/{stem}-l.jpg")
    except OSError as e:
        print("skip", path, e)
        return False
    if not add:
        return False
    fm = fm[: m.end()] + "\n" + "\n".join(add) + fm[m.end():]
    open(path, "w", encoding="utf-8").write(fm + body)
    return True


if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    print("changed", sum(process(p) for p in sys.argv[1:]), "files")

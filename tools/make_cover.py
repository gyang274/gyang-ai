# /// script
# requires-python = ">=3.11"
# dependencies = ["pillow", "pyyaml"]
# ///
"""文章封面（分享图 og:image 与列表缩略图）：左边题目、署名、副标题、日期，右边人物立像；文字由代码排，不让模型画字。

用法：uv run tools/make_cover.py blog/<slug> <立像图> [--lang zh en]
立像图是已贴胸牌的全身像（如 site/cast/opus-wave-full.webp）；输出 blog/<slug>/cover-<lang>.jpg（1200×630，分享图）与 thumb.jpg（600×400，列表缩略图）。
"""

from __future__ import annotations

import argparse
import os
import re
from pathlib import Path

import yaml
from PIL import Image, ImageDraw, ImageFont

FONT_DIR = Path(os.environ.get("GYANG_FONTS", "/df/fangyu/dats/raw/github.com"))
SONG = FONT_DIR / "思源宋体-adobe-google/NotoSerifSC-SemiBold.otf"
HEI = FONT_DIR / "思源黑体-adobe-google/NotoSansSC-Regular.otf"
PAPER, TEXT, TEXT2, MUTED, GOLD = "#f8f6f0", "#2b2925", "#5c5955", "#6b6964", "#8c6932"
W, H = 1200, 630


def meta(p: Path) -> dict:
    return yaml.safe_load(re.match(r"^---\n(.*?)\n---\n", p.read_text(encoding="utf-8"), re.S)[1])


def fit(draw, text, font_path, size, width):
    """字号从 size 往下试，直到一行放得下。"""
    while size > 20:
        f = ImageFont.truetype(str(font_path), size)
        if draw.textlength(text, font=f) <= width:
            return f
        size -= 2
    return ImageFont.truetype(str(font_path), size)


def cover(post: Path, figure: Path, lang: str) -> Path:
    m = meta(post / f"{lang}.md")
    title, _, by = str(m["title"]).partition(" by ")
    im = Image.new("RGB", (W, H), PAPER)

    # 立像：取头到腰，贴右侧，左缘渐隐进纸色
    fig = Image.open(figure).convert("RGB")
    fig = fig.crop((0, int(fig.height * 0.03), fig.width, int(fig.height * 0.6)))
    fh = H
    fw = round(fig.width * fh / fig.height)
    fig = fig.resize((fw, fh), Image.LANCZOS)
    x0 = W - fw
    mask = Image.new("L", (fw, fh), 255)
    md = ImageDraw.Draw(mask)
    fade = 90
    for i in range(fade):
        md.line([(i, 0), (i, fh)], fill=round(255 * i / fade))
    im.paste(fig, (x0, 0), mask)

    d = ImageDraw.Draw(im)
    left, width = 80, x0 - 80 - 40
    d.text((left, 120), str(m["date"]), font=ImageFont.truetype(str(HEI), 24), fill=GOLD)
    d.line([(left, 172), (left + 44, 172)], fill=GOLD, width=3)
    ft = fit(d, title, SONG, 76 if lang == "zh" else 64, width)
    d.text((left, 196), title, font=ft, fill=TEXT)
    y = 196 + ft.size + 34
    if by:
        d.text((left, y), f"by {by}", font=ImageFont.truetype(str(HEI), 30), fill=GOLD)
        y += 58
    d.text((left, y), str(m.get("subtitle", "")), font=fit(d, str(m.get("subtitle", "")), HEI, 30, width), fill=TEXT2)
    d.text((left, H - 84), "gyang.ai/blog", font=ImageFont.truetype(str(HEI), 22), fill=MUTED)

    out = post / f"cover-{lang}.jpg"
    im.save(out, quality=88, optimize=True, progressive=True)
    return out


def thumb(post: Path, figure: Path) -> Path:
    """列表缩略图（3:2，照方舆日志的书架）：人物头到腰居中，两侧用立像自己的纸色补齐、边缘渐隐；不带字（题目在旁边已有）。"""
    fig = Image.open(figure).convert("RGB")
    k = fig.height / 1280
    fig = fig.crop((0, int(40 * k), fig.width, int(640 * k)))   # 头顶到胸牌下方
    h = 400
    fw = round(fig.width * h / fig.height)
    fig = fig.resize((fw, h), Image.LANCZOS)
    edge = [fig.getpixel((x, y)) for x in (2, fig.width - 3) for y in range(0, h, 8)]
    bg = tuple(sorted(c[i] for c in edge)[len(edge) // 2] for i in range(3))   # 两侧边缘的中位色，和立像纸色接得上
    im = Image.new("RGB", (600, h), bg)
    mask = Image.new("L", (fw, h), 255)
    md = ImageDraw.Draw(mask)
    fade = 70
    for i in range(fade):
        a = round(255 * (i / fade) ** 1.5)
        md.line([(i, 0), (i, h)], fill=a)
        md.line([(fw - 1 - i, 0), (fw - 1 - i, h)], fill=a)
    im.paste(fig, ((600 - fw) // 2, 0), mask)
    out = post / "thumb.jpg"
    im.save(out, quality=86, optimize=True, progressive=True)
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("post", type=Path)
    ap.add_argument("figure", type=Path)
    ap.add_argument("--lang", nargs="+", default=["zh", "en"])
    a = ap.parse_args()
    for L in a.lang:
        if (a.post / f"{L}.md").exists():
            print(cover(a.post, a.figure, L))
    print(thumb(a.post, a.figure))


if __name__ == "__main__":
    main()

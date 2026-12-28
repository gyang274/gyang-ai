# /// script
# requires-python = ">=3.11"
# dependencies = ["pyyaml", "fonttools", "brotli", "pillow"]
# ///
"""gyang.ai/blog 构建：blog/<slug>/{zh,en}.md → dist/blog/…（静态页，Cloudflare Pages）。

用法：uv run site/build.py [--out dist]

文章：blog/<slug>/zh.md、en.md，有哪份出哪份；两份都有时可切换语言。
  中文版 /blog/<slug>/，英文版 /blog/<slug>/en/；只有英文时英文版在 /blog/<slug>/。
正文写法（front matter 之后）：
  ## 小节（进左侧目录）   ### 小标题   段落   **加粗**   [链接](url)   `代码`   - 列表   | 表格 |
  ::: say human|opus     对话框（原话），到单独一行 ::: 结束；头像取 site/cast/<人>-face.webp
  ::: stage <人>-<表情>   出场立像加气泡（原话），立像取 site/cast/<人>-<表情>.webp；gyang 在右
  ::: quote 出处 | 网址   引文（他人原文）
  ::: card 标题           理论卡
  ::: poem 标题           诗
  ::: note                题注
任何检查失败退出码 1：不认识的块、未闭合的块、字体缺字。
"""

from __future__ import annotations

import argparse
import html
import json
import os
import re
import shutil
import sys
from pathlib import Path

import yaml
from fontTools import subset
from fontTools.ttLib import TTFont
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
SITE = ROOT / "site"
CAST = SITE / "cast"   # 人物形象：借自方舆开发日志（fangyu.gyang.ai/log/）
NOSE = {"human": 0.25, "opus": 0.27, "opus-calm": 0.29}   # 鼻子下方在立像图高的比例，气泡上沿与之平齐
BLOG = ROOT / "blog"
ORIGIN = "https://gyang.ai"
FONT_DIR = Path(os.environ.get("GYANG_FONTS", "/df/fangyu/dats/raw/github.com"))
FONTS = {
    "song": FONT_DIR / "思源宋体-adobe-google/NotoSerifSC-SemiBold.otf",
    "hei": FONT_DIR / "思源黑体-adobe-google/NotoSansSC-Regular.otf",
    "kai": FONT_DIR / "霞鹜文楷-lxgw/LXGWWenKai-Regular.ttf",
}
LANGS = ("zh", "en")
UI = {
    "zh": {"blog": "博客", "toc": "目录", "fold": "收起目录", "open": "展开目录", "lang": "English",
           "only": "这篇只有英文版。", "posts": "文章", "home": "全部文章", "cast": {"human": "gyang", "opus": "Claude Opus 5.5"},
           "langs": {"zh": "中文", "en": "英文"}, "top": "回到顶部", "skip": "跳到正文"},
    "en": {"blog": "Blog", "toc": "Contents", "fold": "Hide contents", "open": "Show contents", "lang": "中文",
           "only": "This post is available in Chinese only.", "posts": "Posts", "home": "All posts",
           "cast": {"human": "gyang", "opus": "Claude Opus 5.5"}, "langs": {"zh": "Chinese", "en": "English"}, "top": "Back to top", "skip": "Skip to content"},
}
AVATAR = ("human", "opus")
USED: set[str] = set()   # 本次构建用到的人物图


class BuildError(Exception):
    pass


# ── 正文 ────────────────────────────────────────────────────────────────

def inline(s: str) -> str:
    s = html.escape(s, quote=False)
    s = re.sub(r"`([^`]+)`", r"<code>\1</code>", s)
    s = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", s)
    s = re.sub(r"\[([^\]]+)\]\(([^)\s]+)\)", lambda m: f'<a href="{html.escape(m[2])}"{" rel=noopener" if m[2].startswith("http") else ""}>{m[1]}</a>', s)
    return s


def paras(lines: list[str]) -> str:
    """普通正文：段落、列表、表格、小标题。"""
    out, buf, i = [], [], 0

    def flush():
        if buf:
            out.append(f"<p>{inline(' '.join(buf))}</p>")
            buf.clear()

    while i < len(lines):
        ln = lines[i].rstrip()
        if not ln.strip():
            flush()
        elif ln.startswith("### "):
            flush()
            out.append(f"<h3>{inline(ln[4:])}</h3>")
        elif ln.startswith("- "):
            flush()
            items = []
            while i < len(lines) and lines[i].startswith("- "):
                items.append(f"<li>{inline(lines[i][2:])}</li>")
                i += 1
            out.append(f"<ul>{''.join(items)}</ul>")
            continue
        elif ln.startswith("|"):
            flush()
            rows = []
            while i < len(lines) and lines[i].startswith("|"):
                rows.append([c.strip() for c in lines[i].strip().strip("|").split("|")])
                i += 1
            head, body = rows[0], [r for r in rows[1:] if not all(re.fullmatch(r":?-+:?", c) for c in r)]
            th = "".join(f"<th>{inline(c)}</th>" for c in head)
            tb = "".join("<tr>" + "".join(f"<{'th scope=row' if k == 0 else 'td'}>{inline(c)}</{'th' if k == 0 else 'td'}>" for k, c in enumerate(r)) + "</tr>" for r in body)
            out.append(f'<div class="table"><table><thead><tr>{th}</tr></thead><tbody>{tb}</tbody></table></div>')
            continue
        else:
            buf.append(ln.strip())
        i += 1
    flush()
    return "\n".join(out)


def block(kind: str, arg: str, lines: list[str], ui: dict) -> str:
    if kind in ("say", "stage"):
        pose = arg.split()[0]
        who = pose.split("-")[0]
        if who not in AVATAR:
            raise BuildError(f"不认识的发言人：{who}")
        body = "".join(f"<p>{inline(p)}</p>" for p in "\n".join(lines).split("\n\n") if p.strip())
        bubble = f'<blockquote class="bubble"><cite>{ui["cast"][who]}</cite>{body}</blockquote>'
        if kind == "say":
            USED.add(f"{who}-face")
            av = f'<img class="av" src="/blog/assets/cast/{who}-face.webp" width="44" height="44" alt="">'
            return f'<figure class="say who-{who}">{av}{bubble}</figure>'
        f = CAST / f"{pose}.webp"
        if not f.exists():
            raise BuildError(f"缺立像：site/cast/{pose}.webp")
        USED.add(pose)
        w, h = Image.open(f).size
        k = round(h / w * NOSE.get(pose, NOSE[who]), 4)
        return (f'<figure class="stage who-{who}" style="--k:{k}"><img class="pose" src="/blog/assets/cast/{pose}.webp" width="{w}" height="{h}" alt="" loading="lazy">'
                f'<div class="line">{bubble}</div></figure>')
    if kind == "quote":
        src, _, href = arg.partition("|")
        body = "".join(f"<p>{inline(p)}</p>" for p in "\n".join(lines).split("\n\n") if p.strip())
        cite = f'<a href="{html.escape(href.strip())}" rel=noopener>{inline(src.strip())}</a>' if href.strip() else inline(src.strip())
        return f'<figure class="quote"><blockquote lang="en">{body}</blockquote><figcaption>— {cite}</figcaption></figure>'
    if kind == "card":
        return f'<aside class="card"><h4>{inline(arg)}</h4>{paras(lines)}</aside>'
    if kind == "poem":
        stanzas = "\n".join(lines).split("\n\n")
        body = "".join("<p>" + "<br>".join(inline(x) for x in st.splitlines()) + "</p>" for st in stanzas if st.strip())
        return f'<section class="poem"><h4><span>{inline(arg)}</span></h4>{body}</section>'
    if kind == "note":
        return f'<aside class="note">{paras(lines)}</aside>'
    raise BuildError(f"不认识的块：{kind}")


def render(md: str, ui: dict) -> tuple[str, list[tuple[str, str]]]:
    """正文 → (HTML, [(锚点, 小节名)])。"""
    lines = md.splitlines()
    out, toc, plain, i, n = [], [], [], 0, 0
    sec_open = False
    while i < len(lines):
        ln = lines[i]
        m = re.match(r"^::: *(\w+) *(.*)$", ln)
        if m:
            out.append(paras(plain)); plain = []
            j = i + 1
            while j < len(lines) and lines[j].strip() != ":::":
                j += 1
            if j == len(lines):
                raise BuildError(f"第 {i + 1} 行的 ::: {m[1]} 没有结束")
            out.append(block(m[1], m[2].strip(), lines[i + 1 : j], ui))
            i = j + 1
            continue
        if ln.startswith("## "):
            out.append(paras(plain)); plain = []
            if sec_open:
                out.append("</section>")
            n += 1
            sid = f"s{n}"
            toc.append((sid, ln[3:].strip()))
            out.append(f'<section class="sec" id="{sid}"><h2>{inline(ln[3:].strip())}</h2>')
            sec_open = True
        else:
            plain.append(ln)
        i += 1
    out.append(paras(plain))
    if sec_open:
        out.append("</section>")
    return "\n".join(x for x in out if x), toc


def read_post(p: Path) -> tuple[dict, str]:
    t = p.read_text(encoding="utf-8")
    m = re.match(r"^---\n(.*?)\n---\n(.*)$", t, re.S)
    if not m:
        raise BuildError(f"{p} 缺 front matter")
    meta = yaml.safe_load(m[1])
    meta["date"] = str(meta["date"])
    return meta, m[2]


# ── 页面 ────────────────────────────────────────────────────────────────

def url(slug: str | None, lang: str, langs: tuple[str, ...]) -> str:
    base = "/blog/" + (f"{slug}/" if slug else "")
    return base + "en/" if lang == "en" and langs[0] != "en" else base


def page(*, lang, title, desc, alts, nav, main, here, extra_head=""):
    ui = UI[lang]
    links = "".join(f'<link rel="alternate" hreflang="{"zh-CN" if k == "zh" else "en"}" href="{ORIGIN}{v}">' for k, v in alts.items())
    tpl = (SITE / "page.html").read_text(encoding="utf-8")
    import hashlib
    ver = hashlib.sha1(b"".join((SITE / a).read_bytes() for a in ("blog.css", "blog.js"))).hexdigest()[:8]   # 资源版本号：改了样式脚本就换地址，免得读到旧缓存
    tpl = tpl.replace("/blog/assets/blog.css", f"/blog/assets/blog.css?v={ver}").replace("/blog/assets/blog.js", f"/blog/assets/blog.js?v={ver}")
    other = "en" if lang == "zh" else "zh"
    return (tpl.replace("{{lang}}", "zh-CN" if lang == "zh" else "en")
            .replace("{{title}}", html.escape(title)).replace("{{desc}}", html.escape(desc))
            .replace("{{canonical}}", ORIGIN + here).replace("{{alts}}", links).replace("{{alts_json}}", html.escape(json.dumps(alts)))
            .replace("{{extra_head}}", extra_head)
            .replace("{{blog}}", ui["blog"]).replace("{{home}}", url(None, lang, LANGS))
            .replace("{{toc}}", ui["toc"]).replace("{{fold}}", ui["fold"]).replace("{{open}}", ui["open"])
            .replace("{{switch}}", ui["lang"]).replace("{{switch_lang}}", other)
            .replace("{{switch_off}}", "" if other in alts else " aria-disabled=\"true\"")
            .replace("{{only}}", UI[other]["only"] if other not in alts else "")
            .replace("{{top}}", ui["top"]).replace("{{skip}}", ui["skip"])
            .replace("{{nav}}", nav).replace("{{main}}", main))


def fver(f: Path) -> str:
    """文件内容的短哈希，拼在地址后面，内容变了地址就变。"""
    import hashlib
    return hashlib.sha1(f.read_bytes()).hexdigest()[:8]


def by_title(t: str) -> str:
    """"题目 by 作者"：作者一段用小号暗金。"""
    main, _, by = t.partition(" by ")
    return inline(main) + (f' <span class="by">by {inline(by)}</span>' if by else "")


def sidebar(posts, lang, current=None):
    """左侧书目（照方舆日志）：每篇一项，可展开看各节；当前这篇默认展开。"""
    ui = UI[lang]
    items = []
    for p in posts:
        L = lang if lang in p["langs"] else p["langs"][0]
        meta = p["meta"][L]
        href = url(p["slug"], L, p["langs"])
        cur = p["slug"] == current
        tag = "" if L == lang else f'<span class="tag">{UI[lang]["langs"][L]}</span>'
        base = "" if cur else href
        sub = "".join(f'<li><a href="{base}#{sid}">{inline(name)}</a></li>' for sid, name in p["toc"][L])
        items.append(f'<li class="post{" cur" if cur else ""}"><details{" open" if cur else ""}><summary>'
                     f'<a href="{href}"{" aria-current=page" if cur else ""}><span class="d">{meta["date"]}</span>'
                     f'<span class="t">{by_title(meta["title"])}{tag}</span></a></summary><ol>{sub}</ol></details></li>')
    return f'<p class="nav-h">{ui["posts"]}</p><ol class="posts">{"".join(items)}</ol>'


def build(out: Path) -> None:
    posts = []
    for d in sorted((p for p in BLOG.iterdir() if p.is_dir()), reverse=True):
        langs = tuple(L for L in LANGS if (d / f"{L}.md").exists())
        if not langs:
            continue
        meta, body = {}, {}
        for L in langs:
            meta[L], body[L] = read_post(d / f"{L}.md")
        covers = {L: f"/blog/{d.name}/cover-{L}.jpg" for L in langs if (d / f"cover-{L}.jpg").exists()}   # 封面：tools/make_cover.py 生成
        th = f"/blog/{d.name}/thumb.jpg" if (d / "thumb.jpg").exists() else None
        rendered = {L: render(body[L], UI[L]) for L in langs}
        posts.append({"slug": d.name, "langs": langs, "meta": meta, "body": body, "covers": covers, "thumb": th,
                      "html": {L: v[0] for L, v in rendered.items()}, "toc": {L: v[1] for L, v in rendered.items()}})

    if out.exists():
        shutil.rmtree(out)
    (out / "blog/assets").mkdir(parents=True)
    pages: dict[str, str] = {}

    for p in posts:
        alts = {L: url(p["slug"], L, p["langs"]) for L in p["langs"]}
        for L in p["langs"]:
            ui, m = UI[L], p["meta"][L]
            content = p["html"][L]
            t, _, by = m["title"].partition(" by ")
            byline = f'<span class="by">by {inline(by)}</span>' if by else ""
            head = (f'<header class="cover"><p class="date">{m["date"]}</p><h1>{inline(t)}{byline}</h1>'
                    f'<p class="sub">{inline(m.get("subtitle", ""))}</p></header>')
            main = f'<article class="post-body">{head}{content}</article>'
            og = (f'<meta property="og:type" content="article"><meta property="og:title" content="{html.escape(m["title"])}">'
                  f'<meta property="og:description" content="{html.escape(m.get("description", ""))}">'
                  f'<meta property="og:url" content="{ORIGIN}{alts[L]}"><meta property="og:site_name" content="gyang.ai">')
            cv = p["covers"].get(L)
            if cv:
                og += (f'<meta property="og:image" content="{ORIGIN}{cv}"><meta property="og:image:width" content="1200">'
                       f'<meta property="og:image:height" content="630"><meta name="twitter:card" content="summary_large_image">'
                       f'<meta name="twitter:image" content="{ORIGIN}{cv}">')
            pages[alts[L]] = page(lang=L, title=f'{m["title"]} · gyang.ai', desc=m.get("description", ""), alts=alts,
                                  nav=sidebar(posts, L, p["slug"]), main=main, here=alts[L], extra_head=og)

    for L in LANGS:
        ui = UI[L]
        rows = []
        for p in posts:
            PL = L if L in p["langs"] else p["langs"][0]
            m = p["meta"][PL]
            tag = "" if PL == L else f' <span class="tag">{ui["langs"][PL]}</span>'
            img = (f'<img src="{p["thumb"]}?v={fver(BLOG / p["slug"] / "thumb.jpg")}" width="600" height="400" alt="" loading="lazy">' if p["thumb"]
                   else '<span class="noimg" aria-hidden="true"></span>')
            rows.append(f'<li class="juan">{img}<div><p class="dates">{m["date"]}</p>'
                        f'<h2><a href="{url(p["slug"], PL, p["langs"])}">{by_title(m["title"])}</a>{tag}</h2>'
                        f'<p class="blurb">{inline(m.get("blurb", m.get("subtitle", "")))}</p></div></li>')
        main = f'<div class="index"><header class="cover"><h1>{ui["blog"]}</h1></header><ol class="shelf">{"".join(rows)}</ol></div>'
        alts = {K: url(None, K, LANGS) for K in LANGS}
        pages[alts[L]] = page(lang=L, title=f'{ui["blog"]} · gyang.ai', desc="gyang.ai blog", alts=alts,
                              nav=sidebar(posts, L), main=main, here=alts[L])

    for u, doc in pages.items():
        f = out / u.strip("/") / "index.html"
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(doc, encoding="utf-8")
    for p in posts:
        for cv in [*p["covers"].values(), *([p["thumb"]] if p["thumb"] else [])]:
            shutil.copy(BLOG / cv.removeprefix("/blog/"), out / cv.lstrip("/"))
    for a in ("blog.css", "blog.js"):
        shutil.copy(SITE / a, out / "blog/assets" / a)
    (out / "blog/assets/cast").mkdir()
    for name in USED:
        shutil.copy(CAST / f"{name}.webp", out / "blog/assets/cast" / f"{name}.webp")
    (out / "_redirects").write_text("/ /blog/ 302\n")

    chars = set()
    for doc in pages.values():
        chars |= set(html.unescape(re.sub(r"<[^>]+>", " ", re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", doc, flags=re.S))))
    chars |= set(" ←→↑·…—“”‘’「」（）《》，。、；：？！") | {chr(c) for c in range(0x20, 0x7F)}
    subset_fonts(chars, out / "blog/assets/fonts")
    print(f"{len(pages)} 页 → {out}")


def subset_fonts(chars: set[str], out: Path) -> None:
    out.mkdir(parents=True)
    text = "".join(sorted(c for c in chars if not c.isspace() or c == " "))
    missing = []
    for face, src in FONTS.items():
        if not src.exists():
            raise BuildError(f"缺字体源文件：{src}（可用环境变量 GYANG_FONTS 指定目录）")
        opt = subset.Options()
        opt.flavor = "woff2"
        opt.layout_features = ["*"]
        font = subset.load_font(str(src), opt)
        cmap = font.getBestCmap()
        missing += [f"{face}:{c}" for c in text if ord(c) > 0x7F and ord(c) not in cmap and c not in "“”‘’"]
        sub = subset.Subsetter(opt)
        sub.populate(text=text)
        sub.subset(font)
        subset.save_font(font, str(out / f"{face}.woff2"), opt)
    if missing:
        raise BuildError("字体缺字：" + " ".join(sorted(set(missing))[:40]))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(ROOT / "dist"))
    a = ap.parse_args()
    try:
        build(Path(a.out))
    except BuildError as e:
        print("构建失败：", e, file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()

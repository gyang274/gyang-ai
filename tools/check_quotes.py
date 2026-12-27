"""核对日志里的原话：每个 ::: say、::: stage 块按 "……" 切成片段，每段都必须逐字出现在会话记录里。

比对时忽略标点、空白和全半角差别（会话里打字用半角标点，日志展示用全角）。
用法：python3 tools/check_quotes.py blog/<slug>/zh.md <会话记录.jsonl>
会话记录是 Claude Code 的 ~/.claude/projects/<项目>/<会话 id>.jsonl，只在本机，不进仓库。
"""

from __future__ import annotations

import json
import re
import sys
import unicodedata


def norm(s: str) -> str:
    s = unicodedata.normalize("NFKC", s)
    return "".join(ch for ch in s if not (unicodedata.category(ch)[0] in "PZS" or ch.isspace())).lower()


def transcript(path: str) -> dict[str, str]:
    """按发言人拼出全文：human = 用户消息，opus = 助手文字。"""
    text = {"human": [], "opus": []}
    for line in open(path, encoding="utf-8"):
        try:
            d = json.loads(line)
        except json.JSONDecodeError:
            continue
        who = {"user": "human", "assistant": "opus"}.get(d.get("type"))
        if not who:
            continue
        c = d["message"]["content"]
        parts = [c] if isinstance(c, str) else [x.get("text", "") for x in c if x.get("type") == "text"]
        text[who] += parts
    return {k: norm("\n".join(v)) for k, v in text.items()}


def says(md: str):
    lines = md.splitlines()
    i = 0
    while i < len(lines):
        m = re.match(r"^::: *(?:say|stage) +([a-z]+)", lines[i])
        if m:
            j = i + 1
            while lines[j].strip() != ":::":
                j += 1
            yield i + 1, m.group(1), "\n".join(lines[i + 1 : j])
            i = j
        i += 1


def main() -> int:
    md, jl = sys.argv[1], sys.argv[2]
    src = transcript(jl)
    bad = 0
    n = 0
    for ln, who, body in says(open(md, encoding="utf-8").read()):
        for frag in re.split(r"……", body):
            f = norm(frag)
            if not f:
                continue
            n += 1
            if f not in src[who]:
                bad += 1
                print(f"{md}:{ln} [{who}] 找不到：{frag.strip()[:60]}")
    print(f"{n} 段原话，{bad} 段对不上")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())

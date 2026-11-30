#!/usr/bin/env python3
"""Put Markdown on the clipboard as Discord message text.

Discord reads its own Markdown subset out of message text and ignores HTML, so
the message is copied as plain text carrying Discord's own markers.

Usage:
  discord_paste.py file.md
  cat file.md | discord_paste.py
  discord_paste.py --self-test
"""

import clipboard
import re
import sys
import unicodedata

# Doubled markers stay literal so identifiers like __init__ survive as typed.
INLINE = re.compile(
    r"`(?P<code>[^`\n]+)`"
    r"|\[(?P<text>[^\]\n]+)\]\((?P<href>[^)\s]+)\)"
    r"|\*\*(?P<bold>[^*\n]+)\*\*"
    r"|~~(?P<strike>[^~\n]+)~~"
    r"|\|\|(?P<spoiler>[^|\n]+)\|\|"
    r"|(?<![\w_])[*_](?![*_])(?P<italic>[^*_\n]+)(?<![*_])[*_](?![\w_])"
)
TAGS = {"bold": "**%s**", "italic": "*%s*", "strike": "~~%s~~", "spoiler": "||%s||"}

DONE_MESSAGE = (
    "Discord-ready text copied — paste into the Discord message box with Cmd+V / Ctrl+V "
    "(or middle click on Linux)."
)


def escape(text):
    """Escape a run of source text so Discord shows its characters instead of formatting them."""
    text = re.sub(r"([\\*_~`|])", r"\\\1", text)
    text = re.sub(r"(?m)^(#{1,3}|[-*+]|>)(?= )", r"\\\1", text)
    return re.sub(r"(?m)^(\d+)([.)]) ", r"\1\\\2 ", text)


def inline(text):
    parts, pos = [], 0
    for m in INLINE.finditer(text):
        parts.append(escape(text[pos:m.start()]))
        if m.group("code") is not None:
            parts.append("`%s`" % m.group("code"))
        elif m.group("href") is not None:
            parts.append("[%s](%s)" % (inline(m.group("text")), m.group("href")))
        else:
            name = next(n for n in TAGS if m.group(n) is not None)
            parts.append(TAGS[name] % inline(m.group(name)))
        pos = m.end()
    parts.append(escape(text[pos:]))
    return "".join(parts)


def plain(text):
    """Drop inline markers; used inside code blocks, where Discord formats nothing."""

    def strip(m):
        if m.group("code") is not None:
            return m.group("code")
        if m.group("href") is not None:
            return plain(m.group("text"))
        return plain(next(g for g in m.groups() if g is not None))

    return INLINE.sub(strip, text)


def row_cells(line):
    return [c.strip() for c in line.strip().strip("|").split("|")]


def width(s):
    # shortcut: VS16 counted as widening a narrow base (⚠️); ZWJ emoji sequences will misalign, fine for status emoji.
    w = sum(2 if unicodedata.east_asian_width(c) in "WF" else 0 if unicodedata.category(c) in ("Mn", "Me", "Cf") else 1 for c in s)
    return w + s.count("\ufe0f")


def grid(rows):
    """Monospace table for code blocks; Discord has no table syntax and formats nothing in code."""
    rows = [[plain(c) for c in r] for r in rows]
    cols = max(map(len, rows))
    rows = [r + [""] * (cols - len(r)) for r in rows]
    widths = [max(width(r[i]) for r in rows) for i in range(cols)]

    def fmt(r):
        return " | ".join(c + " " * (w - width(c)) for c, w in zip(r, widths)).rstrip()

    return [fmt(rows[0]), "-+-".join("-" * w for w in widths)] + [fmt(r) for r in rows[1:]]


def item(line):
    return re.match(r"(\s*)([-*+]|\d+[.)]) ", line)


def to_discord(md):
    lines = md.splitlines()
    out, i = [], 0
    while i < len(lines):
        line = lines[i]
        stripped = line.strip()

        if not stripped:
            out.append("")
            i += 1
        elif stripped.startswith("```"):
            body, i = [], i + 1
            while i < len(lines) and not lines[i].strip().startswith("```"):
                body.append(lines[i])
                i += 1
            i += 1
            out += ["```" + stripped[3:].strip()] + body + ["```"]
        elif m := re.match(r"(#{1,6}) +(.*)", stripped):
            out.append("#" * min(len(m.group(1)), 3) + " " + inline(m.group(2)))
            i += 1
        elif stripped.startswith("|") and i + 1 < len(lines) and re.fullmatch(r"\|[\s:|-]+\|", lines[i + 1].strip()):
            rows = [row_cells(stripped)]
            i += 2
            while i < len(lines) and lines[i].strip().startswith("|"):
                rows.append(row_cells(lines[i]))
                i += 1
            out += ["```"] + grid(rows) + ["```"]
        elif item(line):
            while i < len(lines) and item(lines[i]):
                m = item(lines[i])
                indent, marker = m.groups()
                marker = "-" if marker in "-*+" else marker
                out.append("  " * (len(indent) // 2) + marker + " " + inline(lines[i][m.end():]))
                i += 1
        elif stripped.startswith("> "):
            while i < len(lines) and lines[i].strip().startswith("> "):
                out.append("> " + inline(lines[i].strip()[2:]))
                i += 1
        else:
            out.append(inline(stripped))
            i += 1
    return "\n".join(out).strip("\n")


def paste(md):
    clipboard.write_text(to_discord(md))


def self_test():
    assert to_discord("# Title\n## Two\n#### Deep") == "# Title\n## Two\n### Deep"
    assert to_discord("**bold** *it* ~~no~~ ||secret|| `c`") == "**bold** *it* ~~no~~ ||secret|| `c`"
    assert to_discord("snake_case, __init__ and 2 * 3") == "snake\\_case, \\_\\_init\\_\\_ and 2 \\* 3"
    assert to_discord("[**docs**](https://example.com?a=1&b=2)") == (
        "[**docs**](https://example.com?a=1&b=2)"
    )
    assert to_discord("- one\n  - nested\n1. first") == "- one\n  - nested\n1. first"
    assert to_discord("> quoted\n> more") == "> quoted\n> more"
    assert to_discord("```python\nx = 1\n```") == "```python\nx = 1\n```"
    assert to_discord("**- not a bullet**") == "**\\- not a bullet**"
    assert to_discord("> 2. not a list") == "> 2\\. not a list"
    assert to_discord("| a | bb |\n|---|---|\n| ✅ | **2** |\n| ⚠️ x |") == (
        "```\na    | bb\n-----+---\n✅   | 2\n⚠️ x |\n```"
    )
    assert to_discord("`**not bold**`") == "`**not bold**`"
    assert to_discord("a\n\nb") == "a\n\nb"
    print("ok")


def main(args):
    if args and args[0] == "--self-test":
        self_test()
    else:
        md = open(args[0], encoding="utf-8").read() if args else sys.stdin.read()
        paste(md)
        print(DONE_MESSAGE, file=sys.stderr)


if __name__ == "__main__":
    main(sys.argv[1:])

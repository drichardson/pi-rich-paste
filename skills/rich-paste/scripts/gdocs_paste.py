#!/usr/bin/env python3
"""Put Markdown on the clipboard as HTML and text for pasting into Google Docs.

Docs imports semantic HTML into its own document model, so headings, lists,
tables and links become native Docs structures instead of styled characters.

Usage:
  gdocs_paste.py file.md
  cat file.md | gdocs_paste.py
  gdocs_paste.py --self-test
"""

import clipboard
import html
import re
import sys

# Doubled markers stay literal so identifiers like __init__ survive as typed.
INLINE = re.compile(
    r"`(?P<code>[^`\n]+)`"
    r"|\[(?P<text>[^\]\n]+)\]\((?P<href>[^)\s]+)\)"
    r"|\*\*(?P<bold>[^*\n]+)\*\*"
    r"|~~(?P<strike>[^~\n]+)~~"
    r"|\|\|(?P<spoiler>[^|\n]+)\|\|"
    r"|(?<![\w_])[*_](?![*_])(?P<italic>[^*_\n]+)(?<![*_])[*_](?![\w_])"
)
TAGS = {
    "bold": "<strong>%s</strong>",
    "italic": "<em>%s</em>",
    "strike": '<s style="text-decoration:line-through">%s</s>',
}
# Docs keeps a font from pasted HTML, which is how inline code and code blocks read as code.
MONO = "font-family:'Courier New',monospace"
BLOCK = re.compile(r"\s*(#{1,6} |([-*+]|\d+[.)]) |> |\||```)")
ITEM = re.compile(r"(\s*)([-*+]|\d+[.)]) (.*)")

DONE_MESSAGE = (
    "Google Docs-ready rich text copied — paste into the document with Cmd+V / Ctrl+V "
    "(or middle click on Linux)."
)


def inline(text):
    parts, pos = [], 0
    for m in INLINE.finditer(text):
        parts.append(html.escape(text[pos:m.start()]))
        if m.group("code") is not None:
            parts.append('<code style="%s">%s</code>' % (MONO, html.escape(m.group("code"))))
        elif m.group("href") is not None:
            parts.append('<a href="%s">%s</a>' % (html.escape(m.group("href"), True), inline(m.group("text"))))
        elif m.group("spoiler") is not None:
            parts.append(inline(m.group("spoiler")))
        else:
            name = next(n for n in TAGS if m.group(n) is not None)
            parts.append(TAGS[name] % inline(m.group(name)))
        pos = m.end()
    parts.append(html.escape(text[pos:]))
    return "".join(parts)


def plain(text):
    """Inline text for the plain-text flavour, which carries no Docs structure."""

    def strip(m):
        if m.group("code") is not None:
            return m.group("code")
        if m.group("href") is not None:
            return "%s (%s)" % (plain(m.group("text")), m.group("href"))
        return plain(next(g for g in m.groups() if g is not None))

    return INLINE.sub(strip, text)


def row_cells(line):
    return [c.strip() for c in line.strip().strip("|").split("|")]


def list_html(entries, i, level):
    """One list, with deeper entries nested inside the item they belong to."""
    tag = "ol" if entries[i][1] not in "-*+" else "ul"
    parts, open_item = ["<%s>" % tag], False
    while i < len(entries) and entries[i][0] >= level:
        depth, _, text = entries[i]
        if depth > level:
            nested, i = list_html(entries, i, depth)
            parts.append(nested)
            continue
        if open_item:
            parts.append("</li>")
        parts.append("<li>" + inline(text))
        open_item = True
        i += 1
    if open_item:
        parts.append("</li>")
    parts.append("</%s>" % tag)
    return "".join(parts), i


def table_html(head, rows):
    def cells(tag, values):
        return "".join("<%s>%s</%s>" % (tag, inline(v), tag) for v in values)

    return '<table border="1" cellpadding="4" cellspacing="0"><thead><tr>%s</tr></thead><tbody>%s</tbody></table>' % (
        cells("th", head),
        "".join("<tr>%s</tr>" % cells("td", row) for row in rows),
    )


def to_html(md):
    lines = md.splitlines()
    out, i = [], 0
    while i < len(lines):
        line = lines[i]
        stripped = line.strip()

        if not stripped:
            i += 1
        elif stripped.startswith("```"):
            body, i = [], i + 1
            while i < len(lines) and not lines[i].strip().startswith("```"):
                body.append(lines[i])
                i += 1
            i += 1
            out.append('<pre style="%s">%s</pre>' % (MONO, html.escape("\n".join(body))))
        elif m := re.match(r"(#{1,6}) +(.*)", stripped):
            level = len(m.group(1))
            out.append("<h%d>%s</h%d>" % (level, inline(m.group(2)), level))
            i += 1
        elif stripped.startswith("|") and i + 1 < len(lines) and re.fullmatch(r"\|[\s:|-]+\|", lines[i + 1].strip()):
            head = row_cells(stripped)
            i += 2
            rows = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                rows.append(row_cells(lines[i]))
                i += 1
            out.append(table_html(head, rows))
        elif ITEM.match(line):
            j, matches, indents = i, [], []
            while j < len(lines) and ITEM.match(lines[j]):
                matches.append(ITEM.match(lines[j]))
                if matches[-1].group(1):
                    indents.append(len(matches[-1].group(1)))
                j += 1
            unit = min(indents) if indents else 1
            entries = []
            for m in matches:
                # A jump of several spaces deepens the list once, so 2- and 4-space sources both nest.
                level = min(len(m.group(1)) // unit, entries[-1][0] + 1) if entries else 0
                if entries and level == 0 and (m.group(2) in "-*+") != (entries[0][1] in "-*+"):
                    break
                entries.append((level, m.group(2), m.group(3)))
            i += len(entries)
            out.append(list_html(entries, 0, 0)[0])
        elif stripped.startswith("> "):
            quote = []
            while i < len(lines) and lines[i].strip().startswith("> "):
                quote.append(lines[i].strip()[2:])
                i += 1
            out.append("<blockquote>%s</blockquote>" % "<br>".join(inline(q) for q in quote))
        else:
            para = [stripped]
            i += 1
            while i < len(lines) and lines[i].strip() and not BLOCK.match(lines[i]):
                para.append(lines[i].strip())
                i += 1
            out.append("<p>%s</p>" % "<br>".join(inline(p) for p in para))
    return "<html><body>%s</body></html>" % "".join(out)


def to_text(md):
    lines = md.splitlines()
    out, i = [], 0
    while i < len(lines):
        stripped = lines[i].strip()
        if not stripped:
            out.append("")
            i += 1
        elif stripped.startswith("```"):
            i += 1
            while i < len(lines) and not lines[i].strip().startswith("```"):
                out.append(lines[i])
                i += 1
            i += 1
        elif m := re.match(r"#{1,6} +(.*)", stripped):
            out.append(plain(m.group(1)))
            i += 1
        elif stripped.startswith("|") and i + 1 < len(lines) and re.fullmatch(r"\|[\s:|-]+\|", lines[i + 1].strip()):
            out.append(" | ".join(plain(c) for c in row_cells(stripped)))
            i += 2
            while i < len(lines) and lines[i].strip().startswith("|"):
                out.append(" | ".join(plain(c) for c in row_cells(lines[i])))
                i += 1
        elif ITEM.match(lines[i]):
            indent, marker, text = ITEM.match(lines[i]).groups()
            out.append(indent + marker + " " + plain(text))
            i += 1
        elif stripped.startswith("> "):
            out.append(plain(stripped[2:]))
            i += 1
        else:
            out.append(plain(stripped))
            i += 1
    return "\n".join(out).strip("\n")


def to_gdocs(md):
    return to_html(md), to_text(md)


def paste(md):
    body, text = to_gdocs(md)
    clipboard.write(body, text)


def self_test():
    head, text = to_gdocs(
        "# Title\n\n**bold** *it* ~~no~~ ||secret|| `c` [l](http://x?a=1&b=2) 5 < 6\n\n"
        "- one\n  - nested\n1. first\n\n> quoted\n\n| a | b |\n|---|---|\n| 1 | 2 |\n\n```\nx = 1\n```\n"
    )
    for expected in (
        "<h1>Title</h1>",
        "<strong>bold</strong>",
        "<em>it</em>",
        '<s style="text-decoration:line-through">no</s>',
        "secret",
        '<code style="%s">c</code>' % MONO,
        '<a href="http://x?a=1&amp;b=2">l</a>',
        "5 &lt; 6",
        "<ul><li>one<ul><li>nested</li></ul></li></ul>",
        "<ol><li>first</li></ol>",
        "<blockquote>quoted</blockquote>",
        "<th>a</th>",
        "<td>2</td>",
        '<pre style="%s">x = 1</pre>' % MONO,
    ):
        assert expected in head, "missing %r in %s" % (expected, head)
    assert text == (
        "Title\n\nbold it no secret c l (http://x?a=1&b=2) 5 < 6\n\n"
        "- one\n  - nested\n1. first\n\nquoted\n\na | b\n1 | 2\n\nx = 1"
    ), text
    assert to_html("__init__ and snake_case") == "<html><body><p>__init__ and snake_case</p></body></html>"
    assert to_html("plain\nlines") == "<html><body><p>plain<br>lines</p></body></html>"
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

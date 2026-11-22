#!/usr/bin/env python3
"""Put Markdown on the clipboard as rich text (HTML + plain text) for pasting into Slack.

Usage:
  slack_paste.py file.md
  cat file.md | slack_paste.py
  slack_paste.py --self-test
"""

import base64
import html
import json
import os
import platform
import re
import shutil
import struct
import subprocess
import sys
import unicodedata

# Bold, strike and italic runs are formatted again inside, so a link or code in bold keeps working.
INLINE = re.compile(
    r"`(?P<code>[^`]+)`"
    r"|\[(?P<text>[^\]]+)\]\((?P<href>[^)\s]+)\)"
    r"|\*\*(?P<bold>[^*]+)\*\*"
    r"|~~(?P<strike>[^~]+)~~"
    r"|(?<!\w)[*_](?P<italic>[^*_\n]+)[*_](?!\w)"
    r"|(?P<br>\x00br\x00)"
)
TAGS = {"code": "code", "bold": "b", "strike": "s", "italic": "i"}
BLOCK = re.compile(r"\s*(#{1,6} |([-*+]|\d+[.)]) |> |\||```)")


def inline(text):
    parts, pos = [], 0
    for m in INLINE.finditer(text):
        parts.append(html.escape(text[pos:m.start()]))
        if m.group("br"):
            parts.append("<br>")
        elif m.group("href") is not None:
            parts.append('<a href="%s">%s</a>' % (html.escape(m.group("href"), True), html.escape(m.group("text"))))
        else:
            name = next(n for n in TAGS if m.group(n) is not None)
            body = html.escape(m.group(name)) if name == "code" else inline(m.group(name))
            parts.append("<%s>%s</%s>" % (TAGS[name], body, TAGS[name]))
        pos = m.end()
    parts.append(html.escape(text[pos:]))
    return "".join(parts)


def row_cells(line):
    return [c.strip() for c in line.strip().strip("|").split("|")]


def plain(text):
    def strip(m):
        if m.group("br"):
            return " "
        if m.group("code") is not None:
            return m.group("code")
        if m.group("href") is not None:
            return m.group("text")
        return plain(next(g for g in m.groups() if g is not None))

    return INLINE.sub(strip, text)


def width(s):
    # shortcut: VS16 counted as widening a narrow base (⚠️); ZWJ emoji sequences will misalign, fine for status emoji.
    w = sum(2 if unicodedata.east_asian_width(c) in "WF" else 0 if unicodedata.category(c) in ("Mn", "Me", "Cf") else 1 for c in s)
    return w + s.count("\ufe0f")


def grid(rows):
    """Monospace table for Slack code blocks; inline markdown is dropped since code blocks can't style it."""
    rows = [[plain(c) for c in r] for r in rows]
    cols = max(map(len, rows))
    rows = [r + [""] * (cols - len(r)) for r in rows]
    widths = [max(width(r[i]) for r in rows) for i in range(cols)]

    def fmt(r):
        return " | ".join(c + " " * (w - width(c)) for c, w in zip(r, widths)).rstrip()

    return [fmt(rows[0]), "-+-".join("-" * w for w in widths)] + [fmt(r) for r in rows[1:]]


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
            out.append("<pre><code>%s</code></pre>" % html.escape("\n".join(body)))
        elif re.match(r"#{1,6} ", stripped):
            marker, text = stripped.split(" ", 1)
            level = min(len(marker), 6)
            out.append("<h%d>%s</h%d>" % (level, inline(text), level))
            i += 1
        elif stripped.startswith("|") and i + 1 < len(lines) and re.fullmatch(r"\|[\s:|-]+\|", lines[i + 1].strip()):
            head = row_cells(stripped)
            i += 2
            rows = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                rows.append(row_cells(lines[i]))
                i += 1

            def cells(tag, cs):
                return "".join("<%s>%s</%s>" % (tag, inline(c), tag) for c in cs)

            out.append(
                '<table border="1" cellpadding="4" cellspacing="0"><thead><tr>%s</tr></thead><tbody>%s</tbody></table>'
                % (cells("th", head), "".join("<tr>%s</tr>" % cells("td", r) for r in rows))
            )
        elif re.match(r"([-*+]|\d+[.)]) ", stripped):
            ordered = stripped[0] not in "-*+"
            items = []
            while i < len(lines) and re.match(r"\s*([-*+]|\d+[.)]) ", lines[i]):
                items.append(re.sub(r"^\s*([-*+]|\d+[.)]) ", "", lines[i]))
                i += 1
            tag = "ol" if ordered else "ul"
            out.append("<%s>%s</%s>" % (tag, "".join("<li>%s</li>" % inline(x) for x in items), tag))
        elif stripped.startswith("> "):
            quote = []
            while i < len(lines) and lines[i].strip().startswith("> "):
                quote.append(lines[i].strip()[2:])
                i += 1
            out.append("<blockquote>%s</blockquote>" % inline(" ".join(quote)))
        else:
            para = [stripped]
            i += 1
            while i < len(lines) and lines[i].strip() and not BLOCK.match(lines[i]):
                para.append(lines[i].strip())
                i += 1
            out.append("<p>%s</p>" % inline("\x00br\x00".join(para)))
    return "<html><body>%s</body></html>" % "".join(out)


DELTA_ATTRS = {"code": "code", "bold": "bold", "strike": "strike", "italic": "italic"}


def delta_inline(text, extra=None):
    ops, pos = [], 0

    def add(s, attrs=None):
        if s:
            attrs = {**(extra or {}), **(attrs or {})}
            ops.append({"attributes": attrs, "insert": s} if attrs else {"insert": s})

    for m in INLINE.finditer(text):
        add(text[pos:m.start()])
        if m.group("br"):
            add("\n")
        elif m.group("href") is not None:
            add(m.group("text"), {"link": m.group("href")})
        else:
            name = next(n for n in DELTA_ATTRS if m.group(n) is not None)
            if name == "code":
                add(m.group(name), {"code": True})
            else:
                ops.extend(delta_inline(m.group(name), {**(extra or {}), DELTA_ATTRS[name]: True}))
        pos = m.end()
    add(text[pos:])
    return ops


def to_delta(md):
    """Slack's native clipboard format: a Quill delta; block styles ride on each line's trailing newline."""
    lines = md.splitlines()
    ops, i = [], 0

    def nl(attrs=None):
        ops.append({"attributes": attrs, "insert": "\n"} if attrs else {"insert": "\n"})

    while i < len(lines):
        stripped = lines[i].strip()
        if not stripped:
            if ops:
                nl()
            i += 1
        elif stripped.startswith("```"):
            i += 1
            while i < len(lines) and not lines[i].strip().startswith("```"):
                if lines[i]:
                    ops.append({"insert": lines[i]})
                nl({"code-block": True})
                i += 1
            i += 1
        elif re.match(r"#{1,6} ", stripped):
            ops += delta_inline(stripped.split(" ", 1)[1], {"bold": True})
            nl()
            i += 1
        elif stripped.startswith("|") and i + 1 < len(lines) and re.fullmatch(r"\|[\s:|-]+\|", lines[i + 1].strip()):
            # Slack's composer has no tables, so render an aligned grid in a code block.
            rows = [row_cells(stripped)]
            i += 2
            while i < len(lines) and lines[i].strip().startswith("|"):
                rows.append(row_cells(lines[i]))
                i += 1
            for line in grid(rows):
                ops.append({"insert": line})
                nl({"code-block": True})
        elif m := re.match(r"([-*+]|\d+[.)]) ", stripped):
            ops += delta_inline(stripped[m.end():])
            nl({"list": "bullet" if stripped[0] in "-*+" else "ordered"})
            i += 1
        elif stripped.startswith("> "):
            ops += delta_inline(stripped[2:])
            nl({"blockquote": True})
            i += 1
        else:
            ops += delta_inline(stripped)
            nl()
            i += 1
    return {"ops": ops}


def chromium_custom_data(pairs):
    """Chromium's web-custom-data pickle: u32 payload size, u32 count, then u32-length UTF-16LE strings padded to 4."""
    body = struct.pack("<I", len(pairs))
    for s in (s for pair in pairs for s in pair):
        raw = s.encode("utf-16le")
        body += struct.pack("<I", len(raw) // 2) + raw + b"\0" * (-len(raw) % 4)
    return struct.pack("<I", len(body)) + body


def cf_html(body):
    """Windows CF_HTML needs byte offsets into its own header."""
    header = (
        "Version:0.9\r\nStartHTML:{:010d}\r\nEndHTML:{:010d}\r\n"
        "StartFragment:{:010d}\r\nEndFragment:{:010d}\r\n"
    )
    doc = "<!--StartFragment-->" + body + "<!--EndFragment-->"
    start = len(header.format(0, 0, 0, 0).encode())
    end = start + len(doc.encode())
    return header.format(start, end, start + len("<!--StartFragment-->"), end - len("<!--EndFragment-->")) + doc


MAC_COPY = """
ObjC.import("AppKit");
const env = $.NSProcessInfo.processInfo.environment;
const get = k => $.NSData.alloc.initWithBase64EncodedStringOptions(env.objectForKey(k), 0);
const pb = $.NSPasteboard.generalPasteboard;
pb.clearContents;
pb.setDataForType(get("SP_HTML"), "public.html");
pb.setDataForType(get("SP_TEXT"), "public.utf8-plain-text");
pb.setDataForType(get("SP_CUSTOM"), "org.chromium.web-custom-data");
"""


def copy(body, text, delta):
    system = platform.system()
    if system == "Darwin":
        custom = chromium_custom_data([("public.utf8-plain-text", text), ("slack/texty", json.dumps(delta, ensure_ascii=False))])
        b64 = lambda b: base64.b64encode(b).decode()
        env = dict(os.environ, SP_HTML=b64(body.encode()), SP_TEXT=b64(text.encode()), SP_CUSTOM=b64(custom))
        subprocess.run(["osascript", "-l", "JavaScript", "-e", MAC_COPY], check=True, env=env, stdout=subprocess.DEVNULL)
    elif system == "Windows":
        ps = (
            "Add-Type -AssemblyName System.Windows.Forms;"
            "$h=[Console]::In.ReadToEnd();"
            "$d=New-Object System.Windows.Forms.DataObject;"
            "$d.SetData('HTML Format',$h);"
            "$d.SetData([System.Windows.Forms.DataFormats]::UnicodeText,$env:SLACK_PASTE_TEXT);"
            "[System.Windows.Forms.Clipboard]::SetDataObject($d,$true)"
        )
        run(["powershell", "-NoProfile", "-STA", "-Command", ps], cf_html(body), env_text=text)
    else:
        attempted = 0
        failures = []
        for tool, commands in (
            ("wl-copy", (
                ["wl-copy", "--type", "text/html"],
                ["wl-copy", "--primary", "--type", "text/html"],
            )),
            ("xclip", (
                ["xclip", "-selection", "clipboard", "-t", "text/html"],
                ["xclip", "-selection", "primary", "-t", "text/html"],
            )),
        ):
            if not shutil.which(tool):
                continue
            attempted += 1
            try:
                for command in commands:
                    run(command, body)
            except (OSError, subprocess.CalledProcessError) as error:
                failures.append(error)
        if not attempted:
            sys.exit("install wl-copy (Wayland) and/or xclip (X11) to copy rich text")
        if len(failures) == attempted:
            raise failures[-1]


def run(cmd, stdin=None, env_text=None):
    env = dict(os.environ, SLACK_PASTE_TEXT=env_text) if env_text is not None else None
    subprocess.run(cmd, input=stdin.encode() if stdin else None, check=True, env=env)


def paste(md):
    copy(to_html(md), md.strip(), to_delta(md))


def self_test():
    h = to_html(
        "# Title\n\n**bold** *it* ~~no~~ [l](http://x) 5 < 6\n\n"
        "| a | b |\n|---|---|\n| 1 | 2 |\n\n- one\n- two\n\n> quoted\n\n```\nx=1\n```\n"
    )
    for expected in (
        "<h1>Title</h1>",
        "<b>bold</b>",
        "<i>it</i>",
        "<s>no</s>",
        '<a href="http://x">l</a>',
        "5 &lt; 6",
        "<th>a</th>",
        "<td>2</td>",
        "<ul><li>one</li><li>two</li></ul>",
        "<blockquote>quoted</blockquote>",
        "<pre><code>x=1</code></pre>",
    ):
        assert expected in h, "missing %r in %s" % (expected, h)
    assert to_html("plain\nlines") == "<html><body><p>plain<br>lines</p></body></html>"
    assert to_html("*lead italic*") == "<html><body><p><i>lead italic</i></p></body></html>"
    assert '<b>see <a href="http://x">x</a> now</b>' in to_html("**see [x](http://x) now**")
    assert delta_inline("**see [x](http://x) `c`**") == [
        {"attributes": {"bold": True}, "insert": "see "},
        {"attributes": {"bold": True, "link": "http://x"}, "insert": "x"},
        {"attributes": {"bold": True}, "insert": " "},
        {"attributes": {"bold": True, "code": True}, "insert": "c"},
    ]
    assert plain("**a [b](http://x)**") == "a b"
    d = to_delta("**Patterns**\n- only `custom`\n1. x")["ops"]
    assert d == [
        {"attributes": {"bold": True}, "insert": "Patterns"},
        {"insert": "\n"},
        {"insert": "only "},
        {"attributes": {"code": True}, "insert": "custom"},
        {"attributes": {"list": "bullet"}, "insert": "\n"},
        {"insert": "x"},
        {"attributes": {"list": "ordered"}, "insert": "\n"},
    ], d
    t = [op["insert"] for op in to_delta("| a | bb |\n|---|---|\n| ✅ | **2** |\n| ⚠️ x |")["ops"] if op["insert"] != "\n"]
    assert t == ["a    | bb", "-----+---", "✅   | 2", "⚠️ x |"], t
    blob = chromium_custom_data([("k", "ab")])
    assert blob == struct.pack("<IIIhhI", 20, 1, 1, ord("k"), 0, 2) + "ab".encode("utf-16le"), blob
    print("ok")


def main(args):
    if args and args[0] == "--self-test":
        self_test()
    else:
        md = open(args[0], encoding="utf-8").read() if args else sys.stdin.read()
        paste(md)
        print("Rich text copied — paste into Slack with Cmd+V / Ctrl+V (or middle click on Linux).", file=sys.stderr)


if __name__ == "__main__":
    main(sys.argv[1:])

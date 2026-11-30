#!/usr/bin/env python3
"""Put Markdown on the clipboard as Signal-native rich text.

Usage:
  signal_paste.py file.md
  cat file.md | signal_paste.py
  signal_paste.py --self-test
"""

import clipboard
import html
import re
import sys

DONE_MESSAGE = (
    "Signal-ready rich text copied — paste into the Signal composer with Cmd+V / Ctrl+V "
    "(or middle click on Linux)."
)

INLINE = re.compile(
    r"\[(?P<link_text>[^\]\n]+)\]\((?P<link_href>[^)\s]+)\)"
    r"|`(?P<monospace>[^`\n]+)`"
    r"|\*\*(?P<bold>[^*\n]+)\*\*"
    r"|~~(?P<strike>[^~\n]+)~~"
    r"|\|\|(?P<spoiler>[^|\n]+)\|\|"
    r"|(?<!\w)[*_](?P<italic>[^*_\n]+)[*_](?!\w)"
)
TAGS = {
    "monospace": '<span data-monospace="true">%s</span>',
    "bold": "<strong>%s</strong>",
    "strike": "<s>%s</s>",
    "spoiler": '<span data-spoiler="true">%s</span>',
    "italic": "<em>%s</em>",
}


def inline(text, plain_text=False):
    parts, pos = [], 0
    escape = (lambda s: s) if plain_text else html.escape
    for match in INLINE.finditer(text):
        parts.append(escape(text[pos:match.start()]))
        if match.group("link_href") is not None:
            label = inline(match.group("link_text"), plain_text)
            href = escape(match.group("link_href"))
            parts.append("%s (%s)" % (label, href))
        else:
            name = next(name for name in TAGS if match.group(name) is not None)
            if name == "monospace":
                body = escape(match.group(name))
            else:
                body = inline(match.group(name), plain_text)
            parts.append(body if plain_text else TAGS[name] % body)
        pos = match.end()
    parts.append(escape(text[pos:]))
    return "".join(parts)


def to_signal(md):
    lines = md.splitlines()
    signal_html = "<div>%s</div>" % "<br>".join(inline(line) for line in lines)
    text = "\n".join(inline(line, plain_text=True) for line in lines)
    return signal_html, text


def paste(md):
    signal_html, text = to_signal(md)
    clipboard.write("<html><body>%s</body></html>" % signal_html, text, clipboard.chromium_custom_data([
        ("text/plain", text), ("text/html", "<html><body>%s</body></html>" % signal_html), ("text/signal", signal_html)
    ]))


def self_test():
    example = "regular\n`monospace`\n*italic*\n**bold**\n~~strikethrough~~\n||spoiler||"
    signal_html, text = to_signal(example)
    assert signal_html == (
        "<div>regular<br><span data-monospace=\"true\">monospace</span><br><em>italic</em>"
        "<br><strong>bold</strong><br><s>strikethrough</s><br>"
        "<span data-spoiler=\"true\">spoiler</span></div>"
    )
    assert text == "regular\nmonospace\nitalic\nbold\nstrikethrough\nspoiler"
    assert to_signal("one\n\ntwo")[0] == "<div>one<br><br>two</div>"
    assert to_signal("**bold `code`**")[0] == (
        '<div><strong>bold <span data-monospace="true">code</span></strong></div>'
    )
    assert to_signal("||**secret**||")[0] == (
        '<div><span data-spoiler="true"><strong>secret</strong></span></div>'
    )
    assert to_signal("**<tag> &**")[0] == "<div><strong>&lt;tag&gt; &amp;</strong></div>"
    assert to_signal("[**docs**](https://example.com?a=1&b=2)") == (
        '<div><strong>docs</strong> (https://example.com?a=1&amp;b=2)</div>',
        "docs (https://example.com?a=1&b=2)",
    )


def main(args):
    if args and args[0] == "--self-test":
        self_test()
    else:
        md = open(args[0], encoding="utf-8").read() if args else sys.stdin.read()
        paste(md)
        print(DONE_MESSAGE, file=sys.stderr)


if __name__ == "__main__":
    main(sys.argv[1:])

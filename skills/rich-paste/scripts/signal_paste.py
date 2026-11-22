#!/usr/bin/env python3
"""Put Markdown on the clipboard as Signal-native rich text.

Usage:
  signal_paste.py file.md
  cat file.md | signal_paste.py
  signal_paste.py --self-test
"""

import base64
import html
import os
import platform
import re
import shutil
import struct
import subprocess
import sys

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


def chromium_custom_data(pairs):
    """Chromium's pickled map: lengths are UTF-16 code units and strings are 4-byte aligned."""
    body = struct.pack("<I", len(pairs))
    for string in (string for pair in pairs for string in pair):
        raw = string.encode("utf-16le")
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
pb.setDataForType(get("SIGNAL_PASTE_HTML"), "public.html");
pb.setDataForType(get("SIGNAL_PASTE_TEXT"), "public.utf8-plain-text");
pb.setDataForType(get("SIGNAL_PASTE_CUSTOM"), "org.chromium.web-custom-data");
"""


def run(cmd, stdin=None, env=None):
    subprocess.run(cmd, input=stdin, check=True, env=env)


def copy(signal_html, text):
    system = platform.system()
    body = "<html><body>%s</body></html>" % signal_html
    custom = chromium_custom_data([
        ("text/plain", text),
        ("text/html", body),
        ("text/signal", signal_html),
    ])
    if system == "Darwin":
        b64 = lambda b: base64.b64encode(b).decode()
        env = dict(
            os.environ,
            SIGNAL_PASTE_HTML=b64(body.encode()),
            SIGNAL_PASTE_TEXT=b64(text.encode()),
            SIGNAL_PASTE_CUSTOM=b64(custom),
        )
        run(["osascript", "-l", "JavaScript", "-e", MAC_COPY], env=env)
    elif system == "Windows":
        ps = (
            "Add-Type -AssemblyName System.Windows.Forms;"
            "$h=[Console]::In.ReadToEnd();"
            "$d=New-Object System.Windows.Forms.DataObject;"
            "$d.SetData('HTML Format',$h);"
            "$d.SetData('Chromium Web Custom MIME Data Format',[System.IO.MemoryStream]::new([Convert]::FromBase64String($env:SIGNAL_PASTE_CUSTOM)));"
            "$d.SetData([System.Windows.Forms.DataFormats]::UnicodeText,$env:SIGNAL_PASTE_TEXT);"
            "[System.Windows.Forms.Clipboard]::SetDataObject($d,$true)"
        )
        env = dict(
            os.environ,
            SIGNAL_PASTE_TEXT=text,
            SIGNAL_PASTE_CUSTOM=base64.b64encode(custom).decode(),
        )
        run(["powershell", "-NoProfile", "-STA", "-Command", ps], cf_html(body).encode(), env)
    else:
        attempted = 0
        failures = []
        for tool, commands in (
            ("wl-copy", (
                ["wl-copy", "--type", "chromium/x-web-custom-data"],
                ["wl-copy", "--primary", "--type", "chromium/x-web-custom-data"],
            )),
            ("xclip", (
                ["xclip", "-selection", "clipboard", "-t", "chromium/x-web-custom-data"],
                ["xclip", "-selection", "primary", "-t", "chromium/x-web-custom-data"],
            )),
        ):
            if not shutil.which(tool):
                continue
            attempted += 1
            try:
                for command in commands:
                    run(command, custom)
            except (OSError, subprocess.CalledProcessError) as error:
                failures.append(error)
        if not attempted:
            sys.exit("install wl-copy (Wayland) and/or xclip (X11) to copy Signal rich text")
        if len(failures) == attempted:
            raise failures[-1]


def paste(md):
    copy(*to_signal(md))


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
    blob = chromium_custom_data([("k", "ab")])
    assert blob == struct.pack("<IIIhhI", 20, 1, 1, ord("k"), 0, 2) + "ab".encode("utf-16le"), blob
    size, count = struct.unpack_from("<II", chromium_custom_data([("text/plain", "odd"), ("text/signal", "even 👀")]))
    assert size == len(chromium_custom_data([("text/plain", "odd"), ("text/signal", "even 👀")])) - 4
    assert count == 2
    print("ok")


def main(args):
    if args and args[0] == "--self-test":
        self_test()
    else:
        md = open(args[0], encoding="utf-8").read() if args else sys.stdin.read()
        paste(md)
        print(
            "Signal-ready rich text copied — paste into the Signal composer with Cmd+V / Ctrl+V (or middle click on Linux).",
            file=sys.stderr,
        )


if __name__ == "__main__":
    main(sys.argv[1:])

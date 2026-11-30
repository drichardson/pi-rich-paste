import base64
import os
import wayland_clipboard
import platform
import shutil
import struct
import subprocess
import sys

MAC_COPY = """
ObjC.import("AppKit");
const env = $.NSProcessInfo.processInfo.environment;
const get = k => $.NSData.alloc.initWithBase64EncodedStringOptions(env.objectForKey(k), 0);
const pb = $.NSPasteboard.generalPasteboard;
pb.clearContents;
pb.setDataForType(get("PASTE_HTML"), "public.html");
pb.setDataForType(get("PASTE_TEXT"), "public.utf8-plain-text");
if (env.objectForKey("PASTE_CUSTOM")) pb.setDataForType(get("PASTE_CUSTOM"), "org.chromium.web-custom-data");
"""

MAC_TEXT_COPY = """
ObjC.import("AppKit");
const env = $.NSProcessInfo.processInfo.environment;
const data = $.NSData.alloc.initWithBase64EncodedStringOptions(env.objectForKey("PASTE_TEXT"), 0);
const pb = $.NSPasteboard.generalPasteboard;
pb.clearContents;
pb.setDataForType(data, "public.utf8-plain-text");
"""

WINDOWS_TEXT_COPY = (
    "Add-Type -AssemblyName System.Windows.Forms;"
    "[System.Windows.Forms.Clipboard]::SetText($env:PASTE_TEXT)"
)


def run(cmd, stdin=None, env=None):
    subprocess.run(cmd, input=stdin, check=True, env=env)


def chromium_custom_data(pairs):
    def field(value):
        encoded = value.encode("utf-16le")
        return struct.pack("<I", len(encoded) // 2) + encoded + b"\0" * (-len(encoded) % 4)

    count = len(pairs)
    body = b"".join(field(key) + field(value) for key, value in pairs)
    return struct.pack("<II", 4 + len(body), count) + body


def cf_html(body):
    doc = "<!--StartFragment-->%s<!--EndFragment-->" % body
    header = "Version:0.9\r\nStartHTML:{:010}\r\nEndHTML:{:010}\r\nStartFragment:{:010}\r\nEndFragment:{:010}\r\n"
    start = len(header.format(0, 0, 0, 0).encode())
    end = start + len(doc.encode())
    return header.format(start, end, start + len("<!--StartFragment-->"), end - len("<!--EndFragment-->")) + doc


def write(body, text, custom=None):
    system = platform.system()
    if system == "Darwin":
        b64 = lambda value: base64.b64encode(value).decode()
        env = dict(os.environ, PASTE_HTML=b64(body.encode()), PASTE_TEXT=b64(text.encode()))
        if custom:
            env["PASTE_CUSTOM"] = b64(custom)
        run(["osascript", "-l", "JavaScript", "-e", MAC_COPY], env=env)
    elif system == "Windows":
        ps = (
            "Add-Type -AssemblyName System.Windows.Forms;"
            "$h=[Console]::In.ReadToEnd();"
            "$d=New-Object System.Windows.Forms.DataObject;"
            "$d.SetData('HTML Format',$h);"
            "$d.SetData([System.Windows.Forms.DataFormats]::UnicodeText,$env:PASTE_TEXT);"
            "if ($env:PASTE_CUSTOM) {$d.SetData('Chromium Web Custom MIME Data Format',[System.IO.MemoryStream]::new([Convert]::FromBase64String($env:PASTE_CUSTOM)));}"
            "[System.Windows.Forms.Clipboard]::SetDataObject($d,$true)"
        )
        run(
            ["powershell", "-NoProfile", "-STA", "-Command", ps],
            cf_html(body).encode(),
            dict(os.environ, PASTE_TEXT=text, PASTE_CUSTOM=base64.b64encode(custom).decode() if custom else ""),
        )
    else:
        mime = "chromium/x-web-custom-data" if custom else "text/html"
        _linux(custom or body.encode(), mime)


def write_text(text):
    """Copy plain text only, for apps that read their own markup out of the text."""
    system = platform.system()
    if system == "Darwin":
        encoded = base64.b64encode(text.encode()).decode()
        run(["osascript", "-l", "JavaScript", "-e", MAC_TEXT_COPY], env=dict(os.environ, PASTE_TEXT=encoded))
    elif system == "Windows":
        run(["powershell", "-NoProfile", "-STA", "-Command", WINDOWS_TEXT_COPY], env=dict(os.environ, PASTE_TEXT=text))
    else:
        _linux(text.encode(), "text/plain;charset=utf-8")


def _linux(data, mime):
    if os.environ.get("WAYLAND_DISPLAY"):
        try:
            wayland_clipboard.write(data, mime)
            return
        except OSError:
            pass

    attempted = 0
    failures = []
    for tool, args in (("wl-copy", ["--type", mime]), ("xclip", ["-t", mime])):
        if not shutil.which(tool):
            continue
        attempted += 1
        for primary in (False, True):
            try:
                if tool == "wl-copy":
                    cmd = [tool] + (["--primary"] if primary else []) + args
                else:
                    cmd = [tool, "-selection", "primary" if primary else "clipboard"] + args
                run(cmd, data)
            except (OSError, subprocess.CalledProcessError) as error:
                failures.append(error)
                break

    if not attempted:
        sys.exit("no Wayland data-control or wl-copy/xclip available to write the clipboard")
    if failures and len(failures) == attempted:
        raise failures[-1]

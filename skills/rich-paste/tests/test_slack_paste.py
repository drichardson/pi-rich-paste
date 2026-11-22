#!/usr/bin/env python3
import base64
import json
import platform
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent.parent / "scripts"
sys.path.insert(0, str(SCRIPTS))
import slack_paste  # noqa: E402


def read_custom_data(blob):
    size, count = struct.unpack_from("<II", blob)
    assert size == len(blob) - 4
    pos, out = 8, []
    for _ in range(count * 2):
        (n,) = struct.unpack_from("<I", blob, pos)
        pos += 4
        out.append(blob[pos:pos + 2 * n].decode("utf-16le"))
        pos += 2 * n + (-2 * n % 4)
    return dict(zip(out[::2], out[1::2]))


def test_self_test():
    slack_paste.self_test()


def test_delta_matches_slack_copy():
    # Shape copied from a real Slack message's clipboard.
    ops = slack_paste.to_delta("**Patterns**\n- only `custom` checks\n- look 👀")["ops"]
    assert ops == [
        {"attributes": {"bold": True}, "insert": "Patterns"},
        {"insert": "\n"},
        {"insert": "only "},
        {"attributes": {"code": True}, "insert": "custom"},
        {"insert": " checks"},
        {"attributes": {"list": "bullet"}, "insert": "\n"},
        {"insert": "look 👀"},
        {"attributes": {"list": "bullet"}, "insert": "\n"},
    ]


def test_delta_blocks():
    ops = slack_paste.to_delta("# Hi\n\n> q\n\n[l](http://x)\n\n```\na\n```")["ops"]
    assert {"attributes": {"bold": True}, "insert": "Hi"} in ops
    assert {"attributes": {"blockquote": True}, "insert": "\n"} in ops
    assert {"attributes": {"link": "http://x"}, "insert": "l"} in ops
    assert {"attributes": {"code-block": True}, "insert": "\n"} in ops


def test_custom_data_round_trip():
    pairs = [("public.utf8-plain-text", "odd"), ("slack/texty", "even 👀")]
    assert read_custom_data(slack_paste.chromium_custom_data(pairs)) == dict(pairs)


def test_mac_clipboard_has_slack_format():
    if platform.system() != "Darwin":
        return
    with tempfile.TemporaryDirectory() as tmp:
        md = Path(tmp) / "m.md"
        md.write_text("**Hi**\n- one\n- two\n", encoding="utf-8")
        subprocess.run([sys.executable, str(SCRIPTS / "slack_paste.py"), str(md)], check=True)
        b64 = subprocess.run(
            ["osascript", "-l", "JavaScript", "-e",
             'ObjC.import("AppKit");$.NSPasteboard.generalPasteboard'
             '.dataForType("org.chromium.web-custom-data").base64EncodedStringWithOptions(0).js'],
            check=True, capture_output=True, text=True,
        ).stdout.strip()
        data = read_custom_data(base64.b64decode(b64))
        assert json.loads(data["slack/texty"]) == slack_paste.to_delta(md.read_text())
        assert data["public.utf8-plain-text"] == md.read_text().strip()


if __name__ == "__main__":
    test_self_test()
    test_delta_matches_slack_copy()
    test_delta_blocks()
    test_custom_data_round_trip()
    test_mac_clipboard_has_slack_format()
    print("ok")

import base64
import io
import json
import platform
import struct
import subprocess
import sys
from pathlib import Path

import pytest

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


def test_delta_edge_cases():
    assert slack_paste.delta_inline("a\x00br\x00b") == [
        {"insert": "a"},
        {"insert": "\n"},
        {"insert": "b"},
    ]
    assert slack_paste.plain("`c`") == "c"
    assert slack_paste.plain("\x00br\x00") == " "
    blank = slack_paste.to_delta("x\n\ny")["ops"]
    assert blank == [{"insert": "x"}, {"insert": "\n"}, {"insert": "\n"}, {"insert": "y"}, {"insert": "\n"}]
    fenced = slack_paste.to_delta("```\na\n\nb\n```")["ops"]
    assert sum(1 for op in fenced if op.get("attributes") == {"code-block": True}) == 3


def test_custom_data_round_trip():
    pairs = [("public.utf8-plain-text", "odd"), ("slack/texty", "even 👀")]
    assert read_custom_data(slack_paste.chromium_custom_data(pairs)) == dict(pairs)


def test_copy_backends(mocker):
    body = "<html><body><b>x</b></body></html>"
    delta = slack_paste.to_delta("**x**")

    run = mocker.patch.object(slack_paste.subprocess, "run")
    mocker.patch.object(slack_paste.platform, "system", return_value="Darwin")
    slack_paste.copy(body, "x", delta)
    assert run.call_args.args[0][0] == "osascript"
    assert run.call_args.kwargs["env"]["SP_TEXT"]

    run = mocker.patch.object(slack_paste, "run")
    mocker.patch.object(slack_paste.platform, "system", return_value="Windows")
    slack_paste.copy(body, "x", delta)
    assert isinstance(run.call_args.args[1], str)
    assert run.call_args.kwargs["env_text"] == "x"

    run = mocker.patch.object(slack_paste, "run")
    mocker.patch.object(slack_paste.platform, "system", return_value="Linux")
    mocker.patch.object(slack_paste.shutil, "which", side_effect=lambda name: "/usr/bin/wl-copy" if name == "wl-copy" else None)
    slack_paste.copy(body, "x", delta)
    assert [call.args[0][0] for call in run.call_args_list] == ["wl-copy", "wl-copy"]

    run = mocker.patch.object(slack_paste, "run")
    mocker.patch.object(slack_paste.shutil, "which", side_effect=lambda name: "/usr/bin/xclip" if name == "xclip" else None)
    slack_paste.copy(body, "x", delta)
    assert [call.args[0][0] for call in run.call_args_list] == ["xclip", "xclip"]

    run = mocker.patch.object(slack_paste, "run")
    mocker.patch.object(slack_paste.shutil, "which", side_effect=lambda name: "/usr/bin/" + name)
    slack_paste.copy(body, "x", delta)
    assert [call.args[0][0] for call in run.call_args_list] == ["wl-copy", "wl-copy", "xclip", "xclip"]

    mocker.patch.object(slack_paste.shutil, "which", return_value=None)
    with pytest.raises(SystemExit, match="wl-copy"):
        slack_paste.copy(body, "x", delta)


def test_copy_falls_back_when_wl_copy_fails(mocker):
    body = "<html><body><b>x</b></body></html>"
    delta = slack_paste.to_delta("**x**")
    calls = []

    def fake_run(command, *args, **kwargs):
        calls.append(command[0])
        if command[0] == "wl-copy":
            raise subprocess.CalledProcessError(1, command)

    mocker.patch.object(slack_paste, "run", side_effect=fake_run)
    mocker.patch.object(slack_paste.platform, "system", return_value="Linux")
    mocker.patch.object(slack_paste.shutil, "which", side_effect=lambda name: "/usr/bin/" + name)
    slack_paste.copy(body, "x", delta)
    assert calls == ["wl-copy", "xclip", "xclip"]


def test_copy_raises_when_all_backends_fail(mocker):
    body = "<html><body><b>x</b></body></html>"
    delta = slack_paste.to_delta("**x**")
    mocker.patch.object(slack_paste, "run", side_effect=subprocess.CalledProcessError(1, ["copy"]))
    mocker.patch.object(slack_paste.platform, "system", return_value="Linux")
    mocker.patch.object(slack_paste.shutil, "which", side_effect=lambda name: "/usr/bin/" + name)
    with pytest.raises(subprocess.CalledProcessError):
        slack_paste.copy(body, "x", delta)


def test_run(mocker):
    run = mocker.patch.object(slack_paste.subprocess, "run")
    slack_paste.run(["echo"], stdin="abc", env_text="text")
    assert run.call_args.kwargs["input"] == b"abc"
    assert run.call_args.kwargs["env"]["SLACK_PASTE_TEXT"] == "text"
    slack_paste.run(["echo"])
    assert run.call_args.kwargs["env"] is None


def test_main(mocker, tmp_path):
    path = tmp_path / "message.md"
    path.write_text("**x**", encoding="utf-8")
    paste = mocker.patch.object(slack_paste, "paste")
    slack_paste.main([str(path)])
    paste.assert_called_once_with("**x**")

    paste.reset_mock()
    mocker.patch.object(slack_paste.sys, "stdin", io.StringIO("**y**"))
    slack_paste.main([])
    paste.assert_called_once_with("**y**")

    slack_paste.main(["--self-test"])


@pytest.mark.skipif(platform.system() != "Darwin", reason="macOS clipboard only")
def test_mac_clipboard_has_slack_format(tmp_path):
    md = tmp_path / "m.md"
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

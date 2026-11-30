import base64
import os
import struct
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parent.parent / "scripts"
sys.path.insert(0, str(SCRIPTS))
import clipboard  # noqa: E402


def mac(mocker):
    mocker.patch.object(clipboard.platform, "system", return_value="Darwin")
    return mocker.patch.object(clipboard, "run")


def windows(mocker):
    mocker.patch.object(clipboard.platform, "system", return_value="Windows")
    return mocker.patch.object(clipboard, "run")


def linux(mocker, tools=("wl-copy", "xclip")):
    mocker.patch.object(clipboard.platform, "system", return_value="Linux")
    mocker.patch.object(clipboard.shutil, "which", side_effect=lambda tool: tool if tool in tools else None)
    mocker.patch.object(clipboard.wayland_clipboard, "write", side_effect=OSError("unsupported"))
    return mocker.patch.object(clipboard, "run")


def read_pair(blob, pos):
    (length,) = struct.unpack_from("<I", blob, pos)
    pos += 4
    raw = blob[pos:pos + length * 2]
    return raw.decode("utf-16le"), pos + len(raw) + (-len(raw) % 4)


def test_custom_data_round_trip():
    pairs = [("text/plain", "odd"), ("text/signal", "even 👀")]
    blob = clipboard.chromium_custom_data(pairs)
    size, count = struct.unpack_from("<II", blob)
    assert size == len(blob) - 4
    assert count == 2
    pos = 8
    values = {}
    for _ in range(count):
        key, pos = read_pair(blob, pos)
        value, pos = read_pair(blob, pos)
        values[key] = value
    assert values == dict(pairs)


def test_cf_html_offsets_are_bytes():
    body = "<html><body>hé</body></html>"
    doc = clipboard.cf_html(body).encode()
    fields = doc.split(b"\r\n", 5)
    header, fragment = fields[:5], fields[5]
    offsets = dict(line.split(b":") for line in header[1:])
    start_html, end_html = int(offsets[b"StartHTML"]), int(offsets[b"EndHTML"])
    start, end = int(offsets[b"StartFragment"]), int(offsets[b"EndFragment"])
    assert doc[start_html:end_html] == fragment
    assert doc[start:end] == body.encode()


def test_mac_write_custom(mocker):
    run = mac(mocker)
    clipboard.write("<b>x</b>", "x", b"custom")
    args, kwargs = run.call_args
    assert args[0][:2] == ["osascript", "-l"]
    assert base64.b64decode(kwargs["env"]["PASTE_CUSTOM"]) == b"custom"
    assert base64.b64decode(kwargs["env"]["PASTE_HTML"]) == b"<b>x</b>"


def test_mac_write_html(mocker):
    run = mac(mocker)
    clipboard.write("<b>x</b>", "x")
    assert "PASTE_CUSTOM" not in run.call_args.kwargs["env"]


def test_windows_write_custom(mocker):
    run = windows(mocker)
    clipboard.write("<b>x</b>", "x", b"custom")
    args, kwargs = run.call_args
    assert args[0][:2] == ["powershell", "-NoProfile"]
    assert args[1].startswith(b"Version:0.9")
    assert base64.b64decode(args[2]["PASTE_CUSTOM"]) == b"custom"


def test_windows_write_html(mocker):
    run = windows(mocker)
    clipboard.write("<b>x</b>", "x")
    assert run.call_args.args[2]["PASTE_CUSTOM"] == ""


@pytest.mark.parametrize("tools,expected", [(("wl-copy",), ["wl-copy"] * 2), (("xclip",), ["xclip"] * 2), (("wl-copy", "xclip"), ["wl-copy"] * 2 + ["xclip"] * 2)])
def test_linux_writes_every_available_tool(mocker, tools, expected):
    run = linux(mocker, tools)
    clipboard.write("<b>x</b>", "x")
    calls = run.call_args_list
    assert [c.args[0][0] for c in calls] == expected
    assert [c.args[1] for c in calls] == [b"<b>x</b>"] * len(calls)
    assert all("text/html" in c.args[0] for c in calls)


def test_linux_custom_data(mocker):
    run = linux(mocker, ("wl-copy",))
    clipboard.write("<b>x</b>", "x", b"custom")
    assert run.call_args_list[0].args == (["wl-copy", "--type", "chromium/x-web-custom-data"], b"custom")


def test_linux_falls_back(mocker):
    run = linux(mocker)
    run.side_effect = [subprocess.CalledProcessError(1, "wl-copy"), None, None]
    clipboard.write("<b>x</b>", "x")
    assert [c.args[0][0] for c in run.call_args_list] == ["wl-copy", "xclip", "xclip"]


def test_linux_all_failed(mocker):
    run = linux(mocker)
    run.side_effect = OSError("failed")
    with pytest.raises(OSError, match="failed"):
        clipboard.write("<b>x</b>", "x")


def test_linux_no_tools(mocker):
    linux(mocker, ())
    with pytest.raises(SystemExit, match="no Wayland data-control"):
        clipboard.write("<b>x</b>", "x")


def test_linux_native_wayland(mocker):
    linux(mocker, ())
    native = mocker.patch.object(clipboard.wayland_clipboard, "write")
    mocker.patch.dict(os.environ, {"WAYLAND_DISPLAY": "wayland-1"})
    clipboard.write("<b>x</b>", "x")
    native.assert_called_once_with(b"<b>x</b>", "text/html")


def test_linux_native_failure_falls_back(mocker):
    run = linux(mocker, ("wl-copy",))
    native = mocker.patch.object(clipboard.wayland_clipboard, "write", side_effect=OSError("unsupported"))
    mocker.patch.dict(os.environ, {"WAYLAND_DISPLAY": "wayland-1"})
    clipboard.write("<b>x</b>", "x")
    native.assert_called_once()
    assert run.call_args_list[0].args[0] == ["wl-copy", "--type", "text/html"]


def test_run(mocker):
    run = mocker.patch.object(clipboard.subprocess, "run")
    clipboard.run(["echo"], b"x", {"A": "B"})
    run.assert_called_once_with(["echo"], input=b"x", check=True, env={"A": "B"})


def test_mac_write_text(mocker):
    run = mac(mocker)
    clipboard.write_text("**x**")
    args, kwargs = run.call_args
    assert args[0][:2] == ["osascript", "-l"]
    assert args[0][-1] == clipboard.MAC_TEXT_COPY
    assert base64.b64decode(kwargs["env"]["PASTE_TEXT"]) == b"**x**"
    assert "PASTE_HTML" not in kwargs["env"]


def test_windows_write_text(mocker):
    run = windows(mocker)
    clipboard.write_text("**x**")
    args, kwargs = run.call_args
    assert args[0][-1] == clipboard.WINDOWS_TEXT_COPY
    assert kwargs["env"]["PASTE_TEXT"] == "**x**"


def test_linux_write_text(mocker):
    run = linux(mocker, ("wl-copy", "xclip"))
    clipboard.write_text("hé 🚀")
    calls = run.call_args_list
    assert [c.args[0] for c in calls] == [
        ["wl-copy", "--type", "text/plain;charset=utf-8"],
        ["wl-copy", "--primary", "--type", "text/plain;charset=utf-8"],
        ["xclip", "-selection", "clipboard", "-t", "text/plain;charset=utf-8"],
        ["xclip", "-selection", "primary", "-t", "text/plain;charset=utf-8"],
    ]
    assert all(c.args[1] == "hé 🚀".encode() for c in calls)


def test_linux_write_text_native_wayland(mocker):
    linux(mocker, ())
    native = mocker.patch.object(clipboard.wayland_clipboard, "write")
    mocker.patch.dict(os.environ, {"WAYLAND_DISPLAY": "wayland-1"})
    clipboard.write_text("**x**")
    native.assert_called_once_with(b"**x**", "text/plain;charset=utf-8")

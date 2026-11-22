import io
import struct
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parent.parent / "scripts"
sys.path.insert(0, str(SCRIPTS))
import signal_paste  # noqa: E402


def read_custom_data(blob):
    size, count = struct.unpack_from("<II", blob)
    assert size == len(blob) - 4
    pos, values = 8, []
    for _ in range(count * 2):
        (length,) = struct.unpack_from("<I", blob, pos)
        pos += 4
        values.append(blob[pos:pos + 2 * length].decode("utf-16le"))
        pos += 2 * length + (-2 * length % 4)
    assert pos == len(blob)
    return dict(zip(values[::2], values[1::2]))


def test_self_test():
    signal_paste.self_test()


def test_example():
    example = (Path(__file__).resolve().parent.parent / "examples" / "signal.md").read_text(encoding="utf-8")
    signal_html, text = signal_paste.to_signal(example)
    assert signal_html == (
        "<div>regular<br><span data-monospace=\"true\">monospace</span><br><em>italic</em>"
        "<br><strong>bold</strong><br><s>strikethrough</s><br>"
        "<span data-spoiler=\"true\">spoiler</span></div>"
    )
    assert text == "regular\nmonospace\nitalic\nbold\nstrikethrough\nspoiler"


def test_markdown_links():
    assert signal_paste.to_signal("Read [the repair guide](https://example.com/repairs).") == (
        "<div>Read the repair guide (https://example.com/repairs).</div>",
        "Read the repair guide (https://example.com/repairs).",
    )
    assert signal_paste.to_signal("[**docs**](https://example.com?a=1&b=2)") == (
        '<div><strong>docs</strong> (https://example.com?a=1&amp;b=2)</div>',
        "docs (https://example.com?a=1&b=2)",
    )


def test_custom_data_round_trip():
    pairs = [("text/plain", "odd"), ("text/signal", "even 👀")]
    assert read_custom_data(signal_paste.chromium_custom_data(pairs)) == dict(pairs)


def test_copy_backends(mocker):
    run = mocker.patch.object(signal_paste, "run")
    mocker.patch.object(signal_paste.platform, "system", return_value="Darwin")
    signal_paste.copy("<div>x</div>", "x")
    assert run.call_args.args[0][0] == "osascript"
    assert run.call_args.kwargs["env"]["SIGNAL_PASTE_TEXT"]

    run = mocker.patch.object(signal_paste, "run")
    mocker.patch.object(signal_paste.platform, "system", return_value="Windows")
    signal_paste.copy("<div>x</div>", "x")
    assert isinstance(run.call_args.args[1], bytes)
    assert run.call_args.args[2]["SIGNAL_PASTE_TEXT"] == "x"

    run = mocker.patch.object(signal_paste, "run")
    mocker.patch.object(signal_paste.platform, "system", return_value="Linux")
    mocker.patch.object(signal_paste.shutil, "which", side_effect=lambda name: "/usr/bin/wl-copy" if name == "wl-copy" else None)
    signal_paste.copy("<div>x</div>", "x")
    assert [call.args[0][0] for call in run.call_args_list] == ["wl-copy", "wl-copy"]

    run = mocker.patch.object(signal_paste, "run")
    mocker.patch.object(signal_paste.shutil, "which", side_effect=lambda name: "/usr/bin/xclip" if name == "xclip" else None)
    signal_paste.copy("<div>x</div>", "x")
    assert [call.args[0][0] for call in run.call_args_list] == ["xclip", "xclip"]

    run = mocker.patch.object(signal_paste, "run")
    mocker.patch.object(signal_paste.shutil, "which", side_effect=lambda name: "/usr/bin/" + name)
    signal_paste.copy("<div>x</div>", "x")
    assert [call.args[0][0] for call in run.call_args_list] == ["wl-copy", "wl-copy", "xclip", "xclip"]

    mocker.patch.object(signal_paste.shutil, "which", return_value=None)
    with pytest.raises(SystemExit, match="wl-copy"):
        signal_paste.copy("<div>x</div>", "x")


def test_copy_falls_back_when_wl_copy_fails(mocker):
    calls = []

    def fake_run(command, *args, **kwargs):
        calls.append(command[0])
        if command[0] == "wl-copy":
            raise subprocess.CalledProcessError(1, command)

    mocker.patch.object(signal_paste, "run", side_effect=fake_run)
    mocker.patch.object(signal_paste.platform, "system", return_value="Linux")
    mocker.patch.object(signal_paste.shutil, "which", side_effect=lambda name: "/usr/bin/" + name)
    signal_paste.copy("<div>x</div>", "x")
    assert calls == ["wl-copy", "xclip", "xclip"]


def test_copy_raises_when_all_backends_fail(mocker):
    mocker.patch.object(signal_paste, "run", side_effect=subprocess.CalledProcessError(1, ["copy"]))
    mocker.patch.object(signal_paste.platform, "system", return_value="Linux")
    mocker.patch.object(signal_paste.shutil, "which", side_effect=lambda name: "/usr/bin/" + name)
    with pytest.raises(subprocess.CalledProcessError):
        signal_paste.copy("<div>x</div>", "x")


def test_run(mocker):
    run = mocker.patch.object(signal_paste.subprocess, "run")
    signal_paste.run(["echo"], stdin=b"x", env={"A": "B"})
    run.assert_called_once_with(["echo"], input=b"x", check=True, env={"A": "B"})


def test_main(mocker, tmp_path):
    path = tmp_path / "message.md"
    path.write_text("**x**", encoding="utf-8")
    paste = mocker.patch.object(signal_paste, "paste")
    signal_paste.main([str(path)])
    paste.assert_called_once_with("**x**")

    paste.reset_mock()
    mocker.patch.object(signal_paste.sys, "stdin", io.StringIO("**y**"))
    signal_paste.main([])
    paste.assert_called_once_with("**y**")

    signal_paste.main(["--self-test"])

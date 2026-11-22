import io
import struct
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parent.parent / "scripts"
sys.path.insert(0, str(SCRIPTS))
import signal_paste  # noqa: E402
import clipboard  # noqa: E402


def read_custom_data(blob):
    size, count = struct.unpack_from("<II", blob)
    assert size == len(blob)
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


def test_paste_items_and_payload(mocker):
    write = mocker.patch.object(signal_paste.clipboard, "write")
    signal_paste.paste("**x** [link](https://example.com)")
    body, text, custom = write.call_args.args
    assert body == '<html><body><div><strong>x</strong> link (https://example.com)</div></body></html>'
    assert text == "x link (https://example.com)"
    size, count = struct.unpack_from("<II", custom)
    assert size == len(custom) - 4
    assert count == 3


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

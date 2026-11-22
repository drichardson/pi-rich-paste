#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.10"
# dependencies = ["pytest"]
# ///
import struct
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


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-q", *sys.argv[1:]]))

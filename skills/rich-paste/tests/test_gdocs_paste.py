import io
import sys
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parent.parent / "scripts"
sys.path.insert(0, str(SCRIPTS))
import gdocs_paste  # noqa: E402

EXAMPLES = Path(__file__).resolve().parent.parent / "examples"


def test_self_test():
    gdocs_paste.self_test()


def test_example():
    html, text = gdocs_paste.to_gdocs((EXAMPLES / "gdocs.md").read_text(encoding="utf-8"))
    for expected in (
        "<h1>🚀 Deploy Report</h1>",
        "<strong>Bold title text</strong>",
        "<em>italics</em>",
        '<s style="text-decoration:line-through">a struck-through note</s>',
        '<a href="https://slack.com">Slack</a>',
        "<blockquote>A quoted line for context. 🧠</blockquote>",
        "<ul><li><strong>Passed:</strong> 128 checks</li>",
        "<ul><li>retried <code",
        "<ol><li>Roll out <code",
        "<thead><tr><th>Service</th>",
        "<td>✅ healthy</td>",
        '<pre style="font-family:\'Courier New\',monospace">kubectl rollout status deploy/api</pre>',
        "gated until the incident is public",
    ):
        assert expected in html, "missing %r in %s" % (expected, html)
    assert "gated until the incident is public" in text


def test_nested_lists_stay_native():
    html, _ = gdocs_paste.to_gdocs("- a\n  - b\n    - c\n- d")
    assert html == (
        "<html><body><ul><li>a<ul><li>b<ul><li>c</li></ul></li></ul></li><li>d</li></ul></body></html>"
    )


def test_ordered_and_bulleted_lists_stay_separate():
    html, text = gdocs_paste.to_gdocs("- a\n1. b\n2. c\n- d")
    assert html == (
        "<html><body><ul><li>a</li></ul><ol><li>b</li><li>c</li></ol><ul><li>d</li></ul></body></html>"
    )
    assert text == "- a\n1. b\n2. c\n- d"


def test_indented_first_item_keeps_the_items_after_it():
    html, _ = gdocs_paste.to_gdocs("    - deep\n- shallow")
    assert html == "<html><body><ul><li>deep</li><li>shallow</li></ul></body></html>"
    html, _ = gdocs_paste.to_gdocs("- a\n        - b\n    - c")
    assert html == (
        "<html><body><ul><li>a<ul><li>b</li><li>c</li></ul></li></ul></body></html>"
    )


def test_inline_markup():
    html, _ = gdocs_paste.to_gdocs("**a `b` [c](http://x) d**")
    assert html == (
        '<html><body><p><strong>a <code style="font-family:\'Courier New\',monospace">b</code> '
        '<a href="http://x">c</a> d</strong></p></body></html>'
    )


def test_literals_and_entities():
    assert gdocs_paste.to_gdocs("__init__, a_b, 2 * 3, 5 < 6 & 7")[0] == (
        "<html><body><p>__init__, a_b, 2 * 3, 5 &lt; 6 &amp; 7</p></body></html>"
    )
    assert gdocs_paste.to_gdocs("[a](http://x/?a=1&b=2)")[0] == (
        '<html><body><p><a href="http://x/?a=1&amp;b=2">a</a></p></body></html>'
    )


def test_spoiler_keeps_the_text():
    assert gdocs_paste.to_gdocs("||hidden||")[0] == "<html><body><p>hidden</p></body></html>"


def test_paragraphs_and_blockquotes_keep_line_breaks():
    assert gdocs_paste.to_gdocs("plain\nlines")[0] == "<html><body><p>plain<br>lines</p></body></html>"
    assert gdocs_paste.to_gdocs("> one\n> two")[0] == "<html><body><blockquote>one<br>two</blockquote></body></html>"


def test_plain_text_flavour():
    html, text = gdocs_paste.to_gdocs("# T\n\n**a** `c` [l](http://x)\n\n- one\n\n> q\n\n```\nx = 1\n```")
    assert text == "T\n\na c l (http://x)\n\n- one\n\nq\n\nx = 1"


def test_paste_writes_html_and_text(mocker):
    write = mocker.patch.object(gdocs_paste.clipboard, "write")
    gdocs_paste.paste("**x**")
    body, text = write.call_args.args
    assert body == "<html><body><p><strong>x</strong></p></body></html>"
    assert text == "x"


def test_main(mocker, tmp_path, capsys):
    path = tmp_path / "message.md"
    path.write_text("**x**", encoding="utf-8")
    paste = mocker.patch.object(gdocs_paste, "paste")
    gdocs_paste.main([str(path)])
    paste.assert_called_once_with("**x**")
    assert capsys.readouterr().err == gdocs_paste.DONE_MESSAGE + "\n"

    paste.reset_mock()
    mocker.patch.object(gdocs_paste.sys, "stdin", io.StringIO("**y**"))
    gdocs_paste.main([])
    paste.assert_called_once_with("**y**")

    gdocs_paste.main(["--self-test"])

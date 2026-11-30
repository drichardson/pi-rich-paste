import io
import sys
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parent.parent / "scripts"
sys.path.insert(0, str(SCRIPTS))
import discord_paste  # noqa: E402
import clipboard  # noqa: E402


def test_self_test():
    discord_paste.self_test()


def test_example():
    example = (Path(__file__).resolve().parent.parent / "examples" / "discord.md").read_text(encoding="utf-8")
    text = discord_paste.to_discord(example)
    for expected in (
        "# 🚀 Deploy Report",
        "**Bold title text**",
        "*italics*",
        "~~a struck-through note~~",
        "[Slack](https://slack.com)",
        "> A quoted line for context. 🧠",
        "- **Passed:** 128 checks",
        "```\nkubectl rollout status deploy/api\n```",
        "||spoiler||",
    ):
        assert expected in text, "missing %r in %s" % (expected, text)
    assert "Service | Status" in text
    assert not [line for line in text.splitlines() if line.startswith("| ")]


def test_headings_clamp_to_discord_levels():
    assert discord_paste.to_discord("# One\n### Three\n###### Six") == "# One\n### Three\n### Six"


def test_inline_markers():
    assert discord_paste.to_discord("**bold _italic_**") == "**bold *italic***"
    assert discord_paste.to_discord("*it* and _also_") == "*it* and *also*"
    assert discord_paste.to_discord("`a_b_c`") == "`a_b_c`"


def test_escapes_literal_markup():
    assert discord_paste.to_discord("__init__.py, snake_case, 2 * 3, a|b, C:\\tmp") == (
        "\\_\\_init\\_\\_.py, snake\\_case, 2 \\* 3, a\\|b, C:\\\\tmp"
    )
    assert discord_paste.to_discord("**- not a bullet**") == "**\\- not a bullet**"
    assert discord_paste.to_discord("> 2. not a list") == "> 2\\. not a list"


def test_lists_and_quotes():
    assert discord_paste.to_discord("- a\n    - deep\n* b\n1) c") == "- a\n    - deep\n- b\n1) c"
    assert discord_paste.to_discord("> one\n> two") == "> one\n> two"


def test_table_becomes_code_block():
    assert discord_paste.to_discord("| a | b |\n|---|---|\n| 1 | `x` |") == (
        "```\na | b\n--+--\n1 | x\n```"
    )
    assert discord_paste.to_discord("| a |\n|---|\n| [api](https://x) |") == (
        "```\na\n---\napi\n```"
    )


def test_paragraph_breaks_are_kept():
    assert discord_paste.to_discord("one\ntwo\n\nthree") == "one\ntwo\n\nthree"


def test_paste_writes_plain_text(mocker):
    write = mocker.patch.object(discord_paste.clipboard, "write_text")
    discord_paste.paste("**x**\n- one")
    write.assert_called_once_with("**x**\n- one")


def test_main(mocker, tmp_path, capsys):
    path = tmp_path / "message.md"
    path.write_text("**x**", encoding="utf-8")
    paste = mocker.patch.object(discord_paste, "paste")
    discord_paste.main([str(path)])
    paste.assert_called_once_with("**x**")
    assert capsys.readouterr().err == discord_paste.DONE_MESSAGE + "\n"

    paste.reset_mock()
    mocker.patch.object(discord_paste.sys, "stdin", io.StringIO("**y**"))
    discord_paste.main([])
    paste.assert_called_once_with("**y**")

    discord_paste.main(["--self-test"])

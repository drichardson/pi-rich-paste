import io
import sys
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parent.parent / "scripts"
sys.path.insert(0, str(SCRIPTS))
import paste  # noqa: E402


class Target:
    DONE_MESSAGE = "Target-ready text copied."

    def __init__(self):
        self.seen = []

    def paste(self, markdown):
        self.seen.append(markdown)


@pytest.fixture
def target(mocker):
    target = Target()
    mocker.patch.dict(paste.TARGETS, {"signal": target})
    return target


def test_targets():
    assert set(paste.TARGETS) == {"discord", "gdocs", "signal", "slack"}


def test_dispatch(target, capsys):
    paste.paste("signal", "**hi**")
    assert target.seen == ["**hi**"]
    assert capsys.readouterr().err == "Target-ready text copied.\n"


def test_main_file(target, tmp_path):
    path = tmp_path / "message.md"
    path.write_text("**x**", encoding="utf-8")
    paste.main(["signal", str(path)])
    assert target.seen == ["**x**"]


def test_main_stdin(target, mocker):
    mocker.patch.object(paste.sys, "stdin", io.StringIO("**y**"))
    paste.main(["signal"])
    assert target.seen == ["**y**"]


@pytest.mark.parametrize("argv", [[], ["nope"], ["signal", "a.md", "extra"]])
def test_main_usage(argv):
    with pytest.raises(SystemExit):
        paste.main(argv)

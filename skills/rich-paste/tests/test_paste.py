import io
import sys
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parent.parent / "scripts"
sys.path.insert(0, str(SCRIPTS))
import paste  # noqa: E402


def test_targets():
    assert set(paste.TARGETS) == {"slack", "signal"}


def test_dispatch(mocker):
    seen = []
    mocker.patch.dict(paste.TARGETS, {"signal": seen.append})
    paste.paste("signal", "**hi**")
    assert seen == ["**hi**"]


def test_main_file(mocker, tmp_path):
    path = tmp_path / "message.md"
    path.write_text("**x**", encoding="utf-8")
    seen = []
    mocker.patch.dict(paste.TARGETS, {"signal": seen.append})
    paste.main(["signal", str(path)])
    assert seen == ["**x**"]


def test_main_stdin(mocker):
    seen = []
    mocker.patch.dict(paste.TARGETS, {"signal": seen.append})
    mocker.patch.object(paste.sys, "stdin", io.StringIO("**y**"))
    paste.main(["signal"])
    assert seen == ["**y**"]


@pytest.mark.parametrize("argv", [[], ["nope"], ["signal", "a.md", "extra"]])
def test_main_usage(argv):
    with pytest.raises(SystemExit):
        paste.main(argv)

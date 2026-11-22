#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.10"
# dependencies = ["pytest"]
# ///
import sys
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parent.parent / "scripts"
sys.path.insert(0, str(SCRIPTS))
import paste  # noqa: E402


def test_targets():
    assert set(paste.TARGETS) == {"slack", "signal"}


def test_dispatch(monkeypatch):
    seen = []
    monkeypatch.setitem(paste.TARGETS, "signal", seen.append)
    paste.paste("signal", "**hi**")
    assert seen == ["**hi**"]


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-q", *sys.argv[1:]]))

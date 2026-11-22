#!/usr/bin/env python3
import sys
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent.parent / "scripts"
sys.path.insert(0, str(SCRIPTS))
import paste  # noqa: E402


def test_targets():
    assert set(paste.TARGETS) == {"slack", "signal"}


def test_dispatch():
    seen = []
    original = paste.TARGETS["signal"]
    paste.TARGETS["signal"] = seen.append
    try:
        paste.paste("signal", "**hi**")
    finally:
        paste.TARGETS["signal"] = original
    assert seen == ["**hi**"]


if __name__ == "__main__":
    test_targets()
    test_dispatch()
    print("ok")

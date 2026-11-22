#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""Copy Markdown to the clipboard as rich text for a supported app.

Usage:
  paste.py slack message.md
  cat message.md | paste.py signal
"""

import sys

import signal_paste
import slack_paste

# Add a target by importing its module and exposing paste(markdown).
TARGETS = {"slack": slack_paste.paste, "signal": signal_paste.paste}


def paste(target, markdown):
    TARGETS[target](markdown)


def main(argv):
    if not argv or argv[0] not in TARGETS or len(argv) > 2:
        sys.exit("usage: paste.py {%s} [file.md]" % "|".join(TARGETS))
    markdown = open(argv[1], encoding="utf-8").read() if len(argv) == 2 else sys.stdin.read()
    paste(argv[0], markdown)
    print(
        f"{argv[0].capitalize()}-ready rich text copied — paste with Cmd+V / Ctrl+V (or middle click on Linux).",
        file=sys.stderr,
    )


if __name__ == "__main__":
    main(sys.argv[1:])

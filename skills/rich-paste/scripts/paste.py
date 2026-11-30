#!/usr/bin/env python3
"""Copy Markdown to the clipboard as rich text for a supported app.

Usage:
  paste.py slack message.md
  cat message.md | paste.py signal
"""

import sys

import discord_paste
import gdocs_paste
import signal_paste
import slack_paste

# Add a target by importing its module and exposing paste(markdown) and DONE_MESSAGE.
TARGETS = {
    "discord": discord_paste,
    "gdocs": gdocs_paste,
    "signal": signal_paste,
    "slack": slack_paste,
}


def paste(target, markdown):
    module = TARGETS[target]
    module.paste(markdown)
    print(module.DONE_MESSAGE, file=sys.stderr)


def main(argv):
    if not argv or argv[0] not in TARGETS or len(argv) > 2:
        sys.exit("usage: paste.py {%s} [file.md]" % "|".join(TARGETS))
    markdown = open(argv[1], encoding="utf-8").read() if len(argv) == 2 else sys.stdin.read()
    paste(argv[0], markdown)


if __name__ == "__main__":
    main(sys.argv[1:])

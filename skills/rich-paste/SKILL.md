---
name: rich-paste
description: Copy Markdown to the clipboard as app-native rich text for Slack or Signal (bold, italics, monospace, strikethrough, spoilers, and links where supported) so the user can paste with Cmd+V / Ctrl+V / middle click. Use when the user asks to put something in Slack or Signal, send a chat update, or copy a message for pasting into a chat app.
compatibility: Requires Python 3.10+. Linux writes Wayland clipboard natively when the compositor supports data-control, otherwise through every available wl-copy/xclip tool; macOS uses osascript; Windows uses PowerShell.
---

# Rich paste

Pick the target app, write the message as Markdown, then copy it:

```bash
./scripts/paste.py slack message.md     # or: ... | ./scripts/paste.py slack
./scripts/paste.py signal message.md    # or: ... | ./scripts/paste.py signal
```

Targets are `slack` and `signal`. Paths are relative to this skill directory. Each target is a module in `scripts/` exposing `paste(markdown)`; add one and register it in `TARGETS` in `scripts/paste.py`.

Both targets run as plain `python3` scripts with no third-party dependencies. Slack also writes its native clipboard format, so lists, code, quotes and links paste as real Slack formatting. Signal writes its native `text/signal` HTML inside Chromium's custom clipboard format, so bold, italics, monospace, strikethrough, and spoilers survive the paste.

After running it, tell the user to paste into the target app's composer. Do not send the message yourself.

## Formatting

Common: `**bold**`, `*italics*` or `_italics_`, `` `monospace` ``, `~~strikethrough~~`.

Slack also supports headings, bullet and numbered lists, blockquotes, `[links](url)`, tables (pasted as an aligned code block in the composer), fenced code blocks, and Unicode emoji.

Signal supports `||spoiler||`. Markdown links `[label](url)` become `label (url)` because Signal has no rich hyperlink style. Headings, lists, tables, quotes, and fenced code blocks stay literal text.

Use real emoji characters (🚀), not `:rocket:` — colon codes do not render on paste.

## Examples and tests

- `examples/slack.md` and `examples/signal.md` exercise the supported formatting.
- Check a converter without touching the clipboard: `./scripts/slack_paste.py --self-test` or `./scripts/signal_paste.py --self-test`.
- Full suite: `./tests/test_paste.py`, `./tests/test_slack_paste.py`, and `./tests/test_signal_paste.py`. On macOS, the Slack suite overwrites the clipboard to verify its native format.

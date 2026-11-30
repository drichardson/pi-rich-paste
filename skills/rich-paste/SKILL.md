---
name: rich-paste
description: Copy Markdown to the clipboard as app-native rich text for Slack, Signal, Discord, or Google Docs (bold, italics, monospace, strikethrough, spoilers, and links where supported) so the user can paste with Cmd+V / Ctrl+V / middle click. Use when the user asks to put something in Slack, Signal, Discord, or a Google Doc, send a chat update, or copy a message for pasting into a chat or document app.
compatibility: Requires Python 3.10+. Linux writes Wayland clipboard natively when the compositor supports data-control, otherwise through every available wl-copy/xclip tool; macOS uses osascript; Windows uses PowerShell.
---

# Rich paste

Pick the target app, write the message as Markdown, then copy it:

```bash
./scripts/paste.py slack message.md     # or: ... | ./scripts/paste.py slack
./scripts/paste.py signal message.md    # or: ... | ./scripts/paste.py signal
./scripts/paste.py discord message.md   # or: ... | ./scripts/paste.py discord
./scripts/paste.py gdocs message.md     # or: ... | ./scripts/paste.py gdocs
```

Targets are `slack`, `signal`, `discord`, and `gdocs`. Paths are relative to this skill directory. Each target is a module in `scripts/` exposing `paste(markdown)` and `DONE_MESSAGE`; add one and register it in `TARGETS` in `scripts/paste.py`.

Targets run as plain `python3` scripts with no third-party dependencies. Slack also writes its native clipboard format, so lists, code, quotes and links paste as real Slack formatting. Signal writes its native `text/signal` HTML inside Chromium's custom clipboard format, so bold, italics, monospace, strikethrough, and spoilers survive the paste. Discord reads its own markup out of message text and ignores HTML, so that target copies text carrying Discord's markers. Google Docs imports semantic HTML into its own document model, so headings, lists, tables, and links arrive as native Docs structures with the document's own styles.

After running it, tell the user to paste into the target app's composer or document. Do not send or share the message yourself.

## Formatting

Common: `**bold**`, `*italics*` or `_italics_`, `` `monospace` ``, `~~strikethrough~~`.

Slack also supports headings, bullet and numbered lists, blockquotes, `[links](url)`, tables (pasted as an aligned code block in the composer), fenced code blocks, and Unicode emoji.

Signal supports `||spoiler||`. Markdown links `[label](url)` become `label (url)` because Signal has no rich hyperlink style. Headings, lists, tables, quotes, and fenced code blocks stay literal text.

Discord supports `||spoiler||`, headings up to three levels, bullet and numbered lists, blockquotes, `[masked links](url)`, and fenced code blocks. Tables are pasted as an aligned code block. Source text is backslash-escaped, so identifiers like `__init__` or `snake_case` arrive as typed instead of turning into underline or italics.

Google Docs supports headings, nested bullet and numbered lists, blockquotes (an indented paragraph in Docs), real tables, `[links](url)`, fenced code blocks (preformatted Courier New), and inline `code`. `||spoiler||` markers are dropped and the text stays visible, because a Doc has no spoiler style.

Use real emoji characters (🚀), not `:rocket:` — colon codes do not render on paste.

## Examples and tests

- `examples/slack.md`, `examples/signal.md`, `examples/discord.md`, and `examples/gdocs.md` exercise the supported formatting.
- Check a converter without touching the clipboard: any converter's `--self-test` flag, for example `./scripts/gdocs_paste.py --self-test`.
- Full suite: `./tests/test_paste.py` plus a `test_<target>_paste.py` per converter. On macOS, the Slack suite overwrites the clipboard to verify its native format.

# pi-rich-paste

A [Pi](https://pi.dev) package that copies Markdown to the clipboard in each app's native form — Slack's delta, Signal's HTML, Discord's markup, Google Docs' HTML — so formatting survives the paste instead of arriving as asterisks.

## Install

```bash
pi install npm:pi-rich-paste
```

Or try it without changing settings:

```bash
pi -e npm:pi-rich-paste
```

Git installs work too: `pi install git:github.com/drichardson/pi-rich-paste`.

## Requirements

- Python 3.10+
- On Linux, native Wayland data-control when available; otherwise every available `wl-copy` and/or `xclip` backend
- macOS uses `osascript`; Windows uses PowerShell

## Usage

```bash
./scripts/paste.py slack message.md
./scripts/paste.py signal message.md
./scripts/paste.py discord message.md
./scripts/paste.py gdocs message.md
cat message.md | ./scripts/paste.py signal
```

Common formatting: `**bold**`, `*italics*`, `` `monospace` ``, `~~strikethrough~~`.

Slack additionally supports headings, lists, quotes, links, tables, fenced code blocks, and Unicode emoji.

Signal additionally supports `||spoiler||`. Markdown links become `label (url)` because Signal has no rich hyperlink style; headings, lists, tables, quotes, and fenced code blocks stay literal.

Discord renders its own markup subset out of message text and ignores HTML, so that target copies text rather than rich text: headings up to three levels, lists, quotes, `||spoiler||`, `[masked links](url)`, and fenced code blocks. Tables become an aligned code block. Source text is backslash-escaped, so `__init__` and `snake_case` arrive as typed.

Google Docs imports semantic HTML into its own document model, so headings, nested lists, links, and tables paste as native Docs structures, and blockquotes arrive as indented paragraphs. Fenced code blocks arrive preformatted in Courier New, inline `code` likewise, and `||spoiler||` markers are dropped with the text left visible.

## Adding an app

Add a module in `skills/rich-paste/scripts/` exposing `paste(markdown)` and `DONE_MESSAGE`, then register it in `TARGETS` in `paste.py`.

## Tests

uv is a development tool only; consumers run the skill with `python3`.

```bash
uv sync
uv run pytest skills/rich-paste/tests
uv run coverage run --branch -m pytest skills/rich-paste/tests
uv run coverage report --fail-under=95
```

Coverage must stay at or above 95%. Each converter also has a `--self-test` flag that does not touch the clipboard.

## Releasing

Publishing runs from a GitHub release. Bump `version` in `package.json`, commit, then publish a release whose tag is `v<version>`:

```bash
gh release create v0.2.0 --generate-notes
```

The `publish` workflow tests the tagged commit, checks the tag against `package.json`, and publishes straight to npm through [trusted publishing](https://docs.npmjs.com/trusted-publishers) — the job's OIDC identity replaces any token, and provenance is generated automatically. Prerelease versions go to the `next` dist-tag instead of `latest`.

The trusted publisher on npm is scoped to this repository and `publish.yml`, which is what keeps any other workflow — or a leaked token — from shipping a version.

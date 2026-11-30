# pi-rich-paste

A [Pi](https://pi.dev) package that copies Markdown to the clipboard as rich text for Slack and Signal. The skill writes each app's native clipboard representation, so formatting survives the paste instead of arriving as asterisks.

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
cat message.md | ./scripts/paste.py signal
```

Common formatting: `**bold**`, `*italics*`, `` `monospace` ``, `~~strikethrough~~`.

Slack additionally supports headings, lists, quotes, links, tables, fenced code blocks, and Unicode emoji.

Signal additionally supports `||spoiler||`. Markdown links become `label (url)` because Signal has no rich hyperlink style; headings, lists, tables, quotes, and fenced code blocks stay literal.

## Adding an app

Add a module in `skills/rich-paste/scripts/` exposing `paste(markdown)`, then register it in `TARGETS` in `paste.py`.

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

The `publish` workflow tests the tagged commit, checks the tag against `package.json`, and publishes to npm through [trusted publishing](https://docs.npmjs.com/trusted-publishers), which exchanges the job's OIDC identity for a short-lived credential — there is no npm token to store or rotate, and provenance is generated automatically.

npm only accepts that from a package whose trusted publisher names this repository and `publish.yml`, and that setting lives on the package settings page at npmjs.com, which requires the package to exist. So the first version is published by hand once (`npm login && npm publish`); every release after that is just the tag.

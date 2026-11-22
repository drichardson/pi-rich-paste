# rich-paste

A [Pi](https://pi.dev) package and portable [Agent Skill](https://agentskills.io) that copies Markdown to the clipboard as rich text for Slack and Signal. The skill writes each app's native clipboard representation, so formatting survives the paste instead of arriving as asterisks.

## Install

```bash
pi install git:gitlab.com:drichardson/rich-paste@v0.1.1
```

Or try it without changing settings:

```bash
pi -e git:gitlab.com:drichardson/rich-paste@v0.1.1
```

## OpenCode and other agents

`skills/rich-paste` is a standard Agent Skill, so any host that reads `SKILL.md` can use it directly. For OpenCode, copy it to the global skills directory and start a new session:

```bash
mkdir -p ~/.config/opencode/skills
cp -R skills/rich-paste ~/.config/opencode/skills/
```

For one project, use `.opencode/skills/` instead. OpenCode also reads `.agents/skills/` and `~/.agents/skills/`, but avoid those when Pi is installed as a package: Pi scans the same paths and would see two skills with the same name.

## Requirements

- Python 3.9+
- On Linux, `wl-copy` (Wayland) or `xclip` (X11)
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

Run with the system Python; no test dependencies:

```bash
skills/rich-paste/tests/test_paste.py
skills/rich-paste/tests/test_slack_paste.py
skills/rich-paste/tests/test_signal_paste.py
```

Each converter also has a `--self-test` flag that does not touch the clipboard.

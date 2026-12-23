# Clipper

A small studio of Claude agents that makes short vertical videos. A topic becomes a plan and a fact-checked script, a person approves
it, the team makes the video, a person approves that, and it is scheduled on YouTube, Facebook and Instagram. You approve and steer it
from Telegram or from a dashboard on your Mac.

This repository holds the agents, connectors, video styles and dashboard. It comes with no videos, scripts, accounts or keys: you connect your own.

## What you need
- A Mac. Keys are kept in the macOS Keychain, and background jobs run with launchd.
- [Claude Code](https://claude.com/claude-code), signed in to your own plan
- Python 3.11 or newer, ffmpeg and Google Chrome
- Blender, only for the style Faceless 3D
- Node, only for the optional live site

## Start
```bash
bash setup.sh
```
```bash
bash tests/run.sh
```
```bash
.venv/bin/python dashboard/server.py
```
Then open http://127.0.0.1:8788/#/settings and follow [docs/SETUP.md](docs/SETUP.md). Clipper starts paused and in dry run, with a budget of 0,
so nothing is sent, posted or paid for until you change that.

## Where things are
| Folder | What is in it |
| --- | --- |
| `.claude/agents`, `.claude/commands` | The team (trend scout, planner, script writer, fact checker, video maker, publisher) and its jobs |
| `docs` | How to set up, what Clipper and its messenger are told, and a guide for each video style |
| `mcp` | The connectors: Telegram, studio, planner, trends, Buffer, Meta, YouTube, email |
| `lib` | The shared rules, approvals, video engines, voices and styles |
| `hooks` | The guard, which checks every tool call |
| `scripts` | Opening Clipper, saving keys, background jobs, the Telegram listener |
| `dashboard`, `web` | The dashboard on your Mac, and the optional copy of it on Vercel |
| `tests` | Tests. They send, post and pay for nothing |

## What stays on your computer
`clipper.env`, `config/`, `state/`, `videos/`, `out/` and `.claude-home/` are ignored by git. Keys never go into a file: save them with `scripts/secret.sh`.

## Good to know
- The guard blocks Claude from changing `lib`, `hooks`, `mcp` and the settings while it works in this folder. To develop Clipper with
  Claude, let it write its change somewhere else, or edit those files yourself.
- Times use Bangladesh time, and the languages are Bangla and English. Both are set at the top of `lib/core.py` (`TZ`, `LANGS`).
- Two copies on one Mac share the same Keychain entries and background jobs, so run only one.

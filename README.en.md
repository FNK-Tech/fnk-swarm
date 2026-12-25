<div align="center">

<a href="https://fnktech.com.br">
  <img src="assets/logo.svg" alt="FNK Swarm logo: a honeycomb with six black cells, the agents, around an orange cell with a terminal prompt, the Orchestrator" width="160" height="160">
</a>

# FNK Swarm

**One orchestrator. Many agents. One terminal.**

A terminal UI to run and orchestrate AI coding agents (Claude Code, OpenCode, Codex, Gemini, Aider)
in parallel, right in your project folder.<br>
Made by [FNK Tech](https://fnktech.com.br) · *do on-premises até a nuvem.*

![Python 3.12+](https://img.shields.io/badge/Python-3.12+-0C0E12?logo=python&logoColor=FFD43B)
![Linux | Windows | macOS](https://img.shields.io/badge/Linux_|_Windows_|_macOS-0C0E12?logo=gnometerminal&logoColor=FF9900)
![9 Languages](https://img.shields.io/badge/9_Languages-EN_·_PT_·_ES_·_FR_·_DE_·_RU_·_中文_·_日本語_·_한국어-0C0E12)
![Textual](https://img.shields.io/badge/Textual-TUI-0C0E12)
![Source-Available](https://img.shields.io/badge/license-Source--Available-C2410C)

🌐 [Português](README.md) · **English** · [Español](README.es.md) · [Français](README.fr.md) · [Deutsch](README.de.md) · [Русский](README.ru.md) · [中文](README.zh.md) · [日本語](README.ja.md) · [한국어](README.ko.md)

<img src="assets/screenshot.png" alt="FNK Swarm in a terminal: the Orchestrator split the work between two instances, and a third one is still running" width="900">

</div>

---

## Why FNK Swarm

- **Orchestrator + instances.** An Orchestrator pinned at the top of the sidebar plans the work.
  Instances run each task in parallel, each with its own agent and its own conversation.
- **Two Orchestrator modes:**
  - **Guided:** it suggests an instance name and a ready-to-copy prompt for every task. Each
    prompt becomes a `[ Prompt N ]` chip that you copy with one click or one key.
  - **Autonomous:** it creates and deletes instances on its own with `fnk-swarm new` and
    `fnk-swarm delete`; in Claude Code, only FNK Swarm commands are pre-approved for it.
- **No `tmux`, no PTY.** Each task runs the agent CLI in non-interactive mode, with the prompt sent
  through stdin. It works the same in Windows Terminal, iTerm2, kitty, WezTerm or any Linux
  terminal. Claude Code keeps its context between tasks (`--session-id` / `--resume`).
- **Dark Tech, responsive UI.** An orange accent on black, with three breakpoints from 44 columns
  up to ultrawide. Agent output is selectable with the mouse, with copy shortcuts for replies and
  prompts.
- **9 languages.** English, Português, Español, Français, Deutsch, Русский, 中文, 日本語 and 한국어,
  with correct double-width layout for CJK.
- **Zero config.** On first run it detects which agent CLI you have installed (`claude`,
  `opencode`, `codex`, `gemini`, `aider`) and uses it. API keys stay in your environment or `.env`, and are never
  written to disk by FNK Swarm.

## Requirements

- At least one agent CLI on your `PATH`:
  - [Claude Code](https://docs.claude.com/en/docs/claude-code), up to date (`claude update`)
  - [OpenCode](https://opencode.ai)
  - [Codex](https://github.com/openai/codex)
  - Gemini CLI or Aider
- [uv](https://docs.astral.sh/uv/). The installers below set it up for you, and it provides
  Python 3.12+ automatically.
- [Git](https://git-scm.com/downloads), for the installation and the worktrees. On Windows, Claude Code also
  uses the Bash that comes with Git for Windows.
- On Windows, use [Windows Terminal](https://aka.ms/terminal). The legacy console draws block
  and CJK characters poorly.

## Installation

### Option 1: Quick Install (One-Line Command)

**Linux / macOS**: installs uv if needed, then FNK Swarm:

```bash
curl -LsSf https://raw.githubusercontent.com/FNK-Tech/fnk-swarm/main/scripts/install.sh | sh
```

**Windows (PowerShell)**:

```powershell
powershell -ExecutionPolicy ByPass -c "irm https://raw.githubusercontent.com/FNK-Tech/fnk-swarm/main/scripts/install.ps1 | iex"
```

Already have uv or pipx?

```bash
uv tool install git+https://github.com/FNK-Tech/fnk-swarm.git
# or
pipx install git+https://github.com/FNK-Tech/fnk-swarm.git
```

To update, run the same command (`uv tool install --force ...` or `pipx upgrade fnk-swarm`).

### Option 2: Clone Repository

```bash
git clone https://github.com/FNK-Tech/fnk-swarm.git
cd fnk-swarm
uv tool install .              # global `fnk-swarm` command from this clone
# or, while hacking on it:
uv tool install --editable .   # code changes apply without reinstalling
```

Check the install from any folder:

```bash
fnk-swarm --version
```

> If the command is not found, open a new terminal: installing uv may have just updated your
> `PATH`. You can also run `uv tool update-shell`.

**Updates:** when installed by the script or from `git+https`, FNK Swarm checks once a day whether the repository has a new commit and shows `↑ update` in the footer. Run `fnk-swarm update`, then `fnk-swarm stop` in the open folders to switch versions (it ends their agents). Turn it off in Settings.

## Usage & Keyboard Shortcuts

Open a terminal **in the project you want the agents to work on** and run:

```bash
cd ~/projects/my-app
fnk-swarm
```

The Orchestrator runs in that folder. In a git repository, each instance works by default in its own
worktree, on an `fnk/<name>` branch; you can pick the current folder when creating it. Uncommitted
changes and ignored files (such as `.env`) are not copied to the worktree.

Environment variables are loaded from
`./.env` first, then from the global `.env` in the FNK Swarm config folder. Variables already
exported in your shell always win.

To queue an instance from a script or from the Orchestrator:

```bash
fnk-swarm new --name auth-api --prompt "Implement JWT login in src/auth" [--agent claude] [--model haiku] [--full] [--main]
fnk-swarm send 2 --prompt "..."
fnk-swarm wait 2 [--any]
fnk-swarm result 2 [--full]
fnk-swarm merge 2 [3 ...]
fnk-swarm cost
fnk-swarm resume 2
fnk-swarm delete 2
fnk-swarm list
fnk-swarm stop [--all]
```

The Orchestrator uses the same commands: `new` answers with the instance number, `send` gives it another
task, `wait` waits for it to finish and brings the result, `result` shows the last answer and `cost` adds up
tokens and cost per session (only Claude Code reports them today). `--model haiku` makes simple
tasks cheaper. When the usage limit runs out, a Claude instance pauses and resumes the same conversation
once it resets, or with `resume`.

`wait` and `result` also show the folder, the branch and the changed files; `wait --any` returns as soon as one
instance finishes. `merge` brings the changes of an instance to your folder, without committing; if there is a
conflict, nothing changes. To remove the worktree afterwards, use git: `delete` keeps folders with changes.

**Light context.** Claude Code sessions start with only files, shell, web and the project's instructions, to spend
fewer tokens. If a task needs skills, subagents or MCP servers, choose the full context when you create the
instance, or use `--full`. You can change the default in Settings.

Instances are numbered in the sidebar, and you can refer to the number in your requests. `delete` applies
to the app of the folder you run it in, and it keeps any worktree with pending work. In
Guided mode, the automatic sending option in Settings lets the Orchestrator send messages to the
instances on its own, with the full text on screen. Claude Code steps (tools and files) show up live.

**What instances may do.** They work without a terminal to ask you, so the CLI refuses anything that would need
confirmation. By default, Claude Code runs in its auto mode, where a classifier reviews each action (or in the mode you
already chose in it), and Codex and Gemini may edit files in the instance's folder. In Settings you can limit them to
file edits, or allow only what the agent itself permits. Whatever is refused shows up on screen. No agent is started
with the option that skips every confirmation.

**Background (Linux, WSL and macOS).** `q`, `Ctrl+C` or closing the window only disconnects the terminal:
the Orchestrator and the instances keep working. Run `fnk-swarm` in the same folder to come back, with the
history and everything done while it was closed. An instance only ends with `d` or `delete`;
`fnk-swarm stop` ends everything in the folder; `fnk-swarm stop --all`, in every folder, from anywhere. Restarting the computer ends it too. On native Windows,
closing the app still ends the agents. WSL shuts an idle distro down shortly after its last window closes:
to avoid that, set `instanceIdleTimeout=-1` under `[general]` and `vmIdleTimeout=-1` under `[wsl2]` in
`%UserProfile%\.wslconfig` and run `wsl --shutdown` once.

The bottom badge shows the keyboard mode:

- **INSERT:** you are typing a task.
- **NORMAL:** single-key shortcuts work.

| Key | Action |
|---|---|
| `n` | New instance: asks for a name, with the next `instance N` pre-filled, and the agent (`Tab` to change the CLI) |
| `Ctrl+N` | New instance from anywhere, even while typing |
| `N` | New instance with a name (optional), a prompt and an agent |
| `i` / `Enter` | Start typing a task (INSERT); `Enter` sends and `Ctrl+J` adds a line break; `/` suggests commands and `@` files (arrows, `Tab` or `Enter`) |
| `r` | Rename the active instance (the agent keeps its context) |
| `d` | Delete the selected agent (asks first; the Orchestrator stays) |
| `y` | Copy the last full reply |
| `1`–`9` | Copy `[ Prompt N ]` from the last reply |
| `Tab` | Switch tabs: Terminal → Diff → Settings |
| `Esc` | Leave the text field → stop the running agent → back to the sidebar |
| `Ctrl+PgDn` / `Ctrl+PgUp` (`Alt+↓` / `Alt+↑`) | Next / previous session |
| `Ctrl+B` | Show or hide the sidebar |
| `Ctrl+W` | `d` on the active session: delete the instance, with confirmation |
| `,` | Settings: language, accent color, reply color, default agent, what instances may do, token saving and Ponytail (least code) per agent, Orchestrator mode and prompt (`Ctrl+S` saves) |
| `?` | Help |
| `q` / `Ctrl+Q` | Close the screen; agents keep running in the background |

Copying uses the terminal clipboard protocol (OSC 52). It is supported by Windows Terminal,
iTerm2, kitty, WezTerm and most modern terminals. In tmux, enable `set -g set-clipboard on`.

## Where your data lives

| What | Linux | macOS | Windows |
|---|---|---|---|
| Settings (`config.json`, global `.env`) | `~/.config/fnk-swarm` | `~/Library/Application Support/fnk-swarm` | `%LOCALAPPDATA%\fnk-swarm` |
| Data (spawn queue, history) | `~/.local/share/fnk-swarm` | `~/Library/Application Support/fnk-swarm` | `%LOCALAPPDATA%\fnk-swarm` |

You can override both with `FNK_SWARM_CONFIG_DIR` and `FNK_SWARM_DATA_DIR`.

FNK Swarm neither collects nor sends usage data. The only connection it makes is the daily check of the repository for
a new version; each agent follows its own vendor's policy.

## Contributing

Issues, forks and Pull Requests are welcome. Read [`CONTRIBUTING.md`](CONTRIBUTING.md) for how to
set up the project, run `uv run pytest` and open a PR.

Forks are meant for contributing back to `FNK-Tech/fnk-swarm`, not for redistribution. By sending
a Pull Request, issue or patch, you agree to the contribution terms in [`LICENSE`](LICENSE) (§3).

## Documentation & Support

FNK Swarm is built and maintained by **[FNK Tech](https://fnktech.com.br)**: web development, AWS
cloud and network infrastructure.

A dedicated documentation and support portal for FNK Swarm is **under construction**. Until it
launches:

- use [GitHub Issues](https://github.com/FNK-Tech/fnk-swarm/issues) for bugs and ideas;
- contact FNK Tech at [fnktech.com.br](https://fnktech.com.br).

## Copyright & License

Copyright © 2026 **FNK Tech (Erick da Cruz Fanka)**. All Rights Reserved.

FNK Swarm is **source-available**, not open source:

- **You can** read the code, clone it, fork it on GitHub, and use and modify it for your own
  personal or internal use.
- **You can** submit Pull Requests to the official repository.
- **You cannot** redistribute, sublicense, resell, host it as a commercial service, or publish
  renamed or derived versions.

See [`LICENSE`](LICENSE) for the full terms.

FNK Swarm is an independent project, not affiliated with Anthropic, OpenAI, Google or the other authors of the agents
mentioned; trademarks belong to their owners. Each agent is installed and billed separately, under its own terms.

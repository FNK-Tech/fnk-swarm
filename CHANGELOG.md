# Changelog

What changes for who uses FNK Swarm. Format based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [0.1.0]

First release.

- An **Orchestrator** that splits the work, and numbered **instances** that do it in parallel with Claude Code,
  OpenCode, Codex, Gemini or Aider.
- Each instance works in its own git worktree. `fnk-swarm merge` brings its changes to your folder, without committing.
- **Guided** mode, where you copy or send the suggested prompts, and **autonomous** mode, where the Orchestrator creates
  the instances, waits for them and reads the results.
- Commands to control the open app from any terminal: `fnk-swarm new`, `send`, `wait`, `result`, `merge`, `resume`,
  `cost`, `list`, `delete` and `stop`.
- Fewer tokens with Claude Code: sessions start with the essential tools only, the common start of the conversations is
  paid once, and each instance can use a cheaper model.
- You choose in Settings what the instances may do without asking. What was refused is shown.
- When you reach the usage limit, the session pauses and resumes by itself, in the same conversation.
- On Linux and macOS, closing the window leaves the agents working in the background.
- Interface in 9 languages, from 44 columns up.

### Known limitations

- On Windows, closing the app ends the agents.
- Only Claude Code keeps the context between tasks and shows each tool as it runs. With the others, each task starts a
  new conversation.
- The permissions for Codex and Gemini follow their documentation, but were not tested with the real programs yet.

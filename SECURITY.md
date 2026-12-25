# Security Policy

## Supported versions

Only the latest commit of `main` (what the installers and `fnk-swarm update` give you) gets security fixes.

## Reporting a vulnerability

**Do not open a public issue.** Use
[private vulnerability reporting](https://github.com/FNK-Tech/fnk-swarm/security/advisories/new) on GitHub, or
write to FNK Tech through [fnktech.com.br](https://fnktech.com.br).

Please include the version (`fnk-swarm --version`), your OS, the agent CLI you use, the steps to reproduce and the
impact you see. Never paste API keys, `.env` files or private prompts.

We confirm the report, fix it and tell you when the fix is out. Please give us that time before publishing details.

## What FNK Swarm does and does not protect

- FNK Swarm starts agent CLIs (Claude Code, Codex, Gemini...) on your machine, with your user's permissions. They read,
  change and run things in your project. Treat an instruction to an agent as you would treat a script.
- Instances have no terminal to ask you, so the CLI refuses what would need confirmation. *Settings → What instances may
  do without asking* decides what is allowed; see the README. FNK Swarm never adds the option that skips every
  confirmation, but if you turned that on in the agent itself, it is valid here too.
- A git worktree keeps the work of each instance apart. **It is not a sandbox**: an agent can still reach the rest of
  your disk if its own permissions allow it.
- API keys come only from environment variables or your `.env`. FNK Swarm never writes them to its config, results or
  logs. An agent can still print a secret it has read: review what it did before sharing it.
- The conversation with each agent goes to that agent's vendor, under the vendor's terms. FNK Swarm itself collects
  nothing.
- On Linux and macOS the background process listens on a local socket that only your user can open.

In scope: anything that lets another user, a repository or an agent's answer run commands, read files or get secrets
beyond what you allowed. Out of scope: what an agent does within the permissions you gave it, and flaws in the agent
CLIs themselves (report those to their vendors).

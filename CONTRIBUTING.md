# Contributing to FNK Swarm

Thanks for helping! FNK Swarm is **source-available**, not open source: read the
[`LICENSE`](LICENSE) before you start.

> **By opening a Pull Request, issue or patch you agree to the contribution terms in
> [`LICENSE`](LICENSE) §3:** you grant FNK Tech a worldwide, perpetual, irrevocable,
> royalty-free license to use, adapt, publish and distribute your contribution as part of
> FNK Swarm.

## Issues

Search the [existing issues](https://github.com/FNK-Tech/fnk-swarm/issues) first. For a bug,
include your OS, terminal, `fnk-swarm --version`, the agent CLI you use and the steps to
reproduce. **Never paste API keys, `.env` files or private prompts.**

## Fork and run locally

You need [uv](https://docs.astral.sh/uv/) and Git.

```bash
git clone https://github.com/<your-user>/fnk-swarm.git   # your fork
cd fnk-swarm
uv sync                  # Python 3.12+ and dependencies
uv run fnk-swarm         # open the TUI
uv run pytest -q         # every test must pass on your machine
```

## Pull Requests

1. Create a branch from `main` (`feat/...`, `fix/...`).
2. Keep the change focused and follow the project rules in [`CLAUDE.md`](CLAUDE.md):
   - `pathlib` and `encoding="utf-8"` everywhere;
   - no `shell=True`;
   - every visible string in the 9 languages of `core/i18n.py`;
   - only palette colors.
3. Add or update tests in `tests/` (`App.run_test()` + the fake agent in `tests/conftest.py`).
4. Run `uv run pytest -q`. CI runs it on Ubuntu, Windows and macOS.
5. Open the PR against `FNK-Tech/fnk-swarm:main`, describing what changed and why.

Forks exist to contribute back upstream. Publishing a renamed or redistributed version is
not allowed (see [`LICENSE`](LICENSE) §2).

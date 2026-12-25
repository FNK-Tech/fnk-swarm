# Compatibilidade Linux, Windows e macOS

- Caminhos: **só `pathlib.Path`** (nada de `os.path.join` nem `"a/" + b`). Diretórios do
  sistema sempre via `core/paths.py` (platformdirs, `appauthor=False`):
  Linux `~/.local/share/fnk-swarm` + `~/.config/fnk-swarm` · Windows `%LOCALAPPDATA%\fnk-swarm` ·
  macOS `~/Library/Application Support/fnk-swarm`.
- **`encoding="utf-8"` explícito** em todo `read_text`, `write_text`, `open`, `load_dotenv`,
  `json` em disco e na leitura/escrita de subprocessos. O padrão do Windows é cp1252.
- Escrita de arquivos compartilhados (config, fila): arquivo `.tmp` + `Path.replace`. No Windows isso não basta quando
  outro processo lê ao mesmo tempo: a troca é recusada com o destino aberto (`PermissionError`) e, durante ela, o
  destino pode não abrir ou nem existir. Use `core/results.py` como modelo (`_load` e `_store`).
- Agentes (`core/agents.py`): `shutil.which()` (pega `.exe`/`.cmd` via PATHEXT) e
  `asyncio.create_subprocess_exec`. Proibido `tmux`, `pty`, `fcntl`, `termios`, `os.fork`,
  sinais POSIX e `shell=True` (exceção: `attach.py` e `background_host.py`, que o Windows nunca importa). O filho recebe `PYTHONIOENCODING=utf-8`/`PYTHONUTF8=1`; saída
  decodificada em UTF-8 com `errors="replace"`. Em `.cmd`/`.bat` no Windows, **argumentos** com
  `" % ^ & | < > !` são recusados (por isso o prompt vai pelo stdin).
- Largura visual: `rich.cells.cell_len`, nunca `len()` (ver Internacionalização).
- `.gitattributes` força LF; `AGENTS.md` é symlink (no Windows sem `core.symlinks` vira um
  arquivo de texto com o nome do alvo: edite sempre o `CLAUDE.md`).
- CI (`.github/workflows/ci.yml`): `uv sync --locked` + `uv run pytest -q` em
  `ubuntu-latest`, `windows-latest` e `macos-latest`, **sem** `PYTHONUTF8`.
- No Windows, rode no Windows Terminal (o `conhost` antigo desenha mal blocos e CJK).
  Instalar o uv: `powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"`.

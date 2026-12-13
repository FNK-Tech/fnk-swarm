# FNK Swarm

TUI em Python (Textual) para gerenciar vários chats de IA ao mesmo tempo e orquestrar
agentes de terminal. Multiplataforma: **Linux, Windows e macOS** (CI em matriz nos três). `AGENTS.md` é symlink deste arquivo: edite só o `CLAUDE.md`.

## Comandos

```bash
uv sync                      # instala dependências (runtime + dev)
uv run fnk-swarm             # abre a TUI (entrada: fnk_swarm.app:main; ou uv run python -m fnk_swarm)
uv run textual run --dev src/fnk_swarm/app.py   # com o console de devtools (`uv run textual console`)
uv run pytest -q             # testes (Textual pilot, sem terminal real)
```

Dependências: só com `uv add <pacote>` / `uv add --dev <pacote>`; nunca `pip install`.
Python >= 3.12. Plano e próximos passos ficam em `docs/plans/roadmap.md`: marque os itens ao concluir.

## Arquitetura

```
src/fnk_swarm/
├── __init__.py        # só __version__ (não importa Textual)
├── __main__.py        # python -m fnk_swarm
├── app.py             # main() + FnkSwarmApp: composição, foco, bindings, breakpoints, roteamento
├── core/              # SEM imports de Textual: testável e reaproveitável
│   ├── config.py      # Settings vindas do ambiente (.env opcional, lido em UTF-8)
│   ├── paths.py       # platformdirs: dados/config/logs/db + trava contra caminhos no repo
│   ├── models.py      # Session (chat|agent), Message, status IDLE/RUNNING/READY/ERROR
│   ├── providers.py   # Provider protocol, ProviderError, MockProvider, create_provider
│   ├── agents.py      # agentes de terminal: shutil.which + asyncio.create_subprocess_exec
│   └── storage.py     # histórico SQLite (sessões + mensagens) no diretório de dados
├── widgets/           # um widget por arquivo
│   ├── sidebar.py     # seções INSTANCES (agentes) e CHATS com status ● RUNNING / ● READY / ○ IDLE
│   ├── folder_tabs.py # abas estilo pasta (Preview / Chat, Diff, Terminal) ligadas à borda do painel
│   ├── banner.py      # empty state: lockup FNK + assinatura SWARM em Unicode, 3 níveis responsivos
│   ├── chat_view.py   # ChatPanel: SessionHeader (sessão, provider/modelo, INSERT|NORMAL) + transcript + Input
│   ├── views.py       # Diff e Terminal da sessão ativa (mock)
│   ├── dialogs.py     # ajuda (?) e novo chat com prompt (N)
│   └── status_bar.py  # footer de atalhos centralizado, uma variante por breakpoint
└── styles/
    ├── theme.py       # FONTE ÚNICA dos tokens (Theme "fnk-dark")
    └── main.tcss      # layout e estilo; hex só no bloco de variáveis do topo
```

Regras:
- `core/` nunca importa `textual`. Widgets se comunicam por `Message` do Textual
  (`Sidebar.SessionSelected`, `FolderTabs.Changed`, `ChatPanel.StatusChanged`) e o
  `app.py` faz o roteamento.
- Provider novo = classe com `name`, `models` (o primeiro é o padrão) e
  `async def stream(messages, *, model=None) -> AsyncIterator[str]`,
  registrada em `core/providers.py::create_provider`. Erros esperados viram
  `ProviderError` (mensagem segura para a UI). Cancelamento chega como `CancelledError`.
- Streaming roda em `@work(exclusive=True, group="stream")` por painel; `Esc` cancela o grupo.
- O app abre **vazio** (empty state). Atalhos de uma tecla (`n`, `a`, `N`, `?`, `q`) só
  disparam fora do Input (o Input consome texto); `Esc` sai do Input. Ações globais ficam
  bloqueadas com diálogo modal aberto (`FnkSwarmApp.check_action`).
- Não use `self._bindings` em widgets/telas: é atributo interno do Textual.
- `core/storage.py` e `core/agents.py` ainda não estão plugados na UI (roadmap Fases 2 e 3).
- Toda funcionalidade nova ganha teste em `tests/` usando `App.run_test()` com
  `MockProvider(delay=0)`. Para visual, gere SVG com `app.save_screenshot()` em vários tamanhos.

## Identidade visual: FNK Tech (laranja e branco sobre preto)

Paleta **estrita**: exatamente 7 cores, declaradas no topo de `main.tcss` e em
`theme.py::PALETTE`. `tests/test_theme.py` falha se qualquer outro hex aparecer no CSS,
no tema Python ou em qualquer `.py`/`.tcss` de `src/`.

| Variável TCSS | Hex | Uso |
|---|---|---|
| `$background` | `#080A0E` | canvas, transcript, footer |
| `$surface` | `#0D1017` | sidebar, input, mensagens do usuário, diálogos |
| `$primary` | `#FF9900` | laranja FNK: borda do painel, aba ativa, badge de seção ativa, teclas, cursor, RUNNING |
| `$secondary` | `#CC7A00` | laranja secundário: abas inativas, badge de seção inativa, ERROR |
| `$text` | `#FFFFFF` | branco puro: logo, títulos, itens ativos, READY, borda das mensagens YOU |
| `$text-soft` | `#E6EDF3` | texto de leitura, mensagem do empty state |
| `$text-muted` | `#8B949E` | hints, subtítulos, itens inativos, IDLE |

Aliases com o mesmo hex: `$white` (= `$text`) e `$ink` (= `$background`, texto sobre laranja).
Tons intermediários só por transparência, sem hex novo: realce de item focado
`$text-muted 18%`, divisores e borda do input sem foco `$text-muted 35%`.

- Em TCSS use `$white` em `background`/`border`: o `$text` do Textual vale `auto 87%` e
  quebra o parse (no markup de `Content`, também use `$white`).
- Markdown das mensagens não tem faixas de fundo (parágrafos, listas, citações e código
  inline transparentes; inline em `$primary` negrito). Só `MarkdownFence` ganha `$surface`.
- Paleta fechada: **nenhum tom roxo, azul ou verde**. Erro usa `$secondary` + `✕`, não vermelho.
- `TOKENS` (theme.py) e o bloco de variáveis do `main.tcss` têm os mesmos nomes e valores;
  `tests/test_theme.py` falha se divergirem ou se aparecer hex fora do bloco.
- Bordas finas `round` em `$primary` no painel e nos diálogos; abas inativas em `$secondary`.
- Badges de seção: fundo laranja, texto `$ink` em negrito.
- Empty state (`widgets/banner.py`): lockup abaixo, renderizado com **Rich markup** usando
  as cores de `TOKENS`: `█`, `◆` e letras em `$text` negrito; sombra/moldura
  (`╔ ╗ ╚ ╝ ═ ║ ◢ ◣ ◤ ◥ ╭ ╮ ╰ ╯ ─ ━`) em `$primary`. Proibido pontilhado (`░`/`▒`).
  Mensagem em branco com as teclas `'n'`/`'a'` em `$primary`.

```text
          ╭───────╮
        ◢◤  ◆ FNK  ◥◣
          ╰───────╯

███████╗███╗   ██╗██╗  ██╗
██╔════╝████╗  ██║██║ ██╔╝
█████╗  ██╔██╗ ██║█████╔╝
██╔══╝  ██║╚██╗██║██╔═██╗
██║     ██║ ╚████║██║  ██╗
╚═╝     ╚═╝  ╚═══╝╚═╝  ╚═╝

━━━━◆   S  W  A  R  M   ◆━━━━
```

## Responsividade (regra estrita)

- **Proibido largura/altura fixa rígida nos painéis principais.** Use `1fr`, `%` ou `auto`
  com `min-width`/`max-width`. Alturas fixas só em linhas de 1-3 células (footer, abas, itens).
- Todo texto de sidebar, aba e footer usa `text-wrap: nowrap; text-overflow: ellipsis;`
  (ou é desenhado já cortado no `render()`): nada pode quebrar linha ou empurrar bordas.
- Raiz com `overflow-x: hidden`; `overflow-y: auto` só nas listas da sidebar, no histórico
  de mensagens, nas views Diff/Terminal e nos diálogos.
- Breakpoints (`app.py::layout_mode`, aplicados à Screen no `on_resize`):

| Classe | Condição | Comportamento |
|---|---|---|
| `-wide` | `width >= 105` | sidebar `24%` (min 24, max 32), status por extenso, footer completo |
| `-medium` | `75 <= width < 105` | sidebar ~20 col, status só com ícone, footer enxuto |
| `-compact` | `width < 75` ou `height < 20` | sidebar recolhida (`Ctrl+B` mostra), painel 100%, footer essencial + badge `☰ ^B n` |

- Banner (`widgets/banner.py`) decide pelo **próprio** tamanho e nunca passa de `width - 4`:
  full (selo `◆ FNK` + FNK em bloco + assinatura, ~33×16), compact (FNK em bloco +
  assinatura, ~33×11), minimal (`◆ FNK SWARM` + mensagem curta). O primeiro que cabe vence.
- `FolderTabs` encolhe os rótulos (completo → curto → inicial) conforme a largura.
- Teste novos layouts em pelo menos 130×38, 90×30, 64×24 e 44×16.

## Segurança (regra estrita)

- Chaves de API **somente** via variáveis de ambiente (`.env` local, carregado por
  `python-dotenv`, ou o ambiente do shell). Leia com `Settings.api_key("NOME_DA_VAR")`.
  Nunca hardcode, nunca grave em arquivo de config, banco, log, notificação ou mensagem
  de erro, nunca passe chave como argumento de linha de comando a subprocessos.
- `.env` nunca é commitado; `.env.example` lista as variáveis **sem valores**.
- Dados locais (histórico, `*.db`, logs, cache) ficam em `platformdirs.user_data_dir("fnk-swarm")`
  e configurações em `platformdirs.user_config_dir("fnk-swarm")` (sobrescrevíveis por
  `FNK_SWARM_DATA_DIR` / `FNK_SWARM_CONFIG_DIR`). `core/paths.py` recusa qualquer caminho
  dentro do repositório; crie o diretório com `ensure_data_dir()` (0700 em POSIX).
  Nunca fixe `~/.local/share` nem escreva dados de usuário dentro do repo.
- `.gitignore` bloqueia `.env*`, `*.db`, `*.sqlite*`, `data/`, `logs/`: não afrouxe.
- Ao plugar agentes de terminal: nunca `shell=True` com texto vindo do usuário ou do
  modelo; use lista de argumentos e confirme comandos destrutivos na UI.

## Compatibilidade Linux, Windows e macOS (regra estrita)

- Caminhos: **só `pathlib.Path`** (nada de `os.path.join` nem `"a/" + b`). Diretórios do
  sistema sempre via `core/paths.py` (platformdirs, `appauthor=False`):
  Linux `~/.local/share/fnk-swarm` · Windows `%LOCALAPPDATA%\fnk-swarm` ·
  macOS `~/Library/Application Support/fnk-swarm`.
- **`encoding="utf-8"` explícito** em todo `read_text`, `write_text`, `open`, `load_dotenv`
  e na decodificação de subprocessos. O padrão do Windows é cp1252 e quebra com `◆`, `━`, `ç`.
- Agentes (`core/agents.py`): `shutil.which()` para achar o binário (pega `.exe`/`.cmd` via
  PATHEXT) e `asyncio.create_subprocess_exec` com lista de argumentos. Proibido `tmux`,
  `pty`, `fcntl`, `termios`, `os.fork`, sinais POSIX e `shell=True`. Encerrar com
  `terminate()`/`kill()`. O filho recebe `PYTHONIOENCODING=utf-8`/`PYTHONUTF8=1`; saída
  decodificada em UTF-8 com `errors="replace"`. Em `.cmd`/`.bat` no Windows, argumentos com
  `" % ^ & | < > !` são recusados (cmd.exe os reinterpreta).
- `.gitattributes` força LF em todos os SOs; `AGENTS.md` é symlink (no Windows sem
  `core.symlinks` vira um arquivo de texto com o nome do alvo: edite sempre o `CLAUDE.md`).
- CI (`.github/workflows/ci.yml`): `uv sync --locked` + `uv run pytest -q` em
  `ubuntu-latest`, `windows-latest` e `macos-latest`, **sem** `PYTHONUTF8` (pega encoding implícito).
- No Windows, rode no Windows Terminal (o `conhost` antigo não desenha bem os blocos).
  Instalar o uv: `powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"`.

## Atalhos atuais

Fora do Input (modo NORMAL): `n` novo chat · `a` novo agente · `N` chat com prompt inicial ·
`m` troca o modelo da sessão (vale na próxima resposta) · `?` ajuda · `q` sair. Em qualquer lugar: `Tab` alterna Preview / Chat → Diff → Terminal · `Ctrl+B`
sidebar · `Ctrl+W` fecha a sessão · `Ctrl+PgDn`/`Ctrl+PgUp` (ou `Alt+↓`/`Alt+↑`) troca de
sessão · `Esc` interrompe a resposta ou volta para a sidebar · `Ctrl+Q` sair. `Enter` na
sidebar abre a sessão. `Tab` tem prioridade, então para mover o foco use `Shift+Tab` ou `Esc`.
`Ctrl+W` tem prioridade sobre o "apagar palavra" do Input (use `Ctrl+Backspace`).

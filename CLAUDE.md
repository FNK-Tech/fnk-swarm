# FNK Swarm

TUI em Python (Textual) **100% focado em orquestrar agentes CLI de terminal** (Claude Code,
OpenCode, Codex, Gemini, Aider…): um **Orquestrador** fixado no topo e várias **instâncias**
rodando em paralelo. Não há chat de API HTTP. Multiplataforma: **Linux, Windows e macOS**
(CI em matriz nos três). Interface em **9 idiomas**. `AGENTS.md` é symlink deste arquivo:
edite só o `CLAUDE.md`.

## Comandos

```bash
uv sync                      # instala dependências (runtime + dev)
uv run fnk-swarm             # abre a TUI (entrada: fnk_swarm.app:main; ou uv run python -m fnk_swarm)
uv run fnk-swarm spawn --name <nome> --prompt <texto> [--agent <cli>]   # enfileira uma instância
uv run textual run --dev src/fnk_swarm/app.py   # com o console de devtools (`uv run textual console`)
uv run pytest -q             # testes (Textual pilot + agente falso em Python, sem terminal real)
```

Dependências: só com `uv add <pacote>` / `uv add --dev <pacote>`; nunca `pip install`.
Python >= 3.12. Plano e próximos passos ficam em `docs/plans/roadmap.md`: marque os itens ao concluir.

## Arquitetura (agents-only)

```
src/fnk_swarm/
├── __init__.py        # só __version__ (não importa Textual)
├── __main__.py        # python -m fnk_swarm
├── app.py             # main() + CLI `spawn` + FnkSwarmApp: sessões, foco, bindings,
│                      # breakpoints, idioma (relabel), acento ao vivo, fila de spawn
├── core/              # SEM imports de Textual: testável e reaproveitável
│   ├── i18n.py        # 9 idiomas, t(key, lang, **kw), prompts padrão do Orquestrador
│   ├── config.py      # Settings (ambiente/.env) + AppConfig (config.json) + presets de cor
│   ├── paths.py       # platformdirs: dados/config/config.json/db/logs/spawn-queue + trava do repo
│   ├── models.py      # Session (ORCHESTRATOR|INSTANCE, agente, agent_session), Message, status
│   ├── agents.py      # AgentSpec por CLI, shutil.which + asyncio.create_subprocess_exec
│   ├── spawn.py       # fila de arquivos do `fnk-swarm spawn` (enqueue/drain atômicos)
│   └── storage.py     # histórico SQLite (sessões + mensagens); ainda não plugado na UI
├── widgets/           # um widget por arquivo
│   ├── _tr.py         # tr(widget, key): idioma e acento vindos do app
│   ├── sidebar.py     # ORCHESTRATOR (topo, só quando existe) + INSTANCES, status traduzidos
│   ├── folder_tabs.py # abas estilo pasta: Terminal, Diff, Settings (rótulos i18n, cell_len)
│   ├── banner.py      # empty state: lockup FNK + instrução + seletor de idioma
│   ├── agent_panel.py # aba Terminal de uma sessão: cabeçalho, RichLog da saída, Input de tarefas
│   ├── views.py       # aba Diff (mock até ler `git diff` real)
│   ├── settings_view.py # aba Settings: Select, Switch, Input, TextArea, Button
│   ├── dialogs.py     # ajuda (?) e novo agente com prompt (N)
│   └── status_bar.py  # footer de atalhos centralizado, uma variante por breakpoint
└── styles/
    ├── theme.py       # PALETTE/TOKENS + make_theme(accent) (fonte única das cores)
    └── main.tcss      # layout e estilo; hex só no bloco de variáveis do topo
```

### Como um agente roda

- Cada tarefa roda o CLI em modo **não interativo** (`AgentSpec.argv`), sem PTY nem tmux:
  `claude -p`, `opencode run`, `codex exec -`, `gemini`, `aider --message <prompt>`.
- O prompt vai pelo **stdin** (`prompt_via="stdin"`) sempre que o CLI aceita: evita o limite
  de linha de comando do Windows e o cmd.exe reinterpretando `< > " %` em agentes `.cmd`.
  Binário desconhecido (ex.: `default_agent` customizado) também recebe pelo stdin.
- Claude Code mantém o contexto por sessão: `--session-id <uuid>` na 1ª tarefa e
  `--resume <uuid>` nas seguintes (`Session.agent_session`). Validado com o CLI real.
- Saída: linhas UTF-8 com ANSI convertido (`Text.from_ansi`) num `RichLog(min_width=1)`.
  Status: RUNNING → READY (código 0) ou ERROR (código != 0 / binário ausente). `Esc` cancela o
  worker do grupo `run`, que encerra o processo (`terminate()`/`kill()`).
- Orquestrador: com `auto_start_orchestrator=True`, `on_mount` cria a sessão `Orchestrator`
  (título traduzido) com `default_agent` e envia `orchestrator_prompt`. No modo `autonomous`
  o Claude recebe `--allowedTools "Bash(fnk-swarm spawn:*)"` (só esse comando liberado).
- `fnk-swarm spawn --name X --prompt Y [--agent Z]` grava um JSON em
  `user_data_dir/spawn-queue/` (tmp + `Path.replace`, atômico em todo SO). O TUI aberto
  consome a fila a cada 1 s (`drain_spawn_queue`) e cria a instância sem roubar o foco.
  O agente filho recebe `FNK_SWARM_DATA_DIR` (mesma fila) e o diretório do venv no fim do PATH.

### Regras

- `core/` nunca importa `textual`. Widgets se comunicam por `Message` do Textual
  (`Sidebar.SessionSelected`, `FolderTabs.Changed`, `AgentPanel.StatusChanged`,
  `SettingsView.Saved`) e o `app.py` faz o roteamento.
- Agente novo = `AgentSpec` em `core/agents.py::KNOWN_AGENTS` (args do modo não interativo,
  `prompt_via`, e opcionalmente `first_run_args`/`next_run_args`/`autonomous_args`).
- Execução em `@work(exclusive=True, group="run")` por painel; `Esc` cancela o grupo.
- O app abre no empty state (ou com o Orquestrador, se habilitado). Atalhos de uma tecla
  só disparam fora de campos de texto (Input/TextArea consomem texto); `Esc` sai do campo.
  Ações globais ficam bloqueadas com diálogo modal aberto (`FnkSwarmApp.check_action`).
- Não use `self._bindings` em widgets/telas: é atributo interno do Textual.
- Toda funcionalidade nova ganha teste em `tests/` com `App.run_test()` e o agente falso de
  `tests/conftest.py` (`FAKE`: lê o stdin; "slow" demora, "fail" sai com código 3).
  Confira também que o widget **aparece** (região com altura), não só que os dados existem.
  Para ver a tela como texto: `app.screen._compositor.render_strips()`.

## Internacionalização (9 idiomas)

- `core/i18n.py`: `en`, `pt`, `es`, `fr`, `de`, `ru`, `zh`, `ja`, `ko`, nessa ordem, com rótulos
  nativos `EN • PT • ES • FR • DE • RU • 中文 • 日本語 • 한국어`. `t(key, lang, **kw)` cai para
  `en` (e por fim devolve a própria chave); sem kwargs devolve o texto cru com `{placeholders}`.
- **Toda string visível** sai do i18n: banner, abas, sidebar, status, footer, ajuda (a
  descrição de cada `Binding` é a chave i18n), diálogos, Settings, Terminal, notificações e
  os prompts padrão do Orquestrador (`orchestrator.guided` / `orchestrator.autonomous`).
- `tests/test_i18n.py` exige as mesmas chaves e os mesmos `{placeholders}` nos 9 idiomas e
  nenhuma string vazia. Chave nova = adicionar nas 9 tabelas.
- Trocar idioma (`l`, ou salvar em Settings) chama `FnkSwarmApp.relabel()`: cada widget
  reaplica seus textos (`relabel()` / `refresh()`), sem recriar sessões. Saída antiga dos
  agentes no RichLog não é retraduzida.
- **Regra CJK (largura dupla, estrita):** nunca use `len()` para largura visual. Use
  `rich.cells.cell_len` (banner, abas, ajuda) e, em Labels, o corte do Textual
  (`text-wrap: nowrap; text-overflow: ellipsis;`). `banner.wrap_cells` quebra entre
  ideogramas CJK. `tests/test_layout_i18n.py` roda os 9 idiomas em 4 tamanhos e falha se
  qualquer widget passar da borda ou se um texto de uma linha quebrar.

## Configuração (`config.json`)

`platformdirs.user_config_dir("fnk-swarm") / "config.json"`, UTF-8, gravado de forma atômica
(`save_config`). Ausente ou corrompido → padrões; campo inválido → padrão daquele campo.

| Campo | Tipo / valores | Padrão |
|---|---|---|
| `language` | `en` `pt` `es` `fr` `de` `ru` `zh` `ja` `ko` | `"en"` |
| `theme_preset` | `fnk-orange` (`#FF9900`), `terminal-green` (`#00E58A`), `arctic-white` (`#FFFFFF`), `custom` | `"fnk-orange"` |
| `custom_accent` | hex `#RRGGBB` validado (usado com `custom`) | `"#FF9900"` |
| `default_agent` | nome do CLI (`claude`, `opencode`, … ou outro binário no PATH) | `"claude"` |
| `auto_start_orchestrator` | bool | `true` |
| `orchestrator_mode` | `guided` \| `autonomous` | `"guided"` |
| `orchestrator_prompt` | texto livre; vazio → padrão do i18n para (idioma, modo) | padrão `guided` em `en` |

- **Sincronização do prompt** (`AppConfig.with_changes` e a aba Settings): ao trocar
  `language` ou `orchestrator_mode`, se o prompt atual ainda é igual ao padrão do par
  anterior, ele vira o padrão do novo par; prompt escrito pelo usuário é preservado.
  "Restaurar padrão" põe o padrão do idioma/modo selecionados.
- Settings só aplica ao **Salvar** (botão ou `Ctrl+S`): grava o JSON, troca idioma e acento na
  hora. Acento personalizado inválido mostra aviso e nada é salvo.
- Testes nunca tocam o config real: `FnkSwarmApp(persist=False)` por padrão; com `persist=True`
  use `Settings(config_dir=tmp_path)`.

## Identidade visual: FNK Tech (acento sobre preto)

Paleta **estrita** de 7 cores, declaradas no topo de `main.tcss` e em `theme.py::PALETTE`:

| Variável TCSS | Hex | Uso |
|---|---|---|
| `$background` | `#080A0E` | canvas, terminal, footer |
| `$surface` | `#0D1017` | sidebar, inputs, Settings, diálogos |
| `$primary` | `#FF9900` | **acento** (muda com o preset): borda do painel, aba ativa, badges, teclas, cursor, RUNNING |
| `$secondary` | `#CC7A00` | acento secundário = acento 20 % em direção ao preto: abas inativas, ERROR |
| `$text` | `#FFFFFF` | branco puro: logo, títulos, itens ativos, READY |
| `$text-soft` | `#E6EDF3` | texto de leitura, saída dos agentes |
| `$text-muted` | `#8B949E` | hints, subtítulos, itens inativos, IDLE |

- Aliases com o mesmo hex: `$white` (= `$text`) e `$ink` (= `$background`, texto sobre acento).
  Tons intermediários só por transparência: `$text-muted 18%` (realce) e `$text-muted 35%`
  (divisores e bordas sem foco).
- **Hex permitidos no código**: as 7 da paleta + os acentos dos presets de `config.py`
  (`#00E58A`). `tests/test_theme.py` falha com qualquer outro hex em `src/` e valida os presets.
  O verde existe **só** como preset de acento escolhido pelo usuário; o padrão é laranja.
- **Acento ao vivo** (`FnkSwarmApp.apply_accent`): registra `make_theme(accent)` (markup de
  `Content`) e reinjeta o `main.tcss` com as linhas `$primary`/`$secondary` trocadas
  (`stylesheet.add_source` + `refresh_css`), porque a variável declarada no TCSS vence o tema.
- Em TCSS use `$white` em `background`/`border`: o `$text` do Textual vale `auto 87%`.
- Paleta fechada: nada de roxo/azul. Erro usa `$secondary` + `✕`, não vermelho.
- Badges de seção: fundo acento, texto `$ink` negrito. Bordas `round` em `$primary`.
- Empty state (`widgets/banner.py`), Rich markup com as cores de `TOKENS` e o acento atual:
  `█`, `◆` e letras em `$text` negrito; moldura/sombra (`╔ ╗ ╚ ╝ ═ ║ ◢ ◣ ◤ ◥ ╭ ╮ ╰ ╯ ─ ━`)
  no acento. Proibido pontilhado (`░`/`▒`). Abaixo: subtítulo, instrução (`'a'` e `','` no
  acento) e o seletor de idioma (ativo no acento):
  `-wide`/`-medium`: `EN • PT • ES • FR • DE • RU • 中文 • 日本語 • 한국어  ('l' to switch)`;
  `-compact` (ou quando não cabe): `[ 中文 ] ('l' to switch)`.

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
  com `min-width`/`max-width`. Alturas fixas só em linhas de 1-3 células (footer, abas,
  itens) e no `TextArea` do prompt (8 linhas, dentro de área rolável).
- Todo texto de sidebar, aba, footer e rótulo de Settings usa
  `text-wrap: nowrap; text-overflow: ellipsis;` (ou é desenhado já cortado no `render()`).
- Raiz com `overflow-x: hidden`; `overflow-y: auto` só nas listas da sidebar, na saída do
  agente, no Diff, na aba Settings e nos diálogos. `RichLog` sempre com `min_width=1`
  (o padrão 78 estoura telas estreitas).
- Breakpoints (`app.py::layout_mode`, aplicados à Screen no `on_resize`):

| Classe | Condição | Comportamento |
|---|---|---|
| `-wide` | `width >= 105` | sidebar `24%` (min 24, max 32), status por extenso, footer completo |
| `-medium` | `75 <= width < 105` | sidebar ~20 col, status só com ícone, footer enxuto |
| `-compact` | `width < 75` ou `height < 20` | sidebar recolhida (`Ctrl+B` mostra), painel 100%, footer essencial + badge `☰ ^B n`, seletor de idioma compacto |

- Banner decide pelo **próprio** tamanho e nunca passa de `width - 4` (medido com `cell_len`):
  full (selo + FNK + assinatura), compact (FNK + assinatura), minimal (`◆ FNK SWARM`).
- `FolderTabs` encolhe os rótulos (completo → inicial) conforme a largura visual.
- Teste novos layouts em pelo menos 130×38, 90×30, 64×24 e 44×16, em `en` e num idioma CJK.

## Segurança (regra estrita)

- Chaves de API **somente** via variáveis de ambiente (`.env` local, carregado por
  `python-dotenv`, ou o ambiente do shell); os agentes CLI as herdam do ambiente. Leia com
  `Settings.api_key("NOME_DA_VAR")`. Nunca hardcode, nunca grave em `config.json`, banco,
  log, notificação ou mensagem de erro, nunca passe chave como argumento a subprocessos.
- `.env` nunca é commitado; `.env.example` lista as variáveis **sem valores**.
- Dados locais (histórico, `*.db`, logs, fila de spawn) ficam em
  `platformdirs.user_data_dir("fnk-swarm")` e o `config.json` em
  `platformdirs.user_config_dir("fnk-swarm")` (sobrescrevíveis por `FNK_SWARM_DATA_DIR` /
  `FNK_SWARM_CONFIG_DIR`). `core/paths.py` recusa qualquer caminho dentro do repositório;
  crie diretórios com `ensure_data_dir()` (0700 em POSIX).
- `.gitignore` bloqueia `.env*`, `*.db`, `*.sqlite*`, `data/`, `logs/`: não afrouxe.
- Agentes: nunca `shell=True`; sempre lista de argumentos. O modo autônomo libera só
  `Bash(fnk-swarm spawn:*)` no Claude; não use flags que aprovam tudo (`--dangerously-skip-permissions`,
  `opencode run --auto`) sem confirmação explícita do usuário na UI.

## Compatibilidade Linux, Windows e macOS (regra estrita)

- Caminhos: **só `pathlib.Path`** (nada de `os.path.join` nem `"a/" + b`). Diretórios do
  sistema sempre via `core/paths.py` (platformdirs, `appauthor=False`):
  Linux `~/.local/share/fnk-swarm` + `~/.config/fnk-swarm` · Windows `%LOCALAPPDATA%\fnk-swarm` ·
  macOS `~/Library/Application Support/fnk-swarm`.
- **`encoding="utf-8"` explícito** em todo `read_text`, `write_text`, `open`, `load_dotenv`,
  `json` em disco e na leitura/escrita de subprocessos. O padrão do Windows é cp1252.
- Escrita de arquivos compartilhados (config, fila): arquivo `.tmp` + `Path.replace` (atômico).
- Agentes (`core/agents.py`): `shutil.which()` (pega `.exe`/`.cmd` via PATHEXT) e
  `asyncio.create_subprocess_exec`. Proibido `tmux`, `pty`, `fcntl`, `termios`, `os.fork`,
  sinais POSIX e `shell=True`. O filho recebe `PYTHONIOENCODING=utf-8`/`PYTHONUTF8=1`; saída
  decodificada em UTF-8 com `errors="replace"`. Em `.cmd`/`.bat` no Windows, **argumentos** com
  `" % ^ & | < > !` são recusados (por isso o prompt vai pelo stdin).
- Largura visual: `rich.cells.cell_len`, nunca `len()` (ver Internacionalização).
- `.gitattributes` força LF; `AGENTS.md` é symlink (no Windows sem `core.symlinks` vira um
  arquivo de texto com o nome do alvo: edite sempre o `CLAUDE.md`).
- CI (`.github/workflows/ci.yml`): `uv sync --locked` + `uv run pytest -q` em
  `ubuntu-latest`, `windows-latest` e `macos-latest`, **sem** `PYTHONUTF8`.
- No Windows, rode no Windows Terminal (o `conhost` antigo desenha mal blocos e CJK).
  Instalar o uv: `powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"`.

## Atalhos atuais

Fora de campos de texto: `a` novo agente · `N` novo agente com prompt · `,` abre Settings ·
`l` alterna idioma (salva no config.json) · `?` ajuda · `q` sair. Em qualquer lugar:
`Tab` alterna Terminal → Diff → Settings · `Ctrl+B` sidebar · `Ctrl+W` fecha a sessão ·
`Ctrl+PgDn`/`Ctrl+PgUp` (ou `Alt+↓`/`Alt+↑`) troca de sessão · `Esc` para o agente ou volta
para a sidebar · `Ctrl+Q` sair. Na aba Settings: `Ctrl+S` salva. `Enter` na sidebar abre a
sessão. `Tab` tem prioridade, então para mover o foco use `Shift+Tab` ou `Esc`. `Ctrl+W` tem
prioridade sobre o "apagar palavra" do Input (use `Ctrl+Backspace`).

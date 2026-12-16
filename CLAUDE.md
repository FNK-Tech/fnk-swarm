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
uv run fnk-swarm new [--name X] [--prompt Y] [--agent Z] [--main]   # enfileira uma instância (`spawn`: forma antiga)
uv run fnk-swarm delete <número>...   # no app da pasta atual (ou no que abriu o agente)
uv run fnk-swarm stop        # encerra o processo de fundo da pasta, com os agentes
uv run textual run --dev src/fnk_swarm/app.py   # com o console de devtools (`uv run textual console`)
uv run pytest -q             # testes (Textual pilot + agente falso em Python, sem terminal real)
uv run fnk-swarm --version   # -V / --help também; saem antes de abrir o Textual
fnk-swarm update            # uv tool install --force git+<origem gravada na instalação>
uv build                     # wheel + sdist em dist/ (hatchling; o wheel leva styles/*.tcss)
uv tool install --editable . # comando global `fnk-swarm` a partir do clone
```

Dependências: só com `uv add <pacote>` / `uv add --dev <pacote>`; nunca `pip install`.
Python >= 3.12. Plano e próximos passos ficam em `docs/plans/roadmap.md`: marque os itens ao concluir.

## Distribuição (Source-Available)

- **Licença proprietária**: `LICENSE` (Copyright © 2026 FNK Tech, All Rights Reserved). Pode ver,
  clonar, fazer fork e modificar para uso próprio/interno ou para PRs ao `FNK-Tech/fnk-swarm`;
  proibido redistribuir, revender, hospedar como serviço ou publicar versões rebranded. Enviar PR,
  issue ou patch concede à FNK Tech licença perpétua sobre a contribuição (§3).
  `CONTRIBUTING.md` explica o fluxo. Nunca troque por licença open source sem o dono pedir.
- `pyproject.toml`: `license = { text = "Proprietary - All Rights Reserved" }` + classifier
  `License :: Other/Proprietary License`; build com **hatchling**, `include` explícito de
  `src/fnk_swarm/styles/*.tcss` (o TUI lê o CSS em tempo de execução). `__version__` em
  `__init__.py` tem de ser igual ao `version` do `pyproject.toml` (há teste).
- Instalação: `scripts/install.sh` (Linux/macOS) e `scripts/install.ps1` (Windows, só ASCII para
  o PowerShell 5.1) instalam o uv se faltar e rodam `uv tool install --force git+https://...`;
  `FNK_SWARM_REPO` troca a origem (útil para testar com um caminho local).
- Execução global: `main()` usa `Path.cwd()` como pasta dos agentes e carrega `<cwd>/.env` e depois
  `<user_config_dir>/.env` (nenhum sobrescreve o que já está no ambiente).
- **Zero-config**: sem `config.json`, `first_available_agent()` (`claude` → `opencode` → `codex`
  → `gemini` → `aider`)
  vira o `default_agent` e a config é gravada. Sem nenhum agente no PATH, o Orquestrador não sobe
  e o banner mostra `banner.no_agents` (como instalar); nada é gravado, para detectar de novo.
- **Aviso de atualização** (`core/update.py`): só em instalação `git+...` (o `direct_url.json` do
  uv guarda o commit). `main()` liga `check_updates=True`; o app roda `git ls-remote` numa thread
  (sem prompt de senha, timeout 8 s, cache de 1 dia em `update-check.json`) e, se o commit difere,
  mostra `↑ <footer.update>` no rodapé + notificação. Falha = silêncio. Testes nunca vão à rede.
- CI: além do pytest, `uv build`, `uv tool install dist/*.whl` e `fnk-swarm --version` numa pasta
  vazia fora do repo, conferindo que o `main.tcss` foi no wheel (Ubuntu, Windows e macOS).
- README em **português** no `README.md` (principal, também é o `readme` do pacote) e nos outros
  8 idiomas da ferramenta em `README.<idioma>.md` (`en`, `es`, `fr`, `de`, `ru`, `zh`, `ja`, `ko`),
  todos com a linha `🌐` de troca de idioma. Mudou um, mude os 9: o teste exige as mesmas seções,
  blocos de código e linhas da tabela de atalhos. Padrão FNK Tech: bloco centralizado, logo
  `assets/logo.svg`, badges em `0C0E12`. A logo é o selo FNK 2×2 (F, N, K; mesma geometria do `BrandSeal` do
  `fnktech-site`) num cartão creme `#F5F2EB` com contorno `#080A0E`; no quadrante `#FF9900`, um
  enxame (orquestrador + 6 nós) no lugar da nuvem. Letras desenhadas como formas, sem `<text>`.

## Arquitetura (agents-only)

```
src/fnk_swarm/
├── __init__.py        # só __version__ (não importa Textual)
├── __main__.py        # python -m fnk_swarm
├── app.py             # main() + CLI `spawn` + FnkSwarmApp: sessões, foco, bindings,
│                      # breakpoints, idioma (relabel), acento ao vivo, fila de spawn
├── background_host.py # processo de fundo: roda o app sem terminal (SocketDriver + Host)
├── attach.py          # cliente: repassa teclado e tela pelo socket (termios, só POSIX)
├── core/              # SEM imports de Textual: testável e reaproveitável
│   ├── i18n.py        # 9 idiomas, t(key, lang, **kw), prompts padrão do Orquestrador
│   ├── legacy_prompts.py # padrões antigos do prompt do Orquestrador (só para migrar config.json)
│   ├── prompts.py     # with_rule (regras + pedido); extract_code_blocks: blocos ```...``` -> [ Prompt N ]
│   ├── config.py      # Settings (ambiente/.env) + AppConfig (config.json) + presets de cor
│   ├── paths.py       # platformdirs: dados/config/config.json/db/logs/spawn-queue + trava do repo
│   ├── models.py      # Session (ORCHESTRATOR|INSTANCE, agente, agent_session), Message, status
│   ├── agents.py      # AgentSpec por CLI, shutil.which + asyncio.create_subprocess_exec,
│   │                  # first_available_agent (zero-config)
│   ├── live.py        # processo vivo por sessão em stream-json (Claude): fila de vezes, retomada
│   ├── stream.py      # eventos JSON do Claude -> passos (ferramenta, alvo, resumo)
│   ├── worktree.py    # git worktree por instância: create/remove sem --force
│   ├── spawn.py       # fila de arquivos de `new`/`delete`/`spawn`, com o dono (app) de cada pedido
│   ├── background.py  # processo de fundo por pasta: caminhos, trava, protocolo, subir/parar
│   ├── slash.py       # autocomplete de `/`: descoberta, filtro, `parse_local` (comandos da TUI)
│   ├── mentions.py    # autocomplete de `@` (arquivos) e gatilho sob o cursor
│   ├── update.py      # aviso de atualização: commit do direct_url.json × git ls-remote
│   └── storage.py     # histórico SQLite (sessões + mensagens); ainda não plugado na UI
├── widgets/           # um widget por arquivo
│   ├── _tr.py         # tr(widget, key): idioma e acento vindos do app
│   ├── sidebar.py     # ORCHESTRATOR (topo, só quando existe) + INSTANCES, status traduzidos
│   ├── folder_tabs.py # abas estilo pasta: Terminal, Diff, Settings (rótulos i18n, cell_len)
│   ├── banner.py      # empty state: lockup FNK + instrução inicial (+ aviso sem agentes)
│   ├── agent_panel.py # aba Terminal: cabeçalho INSERT/NORMAL, saída selecionável, Copy: [ Prompt N ], Input
│   ├── prompt_area.py # PromptArea: campo de tarefa de várias linhas (painel e modal `N`)
│   ├── suggestions.py # menu de `/` e `@` acima do campo da sessão
│   ├── steps.py       # linha de cada ferramenta e linha de atividade viva
│   ├── views.py       # aba Diff (mock até ler `git diff` real)
│   ├── settings_view.py # aba Settings: Select, Switch, Input, TextArea, Button
│   ├── dialogs.py     # ajuda (?), novo agente com prompt (N), nome/renomear instância (n, r), confirmação (d)
│   └── status_bar.py  # footer de atalhos centralizado, uma variante por breakpoint
└── styles/
    ├── theme.py       # PALETTE/TOKENS + make_theme(accent) (fonte única das cores)
    └── main.tcss      # layout e estilo; hex só no bloco de variáveis do topo
```

### Segundo plano (Linux, WSL, macOS)

- `fnk-swarm` num terminal **não roda o app nele**: conecta (`attach.py`) ao processo de fundo da pasta,
  subindo-o se preciso (`python -P -m fnk_swarm.background_host`, sessão própria). O app é o mesmo
  `FnkSwarmApp`, com `SocketDriver`; `app.host` só existe ali. No Windows, com stdin/stdout redirecionados
  e nos testes com `run_test()`, o app roda no próprio processo, como antes (`app.host is None`).
- `q`, `Ctrl+C` (sem seleção) e fechar a janela **desconectam**; agentes, fila e envio automático seguem.
  Só `d`, `Ctrl+W` (= `d` na sessão ativa, com confirmação), `/delete` e `fnk-swarm delete` encerram uma
  instância; `fnk-swarm stop`, tudo. Sem instância e com o Orquestrador nunca usado
  (`worth_keeping`), desconectar encerra o processo.
- `<user_data_dir>/run/` (0700): `.lock` (flock enquanto vive: fonte da verdade), `.sock`, `.json` (id do app).
  Um terminal por vez, o mais novo assume. Sem terminal, o app não consome pedidos `new` sem dono.
- O estado vive na memória do processo: reiniciar a máquina (ou o WSL desligar a distro) o perde.
- O log (`logs/background-*.log`) nunca recebe o traceback do Textual, que mostra variáveis locais.
- Mudou o protocolo do socket? Suba `core/background.py::PROTOCOL` (o `STOP` tem de seguir valendo).
- `_exception` e `_xterm_parser` do Textual são internos: confira ao atualizar a dependência.

### Como um agente roda

- Cada tarefa roda o CLI em modo **não interativo** (`AgentSpec.argv`), sem PTY nem tmux:
  `claude -p`, `opencode run`, `codex exec -`, `gemini`, `aider --message <prompt>`.
- O prompt vai pelo **stdin** (`prompt_via="stdin"`) sempre que o CLI aceita: evita o limite
  de linha de comando do Windows e o cmd.exe reinterpretando `< > " %` em agentes `.cmd`.
  Binário desconhecido (ex.: `default_agent` customizado) também recebe pelo stdin.
  O stdin é sempre fechado em seguida, inclusive com `prompt_via="arg"` (o Aider travaria numa confirmação).
- Claude Code (`AgentSpec.live_args`) usa **um processo por sessão**, vivo entre as mensagens
  (`core/live.py`, stream-json nos dois sentidos); sobe na 1ª mensagem e o evento `result` fecha a vez.
  Depois de Esc, queda ou troca de argumentos, outro processo retoma a mesma conversa (`--resume`, ou
  `--session-id` se ela nunca existiu). Encerra ao remover o painel, trocar de agente ou sair. Os demais
  CLIs seguem com um processo por tarefa.
- **Tempo real**: todo evento passa por `AgentPanel._on_agent_event`; `core/stream.py` o transforma em
  passos (`◆` em andamento, `✓`, `✕`, `■` interrompido). Passos entram no `transcript`, nunca em
  `last_reply()`/`blocks`. Ferramenta nova com alvo: `PATH_TOOLS`/`TARGET_KEYS`.
- **Worktree por instância** (padrão em `n`, `N`, `new`; o Orquestrador fica na pasta atual):
  `<user_data_dir>/worktrees/<repo>-<hash>/<slug>`, branch `fnk/<slug>` a partir do HEAD. Falhou ou não é
  repo: abre na pasta atual com aviso. Ao fechar, só remove pasta sem nada pendente (arquivos ignorados
  também a mantêm) e branch sem commit novo; nunca `--force`.
- **Números**: `Session.number` é estável enquanto a instância existe; a nova pega o menor livre, na
  posição dele. Título padrão `instance N`; com nome próprio, `2 · nome`. A regra do Orquestrador
  (`orchestrator_rule()`) leva a lista de instâncias, reenviada só quando muda.
- **Envio automático do guiado** (`guided_auto_send`): ao fim de uma vez READY pedida pelo usuário, blocos
  fechados ` ```send N ` / ` ```send new [nome] ` vão às instâncias (`extract_sends`), até 10 por resposta,
  com o texto completo nos dois terminais e fila por instância ocupada. Erro, Esc, apagar ou desligar
  descartam a fila com aviso. A resposta da instância não volta ao Orquestrador.
- **Agente por instância**: `n`/`Ctrl+N` e `N` têm um `Select` de agente (`AgentDialog` em
  `dialogs.py`, opções de `FnkSwarmApp.agent_options`), já no `default_agent`; `Tab` chega nele e
  escolher devolve o foco ao campo que confirma. Trocar o `default_agent` nas Settings troca também
  o CLI do Orquestrador aberto (`AgentPanel.set_agent`) a partir da próxima tarefa, com
  `agent_session` novo e `runs = 0`; tarefa em curso termina no agente antigo. Instâncias não mudam.
- Toda sessão (Orquestrador, `n`, `N`, `spawn`) abre com `SessionLogo` (`widgets/banner.py`) como
  1º filho da saída, antes do "pronto" e da primeira tarefa; vira `◆ FNK SWARM` em painel estreito.
- Saída **selecionável com o mouse**: `OutputView(VerticalScroll)` com um `Static` por nota,
  tarefa e resposta (nada de `RichLog`/`Log`, que não deixam selecionar). A resposta é texto
  puro como no terminal (ANSI removido com `Text.from_ansi(...).plain`); `AgentPanel.transcript`
  guarda o mesmo texto, na ordem da tela (usado nos testes).
- Blocos ```...``` de cada resposta (`core/prompts.py::extract_code_blocks`) viram a barra
  `Copy:  [ Prompt 1 ]  [ Prompt 2 ]` logo abaixo; em tela estreita ela encolhe para
  `[ 1 ]  [ 2 ]`. Clique ou `1`..`9` (modo NORMAL, aba Terminal) copia o bloco da última
  resposta que tinha código; `y` copia a última resposta inteira. Cópia via
  `app.copy_to_clipboard` (OSC 52: Windows Terminal, iTerm2, kitty, WezTerm…) + notificação;
  nos testes, confira `app.clipboard`.
- Status: RUNNING → READY (código 0) ou ERROR (código != 0 / binário ausente). Parar o agente
  cancela o worker do grupo `run`, que encerra o processo (`terminate()`/`kill()`).
- Orquestrador: com `auto_start_orchestrator=True`, `on_mount` cria a sessão `Orchestrator`
  (título traduzido, não pode ser renomeado) com `default_agent`, parada (IDLE) e em modo NORMAL.
  **Nenhum agente roda ao abrir o app**: a primeira tarefa é a primeira mensagem do usuário.
- `orchestrator_prompt` é uma **regra** (só ler e orquestrar, agir só sobre o pedido), não uma tarefa.
  `AgentPanel._run` a junta à mensagem com `core/prompts.py::with_rule` (tags `<orchestrator_rules>` e
  `<user_request>`), lendo a config no momento do envio. CLI com `next_run_args` (Claude) a recebe uma
  vez por conversa, de novo se a regra ou o agente mudar ou se a tarefa que a levou falhou/foi parada;
  os demais, em toda tarefa. `session.messages`, o transcript e a linha `$ comando` mostram só o texto
  do usuário. Instâncias nunca a recebem. É só texto: nenhuma flag impede o agente de editar arquivos.
- **Economia de tokens** (`token_saver_agents`, vazio = desligada): a regra `token_saver.rule` do i18n, no
  idioma da UI, vai em `<token_saving_rules>` para o Orquestrador e as instâncias cujo agente está
  marcado (`FnkSwarmApp.token_saver_rule`, lida no envio). Segue a mesma entrega da regra do
  Orquestrador, e cada uma é controlada à parte (`AgentPanel._pending_rules`); nada é gravado nas pastas
  dos CLIs. Sem regra a enviar, a mensagem é o texto do usuário, sem tags. Limites: desligar no meio de
  uma conversa do Claude não apaga a regra já enviada (vale em sessão nova); com a regra junto, a mensagem
  não começa pelo texto do usuário, então um `/comando` do CLI pode não ser reconhecido. É só um pedido
  em texto, e a economia não foi medida: não prometa números.
- No modo `guided` a regra padrão pede, para cada tarefa, o nome recomendado da instância e o prompt
  exato sozinho num bloco ```text (vira `[ Prompt N ]`). No modo `autonomous` o Claude recebe `--allowedTools` só com `Bash(fnk-swarm new:*)`, `delete` e `spawn`.
- `fnk-swarm new`/`delete`/`spawn` gravam um JSON em
  `user_data_dir/spawn-queue/` (tmp + `Path.replace`, atômico em todo SO). O TUI aberto
  consome a fila a cada 1 s (`drain_spawn_queue`) sem roubar o foco. Cada app só consome pedidos com o seu `FNK_SWARM_APP_ID`
  (ou `new`/`spawn` sem dono); `delete` sem dono é recusado; restos de outros apps expiram em 24 h.
  O agente filho recebe `FNK_SWARM_DATA_DIR` (mesma fila) e o diretório do venv no fim do PATH.

### Autocomplete (`/` e `@`)

- `widgets/suggestions.py` liga o núcleo ao `PromptArea` da aba Terminal (via `key_hook`); o disco é lido
  numa thread a cada abertura do menu. Setas navegam, `Tab`/`Enter` completam, `Esc` fecha só o menu; `Enter`
  com o item já escrito por inteiro envia. Com o menu aberto, `Tab` não troca de aba (`check_action`).
- `LOCAL_COMMANDS` (`/new [nome]`, `/delete N…`, `/diff`, `/help`) são executados pelo app
  (`_on_local_command`), nunca enviados ao agente. Comando novo: entra nos dois lugares e em `slash.<nome>`.

### Regras

- `core/` nunca importa `textual`. Widgets se comunicam por `Message` do Textual
  (`Sidebar.SessionSelected`, `FolderTabs.Changed`, `AgentPanel.StatusChanged`,
  `SettingsView.Saved`) e o `app.py` faz o roteamento.
- Agente novo = `AgentSpec` em `core/agents.py::KNOWN_AGENTS` (args do modo não interativo,
  `prompt_via`, e opcionalmente `first_run_args`/`next_run_args`/`autonomous_args`).
- Execução em `@work(exclusive=True, group="run")` por painel; `Esc` cancela o grupo.
- O app abre no empty state (ou com o Orquestrador parado, se habilitado), sempre em modo NORMAL.
  Ações globais ficam bloqueadas com diálogo modal aberto (`FnkSwarmApp.check_action`).

### Foco: INSERT × NORMAL

- O campo da sessão é um `PromptArea` (várias linhas, até 35% da tela): `Enter` envia, `Ctrl+J`,
  `Alt+Enter` e, se o terminal distinguir, `Shift+Enter` quebram a linha. Colar nunca envia nem corta.
- **INSERT** (badge no acento) = o campo da sessão tem o foco: letras viram texto.
  **NORMAL** (badge branco) = foco na saída, na sidebar ou em nenhum lugar: atalhos de uma
  tecla (`n`, `N`, `i`, `r`, `d`, `y`, `1`–`9`, `,`, `?`, `q`) funcionam.
- O badge é recalculado do estado real (`AgentPanel.sync_mode`), porque blur/focus dos
  descendentes chegam em qualquer ordem.
- `Esc` em camadas (`FnkSwarmApp.action_escape`): 1) dentro de um campo de texto, só sai
  dele (Input da sessão → foco na saída; **não** para o agente); 2) em NORMAL com agente
  rodando, para o agente; 3) senão, foco na sidebar.
- Entrar no INSERT: `i` (de qualquer lugar), `Enter` na área de saída, ou clicar no Input.
- Trocar de sessão (sidebar, `Alt+↑/↓`, abertura do Orquestrador) **não** entra no Input
  (`activate(..., focus_input=False)` é o padrão). Só a instância recém-criada pelo modal de
  nome (`n`/`Ctrl+N`) já abre em INSERT, pronta para receber a tarefa.
- `Ctrl+N` tem `priority=True`: cria instância mesmo com o foco num campo de texto.
- `n`/`Ctrl+N` abrem `NameScreen` com o próximo `instance N` livre (`next_instance_name`, preenche
  buracos) já selecionado: `Enter` aceita, digitar substitui. `r` abre o mesmo modal para
  renomear a instância ativa (sidebar + cabeçalho + placeholder; `agent_session` e histórico
  ficam intactos, então a conversa do Claude continua). O Orquestrador não é renomeável.
- Não use `_bindings`, `_running` nem `_closing` em widgets/telas: são atributos internos do Textual.
- Toda funcionalidade nova ganha teste em `tests/` com `App.run_test()` e o agente falso de
  `tests/conftest.py` (`FAKE`: lê o stdin; "slow" demora, "fail" sai com código 3, "blocks" responde com dois
  blocos ```text). `new_instance(pilot, nome)` cria uma instância pelo modal de nome.
  Confira também que o widget **aparece** (região com altura), não só que os dados existem.
  Para ver a tela como texto: `app.screen._compositor.render_strips()`.

## Internacionalização (9 idiomas)

- `core/i18n.py`: `en`, `pt`, `es`, `fr`, `de`, `ru`, `zh`, `ja`, `ko`, nessa ordem, com rótulos
  nativos `EN • PT • ES • FR • DE • RU • 中文 • 日本語 • 한국어`. `t(key, lang, **kw)` cai para
  `en` (e por fim devolve a própria chave); sem kwargs devolve o texto cru com `{placeholders}`.
- **Toda string visível** sai do i18n: banner, abas, sidebar, status, footer, ajuda (a
  descrição de cada `Binding` é a chave i18n), diálogos, Settings, Terminal, barra de cópia,
  notificações e os prompts padrão do Orquestrador. O `guided` é
  `orchestrator.guided` + `orchestrator.guided_format` (regra dos blocos ```text); use sempre
  `default_orchestrator_prompt(lang, mode)`.
- `is_default_prompt` reconhece também os padrões de versões anteriores, congelados em
  `core/legacy_prompts.py`: um config.json antigo com o padrão velho migra sozinho para o novo.
  Mudou o texto de um padrão (inclusive `guided_format`)? Copie o antigo para lá, nos 9 idiomas.
- `tests/test_i18n.py` exige as mesmas chaves e os mesmos `{placeholders}` nos 9 idiomas e
  nenhuma string vazia. Chave nova = adicionar nas 9 tabelas.
- O idioma muda **só** pelo `Select` da aba Settings (o atalho `l` e o seletor do banner foram
  removidos). Salvar chama `FnkSwarmApp.relabel()`: cada widget
  reaplica seus textos (`relabel()` / `refresh()`), sem recriar sessões. Saída antiga dos
  agentes não é retraduzida.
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
| `response_color` | hex `#RRGGBB`: texto das respostas dos agentes | `"#FFCC80"` |
| `default_agent` | nome do CLI (`claude`, `opencode`, … ou outro binário no PATH) | `"claude"` |
| `auto_start_orchestrator` | bool (abre a sessão do Orquestrador, parada, ao iniciar) | `true` |
| `check_updates` | bool (aviso `↑` no rodapé quando o repo tem commit novo) | `true` |
| `guided_auto_send` | bool (no modo `guided`, o Orquestrador envia os blocos `send` às instâncias) | `false` |
| `token_saver_agents` | lista de nomes de agentes que recebem a regra de economia; inválida → `[]` | `[]` (desligado) |
| `orchestrator_mode` | `guided` \| `autonomous` | `"guided"` |
| `orchestrator_prompt` | regra enviada junto com o pedido do usuário; texto livre; vazio → padrão do i18n para (idioma, modo) | padrão `guided` em `en` |

- **Sincronização do prompt** (`AppConfig.with_changes` e a aba Settings): ao trocar
  `language` ou `orchestrator_mode`, se o prompt atual ainda é igual ao padrão do par
  anterior, ele vira o padrão do novo par; prompt escrito pelo usuário é preservado.
  "Restaurar padrão" preenche todos os campos com os padrões de AppConfig() (agente padrão:
  first_available_agent(), como no zero-config); só vale ao Salvar.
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
| `$text-soft` | `#E6EDF3` | texto de leitura (a resposta dos agentes usa `response_color`) |
| `$text-muted` | `#8B949E` | hints, subtítulos, itens inativos, IDLE |

- Aliases com o mesmo hex: `$white` (= `$text`) e `$ink` (= `$background`, texto sobre acento).
  Tons intermediários só por transparência: `$text-muted 18%` (realce) e `$text-muted 35%`
  (divisores e bordas sem foco).
- **Hex permitidos no código**: as 7 da paleta + os acentos dos presets (`#00E58A`) e a cor de resposta
  padrão (`#FFCC80`), em `config.py`. `tests/test_theme.py` falha com qualquer outro hex em `src/` e valida os presets.
  O verde existe **só** como preset de acento escolhido pelo usuário; o padrão é laranja.
- **Acento ao vivo** (`FnkSwarmApp.apply_accent`): registra `make_theme(accent)` (markup de
  `Content`) e reinjeta o `main.tcss` com as linhas `$primary`/`$secondary` trocadas
  (`stylesheet.add_source` + `refresh_css`), porque a variável declarada no TCSS vence o tema.
- Em TCSS use `$white` em `background`/`border`: o `$text` do Textual vale `auto 87%`.
- Paleta fechada: nada de roxo/azul. Erro usa `$secondary` + `✕`, não vermelho.
- Badges de seção: fundo acento, texto `$ink` negrito. Bordas `round` em `$primary`.
- Empty state (`widgets/banner.py`), Rich markup com as cores de `TOKENS` e o acento atual:
  `█`, `◆` e letras em `$text` negrito; moldura/sombra (`╔ ╗ ╚ ╝ ═ ║ ◢ ◣ ◤ ◥ ╭ ╮ ╰ ╯ ─ ━`)
  no acento. Proibido pontilhado (`░`/`▒`). Abaixo, só a instrução inicial (`'n'` e `','` no
  acento); sem subtítulo e sem seletor de idioma.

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
  agente, no Diff, na aba Settings e nos diálogos. Se usar `RichLog`, sempre `min_width=1`
  (o padrão 78 estoura telas estreitas).
- Breakpoints (`app.py::layout_mode`, aplicados à Screen no `on_resize`):

| Classe | Condição | Comportamento |
|---|---|---|
| `-wide` | `width >= 105` | sidebar `24%` (min 24, max 32), status por extenso, footer completo |
| `-medium` | `75 <= width < 105` | sidebar ~20 col, status só com ícone, footer enxuto |
| `-compact` | `width < 75` ou `height < 20` | sidebar recolhida (`Ctrl+B` mostra), painel 100%, footer essencial + badge `☰ ^B n` |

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
  `fnk-swarm new`, `delete` e `spawn` no Claude; não use flags que aprovam tudo (`--dangerously-skip-permissions`,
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

## Atalhos atuais

Modo NORMAL (fora de campos de texto): `n` nova instância (modal de nome + agente) · `N` nova instância
com nome opcional + prompt + agente (`Tab` alterna os campos) · `d` deleta o agente destacado na sidebar
(ou o ativo) após `ConfirmScreen` (`Enter`/`y` × `Esc`/`n`; o Orquestrador não sai) · `i` entra no INSERT · `r` renomeia a instância ativa · `y` copia a última resposta ·
`1`–`9` copia o `[ Prompt N ]` da última resposta (aba Terminal) · `,` abre Settings · `?` ajuda ·
`q` sair. Na área de saída: `Enter` também entra no INSERT.

Em qualquer lugar: `Ctrl+N` nova instância (prioridade, funciona até dentro do Input) ·
`Tab` alterna Terminal → Diff → Settings (ou completa a sugestão de `/` e `@`) · `Ctrl+B` sidebar · `Ctrl+W` deleta a sessão ativa (confirma) ·
`Ctrl+PgDn`/`Ctrl+PgUp` (ou `Alt+↓`/`Alt+↑`) troca de sessão · `Esc` sai do campo de texto →
para o agente → volta para a sidebar · `Ctrl+Q` (e `q`, `Ctrl+C`) fecha a tela; os agentes seguem. Na aba Settings: `Ctrl+S` salva.
`Enter` na sidebar abre a sessão (sem entrar no Input). `Tab` tem prioridade, então para mover
o foco use `Shift+Tab` ou `Esc`. `Ctrl+W` tem prioridade sobre o "apagar palavra" do Input
(use `Ctrl+Backspace`). Não existe mais o atalho `l`: idioma só na aba Settings.

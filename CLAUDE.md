# FNK Swarm

TUI em Python (Textual) **só para orquestrar agentes CLI de terminal** (Claude Code, OpenCode, Codex, Gemini,
Aider…): um **Orquestrador** no topo e várias **instâncias** em paralelo. Sem chat de API HTTP. Roda em
**Linux, Windows e macOS** (CI nos três), em **9 idiomas**. `AGENTS.md` é symlink deste arquivo: edite só o
`CLAUDE.md`.

## Antes de mexer, leia o documento da área

| Vai mexer em | Leia |
|---|---|
| Módulos, quem faz o quê, regras de código | `docs/dev/arquitetura.md` |
| Execução dos agentes, regras do Orquestrador, worktree, semente, limite de uso, perfis, custo | `docs/dev/agentes.md` |
| Processo de fundo, socket, `attach` | `docs/dev/segundo-plano.md` |
| Foco, INSERT/NORMAL, atalhos, autocomplete `/` e `@` | `docs/dev/interacao.md` |
| Cores, banner, TCSS, breakpoints | `docs/dev/visual.md` |
| Textos, idiomas, prompts padrão | `docs/dev/i18n.md` |
| `config.json`, aba Settings | `docs/dev/config.md` |
| Caminhos, encoding, subprocessos no Windows | `docs/dev/compatibilidade.md` |
| Instalação, licença, atualização, CI, README | `docs/dev/distribuicao.md` |

## Comandos

```bash
uv sync                      # dependências (runtime + dev)
uv run fnk-swarm             # abre a TUI (ou: uv run python -m fnk_swarm)
uv run pytest -q             # testes (Textual pilot + agente falso, sem terminal real)
uv run textual run --dev src/fnk_swarm/app.py   # com o console de devtools
uv build                     # wheel + sdist (o wheel leva styles/*.tcss)
uv run fnk-swarm new|send|wait|result|merge|resume|cost|delete|list|stop   # comandos do app aberto (--help)
uv run python scripts/bench.py run --label X    # custo contra o Claude sozinho (gasta tokens)
```

Dependências só com `uv add` / `uv add --dev`; nunca `pip install`. Python >= 3.12. Plano em
`docs/plans/roadmap.md`: marque os itens ao concluir.

## Arquitetura

```
src/fnk_swarm/
├── cli.py             # main() e os comandos do terminal; NÃO importa Textual nem app.py (velocidade)
├── app.py             # FnkSwarmApp: sessões, foco, bindings, fila de pedidos
├── background_host.py # processo de fundo (SocketDriver + Host); attach.py é o cliente (POSIX)
├── core/              # SEM imports de Textual
│   ├── agents.py      # AgentSpec por CLI (KNOWN_AGENTS), subprocessos
│   ├── live.py, stream.py    # processo vivo por sessão em stream-json; eventos -> passos
│   ├── shared.py      # semente: contexto inicial pago uma vez e bifurcado; resumo do projeto
│   ├── limits.py      # limite de uso: detecção e hora de liberar
│   ├── results.py     # o que `result`, `wait` e `cost` leem; respostas aos pedidos
│   ├── spawn.py       # fila de pedidos (`new`, `send`, `resume`, `delete`), com dono
│   ├── worktree.py    # git worktree por instância, nunca --force; merge sem commit, tudo ou nada
│   ├── ponytail.py    # regra opcional, texto de terceiro (MIT)
│   ├── background.py, config.py, paths.py, models.py, prompts.py, i18n.py, legacy_prompts.py
│   └── slash.py, mentions.py, update.py, storage.py (ainda fora da UI)
├── widgets/           # um widget por arquivo; tr(widget, key) em _tr.py
└── styles/            # theme.py (PALETTE/TOKENS) e main.tcss
```

- `core/` nunca importa `textual`. Widgets falam por `Message` do Textual; o `app.py` roteia.
- Agente novo = `AgentSpec` em `KNOWN_AGENTS`. Execução em `@work(exclusive=True, group="run")` por painel.
- Não use `_bindings`, `_running` nem `_closing` em widgets/telas: são internos do Textual.
- Mudou o protocolo do socket? Suba `core/background.py::PROTOCOL`.

## Comportamentos que não podem quebrar

- **Nenhum agente roda ao abrir o app.** A primeira tarefa é a primeira mensagem do usuário.
- `q`, `Ctrl+C` e fechar a janela só **desconectam** (Linux, WSL, macOS); os agentes seguem. Só `d`, `Ctrl+W`,
  `/delete`, `fnk-swarm delete` e `fnk-swarm stop` encerram algo.
- O prompt vai pelo **stdin**, sempre fechado em seguida. `session.messages`, o transcript e a linha `$ comando`
  mostram só o texto do usuário, nunca as regras (`<orchestrator_rules>`, `<token_saving_rules>`, `<ponytail_rules>`).
- A regra do Orquestrador (`orchestrator_rule()`) não leva nada volátil (status, hora): cada mudança a reenvia.
- Passos de ferramenta entram no `transcript`, nunca em `last_reply()` nem em `blocks`. A saída é selecionável
  com o mouse: nada de `RichLog`/`Log`.
- Worktree só é removido sem nada pendente (arquivo ignorado conta); branch, só sem commit novo.
- `Session.number` é fixo enquanto a instância existe. Trocar o `default_agent` troca o CLI do Orquestrador, não o
  das instâncias.
- **Semente** (`share_context`): as conversas do Claude começam com `--fork-session`. O `claudeMdExcludes` do
  worktree só vale para conversa bifurcada (`fork_options`); sem semente, a instância tem de ler o CLAUDE.md dela. O
  `total_cost_usd` de quem bifurca inclui o custo da semente: desconte.
- **Contexto leve** (`light_context`, padrão): sessões do Claude só com as ferramentas essenciais (`light_args`). A
  escolha é fixa por instância (`Session.light`): trocar as ferramentas no meio perde o cache.
- **Permissões** (`permissions`): sem elas o CLI recusa até editar arquivos, porque não há terminal para perguntar. Só as
  instâncias recebem; o Orquestrador, nunca. O modo que o usuário escolheu no próprio Claude Code vence o `auto`.
- **Limite de uso**: a sessão fica `PAUSED`, guarda a fila e retoma a mesma conversa. Nunca recrie com outro nome.
- `fnk-swarm wait` depende de o estado ser publicado (`_publish`) **antes** da resposta ao pedido.
- Foco: **INSERT** = campo da sessão com foco; **NORMAL** = atalhos de uma tecla. `Esc` sai do campo, depois para o
  agente, depois volta à sidebar. Trocar de sessão não entra no campo.
- `Tab`, `Ctrl+N` e `Ctrl+W` têm prioridade sobre os campos. Ações globais ficam bloqueadas com modal aberto.
- Breakpoints (`layout_mode`): `-wide` ≥ 105 colunas, `-medium` 75–104, `-compact` < 75 ou altura < 20.
- Settings só aplica ao **Salvar**. Campo inválido no `config.json` vira o padrão daquele campo. Campo novo entra em
  `AppConfig`, `from_dict`, na aba Settings e no teste de "Restaurar padrão".

## Testes

- Toda funcionalidade nova ganha teste em `tests/`, com `App.run_test()` e os agentes falsos de
  `tests/conftest.py` (`FAKE`, `LIVE`, `FORKS`). Confira que o widget **aparece** (região com altura).
- Testes nunca vão à rede, não rodam agente real nem tocam o config real (`persist=False`, ou
  `Settings(config_dir=tmp_path)`). Para ver a tela: `app.screen._compositor.render_strips()`.

## Textos (9 idiomas)

- **Toda string visível** e todo prompt do app saem de `core/i18n.py`, com as mesmas chaves e
  `{placeholders}` em `en pt es fr de ru zh ja ko`. Chave nova entra nas 9 tabelas.
- Mudou um prompt padrão do Orquestrador? Copie o antigo para `core/legacy_prompts.py`, nos 9 idiomas.
- Largura visual: `rich.cells.cell_len`, **nunca `len()`** (CJK ocupa 2 colunas).
- Mudou o `README.md`? Mude os outros 8: o teste exige a mesma estrutura.

## Visual

- Paleta **fechada** de 7 cores em `theme.py::PALETTE` e no topo do `main.tcss`: `#080A0E` `#0D1017` `#FF9900`
  (acento, muda com o preset) `#CC7A00` `#FFFFFF` `#E6EDF3` `#8B949E`. Outro hex em `src/` falha no teste. Nada de
  roxo, azul ou vermelho: erro é `$secondary` + `✕`. Em `background`/`border`, use `$white`, não `$text`.
- Sem largura/altura fixa nos painéis principais: `1fr`, `%` ou `auto` com mínimos e máximos. Textos de uma linha
  com `text-wrap: nowrap; text-overflow: ellipsis;`.
- Confira em 130×38, 90×30, 64×24 e 44×16, em `en` e num idioma CJK.

## Segurança (regra estrita)

- Chaves de API **somente** por variável de ambiente (`.env` local ou shell), lidas com `Settings.api_key(...)`.
  Nunca hardcode, nem em `config.json`, banco, log, notificação, mensagem de erro ou argumento de subprocesso.
- `.env` nunca é commitado; `.env.example` só tem nomes. Não afrouxe o `.gitignore`.
- Dados ficam nas pastas do `platformdirs` (ou `FNK_SWARM_DATA_DIR` / `FNK_SWARM_CONFIG_DIR`);
  `core/paths.py` recusa caminhos dentro do repositório. Crie diretórios com `ensure_data_dir()`.
- Agentes: nunca `shell=True`, sempre lista de argumentos. O Orquestrador tem pré-aprovados só os comandos
  `fnk-swarm` de `AgentSpec.autonomous_args` (no guiado, só os de leitura). Nada de flags que aprovam tudo
  (`--dangerously-skip-permissions`, `opencode run --auto`) sem confirmação explícita do usuário na UI.
- O log do processo de fundo nunca recebe o traceback do Textual (mostra variáveis locais).
- `LICENSE` é proprietária (source-available): nunca troque por licença open source sem o dono pedir.

## Compatibilidade Linux, Windows e macOS (regra estrita)

- Caminhos só com `pathlib.Path`; pastas do sistema via `core/paths.py`.
- `encoding="utf-8"` **explícito** em toda leitura e escrita, inclusive subprocessos.
- Arquivo compartilhado: grave em `.tmp` e use `Path.replace`.
- Proibido `tmux`, `pty`, `fcntl`, `termios`, `os.fork`, sinais POSIX (exceção: `attach.py` e
  `background_host.py`, que o Windows nunca importa).
- Em `.cmd`/`.bat`, argumentos com `" % ^ & | < > !` são recusados: prompt vai pelo stdin, JSON vai em arquivo.

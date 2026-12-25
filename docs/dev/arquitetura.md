# Arquitetura

```
src/fnk_swarm/
├── __init__.py        # só __version__ (não importa Textual)
├── __main__.py        # python -m fnk_swarm
├── cli.py             # main() e os comandos (`new`, `wait`, `merge`...), sem importar o Textual
├── app.py             # FnkSwarmApp: sessões, foco, bindings, breakpoints, idioma (relabel),
│                      # acento ao vivo, fila de pedidos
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
│   ├── worktree.py    # git worktree por instância: create/remove sem --force, merge sem commit
│   ├── shared.py      # semente: contexto inicial pago uma vez e bifurcado; resumo do projeto
│   ├── limits.py      # limite de uso: detecção e hora de liberar
│   ├── results.py     # o que `result`, `wait` e `cost` leem; respostas aos pedidos
│   ├── ponytail.py    # regra do Ponytail (texto de terceiro, MIT: o aviso fica junto)
│   ├── spawn.py       # fila de `new`/`send`/`resume`/`delete`/`spawn`, com o dono (app) de cada pedido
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

## Regras

- `core/` nunca importa `textual`. Widgets se comunicam por `Message` do Textual
  (`Sidebar.SessionSelected`, `FolderTabs.Changed`, `AgentPanel.StatusChanged`,
  `SettingsView.Saved`) e o `app.py` faz o roteamento.
- O Orquestrador roda os comandos `fnk-swarm` a cada passo: `cli.py` não importa o Textual nem o `app.py` (só para
  abrir a tela), e o que um único comando usa é importado dentro dele. Um teste em `tests/test_cli.py` confere. Com
  tudo importado no topo, cada comando levava 3,5 s no Windows; assim, 0,75 s.
- Agente novo = `AgentSpec` em `core/agents.py::KNOWN_AGENTS` (args do modo não interativo, `prompt_via`, e
  opcionalmente `first_run_args`/`next_run_args`/`autonomous_args`, `light_args` e `edit_args`/`review_args`).
- Execução em `@work(exclusive=True, group="run")` por painel; `Esc` cancela o grupo.
- Depois de um `await`, o app pode estar saindo: os widgets somem um a um e, já no `exit()`, montar um novo
  levanta `MountError`. Antes de mexer neles, confira `FnkSwarmApp.leaving` ou, em vários passos, use
  `_until_leaving()`. Casos em `tests/test_leaving.py`.
- O app abre no empty state (ou com o Orquestrador parado, se habilitado), sempre em modo NORMAL.
  Ações globais ficam bloqueadas com diálogo modal aberto (`FnkSwarmApp.check_action`).

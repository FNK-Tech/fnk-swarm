# Como os agentes rodam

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
  descartam a fila com aviso. A resposta não volta sozinha: o Orquestrador a lê com `fnk-swarm result`.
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
  exato sozinho num bloco ```text (vira `[ Prompt N ]`). No modo `autonomous` o Claude recebe `--allowedTools` só com os
  comandos `fnk-swarm` de `AgentSpec.autonomous_args`; no `guided`, só os de leitura (`READ_COMMANDS`).
- `fnk-swarm new`/`send`/`resume`/`delete`/`spawn` gravam um JSON em
  `user_data_dir/spawn-queue/` (tmp + `Path.replace`, atômico em todo SO). O TUI aberto
  consome a fila a cada 0,25 s (`drain_spawn_queue`) sem roubar o foco. Cada app só consome pedidos com o seu `FNK_SWARM_APP_ID`
  (ou `new`/`spawn` sem dono); `delete` sem dono é recusado; restos de outros apps expiram em 24 h.
  O agente filho recebe `FNK_SWARM_DATA_DIR` (mesma fila) e o diretório do venv no fim do PATH.
- A regra manda o Orquestrador passar o texto com `--prompt - <<'EOF'` e criar e esperar num comando só. Com o texto
  entre aspas no próprio comando, o shell mexe em `$` e crases, e o Claude Code recusava a primeira tentativa em 3 de 5
  rodadas ("Quoted text in this command can't be checked before it runs"). O equivalente do PowerShell é recusado sempre.

## Permissões das instâncias

- Sem terminal para perguntar, o CLI **recusa** o que pediria confirmação. De fábrica, nenhum deles deixaria uma
  instância editar um arquivo: `claude -p` começa no modo Manual e `codex exec`, só com leitura.
- `AppConfig.permissions` (Settings) decide o que elas fazem sem perguntar; `permission_args` dá os argumentos:

| Valor | Claude Code | Codex | Gemini |
|---|---|---|---|
| `auto` (padrão) | `--permission-mode auto`: um classificador revisa cada ação | como `edits` | como `edits` |
| `edits` | `--permission-mode acceptEdits` | `--sandbox workspace-write` | `--approval-mode auto_edit` |
| `agent` | nada: vale o que está configurado no CLI | nada | nada |

- Em `auto`, se o usuário já escolheu um `permissions.defaultMode` no Claude Code, vale o dele.
- O Orquestrador nunca recebe esses argumentos: ele só lê e roda os comandos `fnk-swarm`. Trocar a opção vale a
  partir da próxima mensagem de cada instância, na mesma conversa. O modo de permissão não mexe no cache.
- O que foi recusado (`permission_denials` do evento `result`, só daquela vez) aparece no painel da instância e em
  `result`/`wait`. Uma ação barrada pelo classificador do modo `auto` nunca foi vista aqui: não sei se entra na lista.
- Codex e Gemini: conferido só na documentação deles. OpenCode e Aider não recebem nada.

## Retorno das instâncias

- O app publica cada instância em `<user_data_dir>/results/<app>/<número>.json` (`_publish`); `result`, `wait` e
  `cost` só leem. O estado tem de ser publicado **antes** da resposta ao pedido, ou o `wait` seguinte passa direto.
- O comando lê enquanto o app grava, e uma leitura errada faz o Orquestrador seguir sem o resultado. `core/results.py`
  cuida disso (cada caso tem um teste em `tests/test_results.py`):
  - No Windows, `Path.replace` não é atômico para quem lê: por um instante o arquivo não abre, ou só o `.tmp` dele está
    na pasta. A instância só não existe se faltarem os dois.
  - No Windows, um arquivo aberto não pode ser trocado nem apagado. O que for recusado é refeito por uma thread, com o
    estado mais novo e sem travar a tela; a resposta ao pedido espera o estado que veio antes dela.
  - Ao fechar, `<app>.closed` aparece ao lado da pasta antes de o primeiro arquivo sumir. Leia primeiro e confira
    `is_open` depois, nunca ao contrário.
- A pasta de um app que caiu some quando outro abre, depois de 24 h. Um app aberto e parado renova a data da dele a
  cada 15 s (`keep_open`), ou perderia os comandos e o arquivo do `--settings`.
- `result` e `wait` mostram também pasta, branch e arquivos ainda não trazidos (`worktree.changes`), calculados pelo
  comando na hora. Sem isso, o Orquestrador gastava comandos procurando o worktree.
- `wait --any` volta quando a primeira terminar; sem números, olha só as que estão trabalhando.
- `wait` sem números mostra a resposta de quem estava trabalhando ou terminou no último minuto. As outras já foram
  lidas: ganham só a linha de estado.
- `fnk-swarm merge N...` roda no processo do comando, não no app, uma instância por vez: a que der conflito não muda
  nada nem impede as outras. Fotografa a pasta da instância com um índice
  temporário (commits, alterações e arquivos novos; ignorados não), gera um patch e o aplica com `git apply`, que é
  tudo ou nada. Nunca faz commit. `refs/fnk-swarm/merged/<slug>` guarda o que já veio: o próximo traz só o resto.
  Depois do merge, a pasta ainda tem alterações, então `delete` a mantém.

## Custo, contexto comum e limite de uso

- **Semente** (`share_context`, `core/shared.py`): as conversas do Claude começam com `--resume <semente>
  --fork-session`. O `total_cost_usd` de quem bifurca inclui o da semente: desconte. O `claudeMdExcludes` do worktree só
  vale para conversa bifurcada (`fork_options`). O cache é separado por modelo e por lista de ferramentas: cada
  combinação (`_context_args`) tem a sua semente. Ela começa junto com o worktree, para não atrasar a instância.
- Falha conhecida, sem causa identificada: às vezes (1 de 10 sementes no Opus) a bifurcação não lê o cache e paga o
  contexto de novo. Números em `docs/plans/custo-swarm.md`.
- **Contexto leve** (`light_context`, padrão; `light_args`): a instância do Claude começa só com shell, leitura, edição,
  busca e web, mais as instruções do projeto; sem MCP, skills nem subagentes. São 13 mil tokens em vez de 29 mil. Os
  comandos `/` continuam funcionando. O Orquestrador (`light_orchestrator_args`) fica só com shell e leitura, sem o
  CLAUDE.md: recebe `project_brief` e não usa semente, porque o contexto dele é outro e pequeno.
- No Windows o Claude Code tem duas ferramentas de shell, e as duas juntas custam 4 mil tokens a mais: o contexto leve
  leva só o Bash (do Git for Windows) ou, sem ele, o PowerShell (`_shell_tool`). Sem Bash, o Orquestrador não consegue
  usar `--prompt -`.
- **Perfil** (`new --model`, `--full`, `--mcp`): só em CLIs com `model_args` / `no_mcp_args`; nos outros o pedido é
  recusado. `--full` carrega tudo; `--mcp nomes`, tudo menos os outros servidores. `Session.light` é fixo: trocar a
  lista de ferramentas no meio da conversa perde o cache dela.
- **Limite de uso** (`core/limits.py`): a sessão fica `PAUSED`, guarda a fila e retoma a mesma conversa quando libera
  ou com `resume`. `new` com o nome de uma instância pausada é recusado.

## Ponytail

`ponytail_agents`: agentes cujas **instâncias** (nunca o Orquestrador) recebem `<ponytail_rules>` com o texto de
`core/ponytail.py`, pela mesma entrega das outras regras: uma vez por conversa no Claude, em toda tarefa nos demais.
Quem já tem o plugin do Ponytail no Claude Code recebe a regra por lá: marcar `claude` aqui a duplica.

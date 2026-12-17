# Foco, atalhos e autocomplete

## Foco: INSERT × NORMAL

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

## Autocomplete (`/` e `@`)

- `widgets/suggestions.py` liga o núcleo ao `PromptArea` da aba Terminal (via `key_hook`); o disco é lido
  numa thread a cada abertura do menu. Setas navegam, `Tab`/`Enter` completam, `Esc` fecha só o menu; `Enter`
  com o item já escrito por inteiro envia. Com o menu aberto, `Tab` não troca de aba (`check_action`).
- `LOCAL_COMMANDS` (`/new [nome]`, `/delete N…`, `/diff`, `/help`) são executados pelo app
  (`_on_local_command`), nunca enviados ao agente. Comando novo: entra nos dois lugares e em `slash.<nome>`.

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

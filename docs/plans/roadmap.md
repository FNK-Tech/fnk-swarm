# Roadmap FNK Swarm

## Fase 0: base (concluída)
- [x] pyproject com uv (textual, httpx, python-dotenv; dev: pytest, pytest-asyncio, textual-dev)
- [x] CLAUDE.md (arquitetura, identidade visual, segurança) + AGENTS.md symlink
- [x] .gitignore e .env.example
- [x] MVP da TUI: sidebar Agents/Chats com badges, abas de conversa, input, barra de status
- [x] MockProvider com streaming token a token, erro simulado (`/erro`) e cancelamento (`Esc`)
- [x] Testes com Textual pilot

## Fase 0.5: identidade FNK Tech e responsividade (concluída)
- [x] Paleta laranja/branco sobre preto em `styles/main.tcss` + `theme.py` (teste de paridade)
- [x] Empty state com lockup tipográfico FNK (branco + 3D laranja) + assinatura SWARM em 3 níveis
- [x] Chat: Markdown sem faixas de fundo, YOU em branco, cabeçalho da sessão com modelo (`m`) e INSERT/NORMAL
- [x] Abas estilo pasta (Preview / Chat, Diff, Terminal) com `Tab`
- [x] Sidebar INSTANCES/CHATS com ● RUNNING / ● READY / ○ IDLE
- [x] Atalhos de uma tecla (n, a, N, ?, q) + diálogos de ajuda e de prompt
- [x] Breakpoints -wide/-medium/-compact no `on_resize`, footer por breakpoint, badge ☰ ^B

## Fase 0.6: multiplataforma (concluída)
- [x] platformdirs em `core/paths.py` (dados, config, logs, db), só `pathlib.Path`
- [x] `encoding="utf-8"` explícito em arquivos, `.env` e subprocessos
- [x] `core/agents.py` com `shutil.which` + `asyncio.create_subprocess_exec` (sem tmux/POSIX)
- [x] `core/storage.py` (SQLite) com testes; ainda não plugado na UI
- [x] Paleta estrita de 7 cores com teste contra hex estranho; banner com o lockup ◆ FNK
- [x] CI em matriz ubuntu/windows/macos; `.gitattributes` com LF
- [x] Clone de trabalho no Windows

## Fase 0.7: agents-only, Settings, Orquestrador e 9 idiomas (concluída)
- [x] Remover chat via API (`core/providers.py`, seção CHATS, MockProvider)
- [x] Sidebar ORCHESTRATOR (topo) + INSTANCES; abas Terminal / Diff / Settings
- [x] Agentes CLI reais por tarefa (`claude -p` com --session-id/--resume, `opencode run`, `codex exec -`…), prompt pelo stdin
- [x] `core/i18n.py` com 9 idiomas, `cell_len` para largura visual, troca ao vivo com `l`
- [x] `config.json` (platformdirs) com presets de acento, agente padrão, modo e prompt do Orquestrador + sincronização
- [x] Aba Settings (Select, Switch, Input, TextArea, Button) com acento aplicado ao vivo
- [x] Orquestrador automático + `fnk-swarm spawn` via fila local
- [x] Testes: config, i18n (100 % das chaves), overflow em 9 idiomas × 4 tamanhos

## Fase 0.8: ergonomia, foco e cópia de prompts (concluída)
- [x] INSERT/NORMAL confiável: `Esc` sai do Input sem parar o agente; trocar de sessão não entra no Input; `i`/`Enter`
- [x] `Ctrl+N` global; `a` com modal de nome (próximo agent-N); `r` renomeia (não o Orquestrador)
- [x] Saída selecionável (Static em VerticalScroll), `y` copia a resposta, `[ Prompt N ]` + teclas 1–9
- [x] Prompt `guided` pede blocos ```text por instância (9 idiomas), com migração do padrão antigo
- [x] Remover o atalho `l` e o seletor de idioma do banner (idioma só em Settings)

## Fase 0.9: distribuição pública Source-Available (concluída)
- [x] `LICENSE` proprietário com cláusula de contribuição + `CONTRIBUTING.md`
- [x] hatchling com `styles/*.tcss` no wheel; `--version`/`--help`; `.env` do cwd + global
- [x] Zero-config (detecta claude/opencode/codex/gemini/aider) e aviso no banner sem agentes
- [x] `scripts/install.sh` e `scripts/install.ps1`; logo `assets/logo.svg` (selo FNK); README em pt + 8 idiomas
- [x] CI: `uv build` + `uv tool install` do wheel + `fnk-swarm --version` fora do repo

## Fase 0.9.1: logo nas sessões, deletar e criar com nome (concluída)
- [x] `SessionLogo` no topo da saída de toda sessão (antes do "pronto" e do prompt inicial)
- [x] `d` deleta o agente da sidebar com confirmação (encerra o processo; Orquestrador protegido)
- [x] `a` → `n`; `N` pede nome (opcional, fallback agent-N) + prompt, `Tab` entre os campos
- [ ] Quando o histórico SQLite/worktrees forem plugados, `remove_session` também limpa os dois
- [x] Aviso de atualização (`↑` no rodapé, commit instalado × `git ls-remote`) + `fnk-swarm update`

## Fase 0.9.2: Orquestrador à espera do usuário (concluída)
- [x] Nenhum agente roda ao abrir; `orchestrator_prompt` vira regra enviada junto com o pedido
- [x] Novos padrões guided/autonomous nos 9 idiomas + migração dos antigos (`core/legacy_prompts.py`)
- [x] Stdin sempre fechado (Aider não trava pedindo confirmação)
- [ ] Impedir de fato o Orquestrador de editar arquivos (hoje é só a regra em texto)

## Fase 0.9.3: economia de tokens (concluída)
- [x] Regra curta de economia enviada com o prompt, por agente (Settings, `token_saver_agents`), nos 9 idiomas
- [ ] Medir se a regra reduz tokens em cada CLI (nada foi medido)

## Fase 0.9.4: worktrees, sessão contínua e envio automático (branch `integracao/seis-tarefas`)
- [x] Instância em git worktree próprio por padrão, com opção pela pasta atual
- [x] Claude num processo só por sessão, com ferramentas e arquivos em tempo real
- [x] Instâncias numeradas + `fnk-swarm new` / `delete`; fila separada por app aberto
- [x] Guiado com envio automático às instâncias (Settings, desligado por padrão)
- [x] Campo de tarefa de várias linhas: colar texto longo sem perder nada
- [ ] Listar e limpar worktrees antigos
- [x] Devolver ao Orquestrador o resultado das instâncias (`fnk-swarm wait` e `result`)
- [ ] `Esc` também parar uma vez que o Claude iniciou sozinho
- [ ] Testar de verdade em Windows e macOS, e com OpenCode/Codex/Gemini/Aider

## Fase 0.9.5: `/`, `@` e barra de status
- [x] Núcleo: descoberta de skills/comandos e de arquivos (branch `feat/autocomplete-nucleo`, sem tela)
- [x] Menu `/` e `@` no campo de tarefa, com `/new`, `/delete`, `/diff` e `/help` executados pelo app
- [x] Cor da resposta do agente configurável (`response_color`)
- [ ] `/clear` abre conversa nova; menu também no modal `N`
- [ ] Barra de status acima do campo (modelo, tokens, custo, turnos, tempo)
- [ ] Confirmar se `opencode run` executa `/skill` recebida pelo stdin

## Fase 0.9.6: segundo plano (Linux, WSL, macOS)
- [x] Processo de fundo por pasta; fechar a tela desconecta e reabrir reconecta, com o histórico
- [x] `fnk-swarm stop`; `fnk-swarm delete` de um terminal avulso; `Ctrl+W` confirma
- [ ] Windows nativo (hoje fechar o app ainda encerra os agentes)
- [ ] Guardar as sessões em disco para sobreviver a reinício da máquina

## Fase 0.9.7: mais leve, mais rápido e pronto para o público
- [x] Comandos `fnk-swarm` sem carregar o Textual (de 3,5 s para 0,5 s no Windows)
- [x] Contexto leve para o Claude, com `--full` e `--mcp` por instância; medição em `docs/plans/custo-swarm.md`
- [x] Permissões das instâncias nas Settings, e aviso do que foi recusado
- [x] `SECURITY.md`, `CHANGELOG.md`, modelos de issue e PR, `release.yml` e captura de tela nos 9 READMEs
- [x] Repositório público (desde 11/12/2026): os instaladores e o `uv tool install git+https` dependem disso
- [x] Um app aberto e parado há mais de 24 h não perde mais a pasta de resultados quando outro abre
- [ ] No GitHub: relato privado de falhas (o `SECURITY.md` aponta para ele), descrição do repositório e proteção do `main`
- [ ] Lançar a v0.1.0 (passos em `docs/dev/distribuicao.md`)
- [ ] Ver o classificador do modo `auto` recusar uma ação, e conferir se ela aparece no painel e no `result`
- [ ] Testar as permissões com Codex e Gemini de verdade (hoje só seguem a documentação)

## Fase 1: agentes mais ricos (antigo "providers reais")
- [ ] Continuidade de sessão para OpenCode/Codex (hoje só o Claude continua o contexto)
- [x] Escolher o agente por instância na UI (seletor nos modais `n`/`N`; o padrão das Settings também troca o do Orquestrador)
- [ ] Aba Diff real (`git diff` do diretório do agente / worktree por instância)
- [ ] Botão "criar instância com este prompt" ao lado de cada `[ Prompt N ]`
- [x] Stream JSON (`--output-format stream-json`) para mostrar ferramentas usadas pelo agente

## Fase 2: persistência
- [ ] Plugar `core/storage.py` no app: gravar mensagens ao enviar/terminar o stream
- [ ] Restaurar sessões ao abrir; renomear e apagar chats

## Fase 3: agentes de terminal
- [ ] Plugar `core/agents.py` na UI: streaming de stdout no painel Terminal
- [ ] Status real dos agentes (OFF quando o binário não existe, LIVE quando rodando)
- [ ] Enviar a mesma tarefa para vários agentes e comparar respostas

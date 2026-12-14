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
- [x] Clone de trabalho no Windows (`C:\Users\Erick\Desktop\repositorios\fnk-tech\fnk-swarm`)

## Fase 0.7: agents-only, Settings, Orquestrador e 9 idiomas (concluída)
- [x] Remover chat via API (`core/providers.py`, seção CHATS, MockProvider)
- [x] Sidebar ORCHESTRATOR (topo) + INSTANCES; abas Terminal / Diff / Settings
- [x] Agentes CLI reais por tarefa (`claude -p` com --session-id/--resume, `opencode run`, `codex exec -`…), prompt pelo stdin
- [x] `core/i18n.py` com 9 idiomas, `cell_len` para largura visual, troca ao vivo com `l`
- [x] `config.json` (platformdirs) com presets de acento, agente padrão, modo e prompt do Orquestrador + sincronização
- [x] Aba Settings (Select, Switch, Input, TextArea, Button) com acento aplicado ao vivo
- [x] Orquestrador automático + `fnk-swarm spawn` via fila local
- [x] Testes: config, i18n (100 % das chaves), overflow em 9 idiomas × 4 tamanhos

## Fase 1: agentes mais ricos (antigo "providers reais")
- [ ] Continuidade de sessão para OpenCode/Codex (hoje só o Claude continua o contexto)
- [ ] Escolher o agente por instância na UI (hoje: padrão das Settings ou `spawn --agent`)
- [ ] Aba Diff real (`git diff` do diretório do agente / worktree por instância)
- [ ] Stream JSON (`--output-format stream-json`) para mostrar ferramentas usadas pelo agente

## Fase 2: persistência
- [ ] Plugar `core/storage.py` no app: gravar mensagens ao enviar/terminar o stream
- [ ] Restaurar sessões ao abrir; renomear e apagar chats

## Fase 3: agentes de terminal
- [ ] Plugar `core/agents.py` na UI: streaming de stdout no painel Terminal
- [ ] Status real dos agentes (OFF quando o binário não existe, LIVE quando rodando)
- [ ] Enviar a mesma tarefa para vários agentes e comparar respostas

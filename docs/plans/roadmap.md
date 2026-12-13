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

## Fase 1: providers reais
- [ ] Provider HTTP com httpx (streaming SSE) atrás do mesmo `Provider.stream()`
- [ ] Escolha de provider/modelo por sessão (não só global)
- [ ] Tratamento de rate limit / timeout como `ProviderError` com mensagem amigável

## Fase 2: persistência
- [ ] Plugar `core/storage.py` no app: gravar mensagens ao enviar/terminar o stream
- [ ] Restaurar sessões ao abrir; renomear e apagar chats

## Fase 3: agentes de terminal
- [ ] Plugar `core/agents.py` na UI: streaming de stdout no painel Terminal
- [ ] Status real dos agentes (OFF quando o binário não existe, LIVE quando rodando)
- [ ] Enviar a mesma tarefa para vários agentes e comparar respostas

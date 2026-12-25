# Distribuição (Source-Available)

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
- Execução global: `cli.main()` usa `Path.cwd()` como pasta dos agentes e carrega `<cwd>/.env` e depois
  `<user_config_dir>/.env` (nenhum sobrescreve o que já está no ambiente).
- **Zero-config**: sem `config.json`, `first_available_agent()` (`claude` → `opencode` → `codex`
  → `gemini` → `aider`)
  vira o `default_agent` e a config é gravada. Sem nenhum agente no PATH, o Orquestrador não sobe
  e o banner mostra `banner.no_agents` (como instalar); nada é gravado, para detectar de novo.
- **Aviso de atualização** (`core/update.py`): só em instalação `git+...` (o `direct_url.json` do
  uv guarda o commit). `cli.open_tui()` liga `check_updates=True`; o app roda `git ls-remote` numa thread
  (sem prompt de senha, timeout 8 s, cache de 1 dia em `update-check.json`) e, se o commit difere,
  mostra `↑ <footer.update>` no rodapé + notificação. Falha = silêncio. Testes nunca vão à rede.
- **`fnk-swarm update` no Windows**: quem roda o comando é o Python do ambiente que o uv vai apagar, e o
  Windows não apaga nem sobrescreve `.exe` em uso (a instalação ficava sem os pacotes).
  `update.executables_aside` renomeia os `.exe` do ambiente e o do PATH (`*.exe.fnk-swarm-old-*`) antes de
  chamar o uv, devolve os que ele não recriar e apaga as sobras na atualização seguinte.
- CI: além do pytest, `uv build`, `uv tool install dist/*.whl` e `fnk-swarm --version` numa pasta
  vazia fora do repo, conferindo que o `main.tcss` foi no wheel (Ubuntu, Windows e macOS).
- README em **português** no `README.md` (principal, também é o `readme` do pacote) e nos outros
  8 idiomas da ferramenta em `README.<idioma>.md` (`en`, `es`, `fr`, `de`, `ru`, `zh`, `ja`, `ko`),
  todos com a linha `🌐` de troca de idioma. Mudou um, mude os 9: o teste exige as mesmas seções,
  blocos de código e linhas da tabela de atalhos. Padrão FNK Tech: bloco centralizado, logo
  `assets/logo.svg`, badges em `0C0E12`. A logo é própria do FNK Swarm: uma
  colmeia com seis células `#0C0E12` (os agentes) em volta de uma `#EA580C` com `>` (o Orquestrador), sobre cartão
  creme `#F5F2EB`. São as cores do avatar da FNK Tech, não as da paleta do app. Só formas, sem `<text>`.

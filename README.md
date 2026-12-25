<div align="center">

<a href="https://fnktech.com.br">
  <img src="assets/logo.svg" alt="Logo do FNK Swarm: colmeia com seis células pretas, os agentes, em volta de uma célula laranja com um prompt de terminal, o Orquestrador" width="160" height="160">
</a>

# FNK Swarm

**Um orquestrador. Vários agentes. Um terminal.**

Interface de terminal para rodar e orquestrar agentes de IA de programação (Claude Code, OpenCode,
Codex, Gemini, Aider) em paralelo, direto na pasta do seu projeto.<br>
Feito pela [FNK Tech](https://fnktech.com.br) · *do on-premises até a nuvem.*

![Python 3.12+](https://img.shields.io/badge/Python-3.12+-0C0E12?logo=python&logoColor=FFD43B)
![Linux | Windows | macOS](https://img.shields.io/badge/Linux_|_Windows_|_macOS-0C0E12?logo=gnometerminal&logoColor=FF9900)
![9 idiomas](https://img.shields.io/badge/9_idiomas-PT_·_EN_·_ES_·_FR_·_DE_·_RU_·_中文_·_日本語_·_한국어-0C0E12)
![Textual](https://img.shields.io/badge/Textual-TUI-0C0E12)
![Source-Available](https://img.shields.io/badge/licença-Source--Available-C2410C)

🌐 **Português** · [English](README.en.md) · [Español](README.es.md) · [Français](README.fr.md) · [Deutsch](README.de.md) · [Русский](README.ru.md) · [中文](README.zh.md) · [日本語](README.ja.md) · [한국어](README.ko.md)

<img src="assets/screenshot.png" alt="FNK Swarm num terminal: o Orquestrador dividiu o trabalho entre duas instâncias, e uma terceira ainda está rodando" width="900">

</div>

---

## Por que o FNK Swarm

- **Orquestrador + instâncias.** Um Orquestrador fixado no topo da sidebar planeja o trabalho.
  As instâncias executam cada tarefa em paralelo, cada uma com seu próprio agente e sua própria
  conversa.
- **Dois modos de Orquestrador:**
  - **Guiado (Guided):** para cada tarefa, ele sugere um nome de instância e um prompt pronto. Cada
    prompt vira um botão `[ Prompt N ]`, que você copia com um clique ou uma tecla.
  - **Autônomo (Autonomous):** ele mesmo cria e apaga instâncias com `fnk-swarm new` e
    `fnk-swarm delete`; no Claude Code, só os comandos do FNK Swarm são liberados para ele.
- **Sem `tmux` e sem PTY.** Cada tarefa roda o CLI do agente em modo não interativo, com o prompt
  enviado pelo stdin. Funciona igual no Windows Terminal, iTerm2, kitty, WezTerm ou em qualquer
  terminal Linux. O Claude Code mantém o contexto entre tarefas (`--session-id` / `--resume`).
- **Interface Dark Tech responsiva.** Acento laranja sobre preto, com três breakpoints, de 44
  colunas até monitores ultrawide. A saída dos agentes é selecionável com o mouse, com atalhos para
  copiar respostas e prompts.
- **9 idiomas.** Português, English, Español, Français, Deutsch, Русский, 中文, 日本語 e 한국어, com
  layout correto para caracteres CJK de largura dupla.
- **Zero configuração.** Na primeira execução, ele detecta qual CLI de agente está instalado
  (`claude`, `opencode`, `codex`, `gemini`, `aider`) e passa a usá-lo. As chaves de API ficam no seu ambiente ou no
  `.env`, e o FNK Swarm nunca as grava em disco.

## Requisitos

- Pelo menos um CLI de agente no seu `PATH`:
  - [Claude Code](https://docs.claude.com/en/docs/claude-code), atualizado (`claude update`)
  - [OpenCode](https://opencode.ai)
  - [Codex](https://github.com/openai/codex)
  - Gemini CLI ou Aider
- [uv](https://docs.astral.sh/uv/). Os instaladores abaixo cuidam dele, e ele instala o Python
  3.12+ sozinho.
- [Git](https://git-scm.com/downloads), usado na instalação e nos worktrees. No Windows, o Claude Code usa
  também o Bash que vem no Git for Windows.
- No Windows, use o [Windows Terminal](https://aka.ms/terminal). O console antigo desenha mal
  blocos e caracteres CJK.

## Instalação

### Opção 1: Instalação rápida (comando de uma linha)

**Linux / macOS** (instala o uv se precisar e depois o FNK Swarm):

```bash
curl -LsSf https://raw.githubusercontent.com/FNK-Tech/fnk-swarm/main/scripts/install.sh | sh
```

**Windows (PowerShell)**:

```powershell
powershell -ExecutionPolicy ByPass -c "irm https://raw.githubusercontent.com/FNK-Tech/fnk-swarm/main/scripts/install.ps1 | iex"
```

Já tem o uv ou o pipx?

```bash
uv tool install git+https://github.com/FNK-Tech/fnk-swarm.git
# ou
pipx install git+https://github.com/FNK-Tech/fnk-swarm.git
```

Para atualizar, rode o mesmo comando (`uv tool install --force ...` ou `pipx upgrade fnk-swarm`).

### Opção 2: Clonar o repositório

```bash
git clone https://github.com/FNK-Tech/fnk-swarm.git
cd fnk-swarm
uv tool install .              # comando global `fnk-swarm` a partir deste clone
# ou, enquanto você mexe no código:
uv tool install --editable .   # mudanças no código valem sem reinstalar
```

Confira a instalação de qualquer pasta:

```bash
fnk-swarm --version
```

> Se o comando não for encontrado, abra um terminal novo: a instalação do uv pode ter acabado de
> atualizar o seu `PATH`. Você também pode rodar `uv tool update-shell`.

**Atualizações:** instalado pelo script ou por `git+https`, o FNK Swarm confere uma vez por dia se o repositório tem commit novo e mostra `↑ atualizar` no rodapé. Rode `fnk-swarm update` e depois `fnk-swarm stop` nas pastas abertas, para trocar de versão (isso encerra os agentes delas). Desligue em Configurações.

## Uso e atalhos de teclado

Abra um terminal **no projeto em que os agentes devem trabalhar** e rode:

```bash
cd ~/projetos/meu-app
fnk-swarm
```

O Orquestrador roda nessa pasta. Num repositório git, cada instância trabalha por padrão num worktree
próprio, com uma branch `fnk/<nome>`; ao criar, dá para escolher a pasta atual. Alterações não
commitadas e arquivos ignorados (como `.env`) não vão para o worktree.

As variáveis de ambiente vêm primeiro do
`./.env` e depois do `.env` global, na pasta de configuração do FNK Swarm. O que já estiver
exportado no seu shell sempre vence.

Para enfileirar uma instância a partir de um script ou do Orquestrador:

```bash
fnk-swarm new --name auth-api --prompt "Implemente o login com JWT em src/auth" [--agent claude] [--model haiku] [--full] [--main]
fnk-swarm send 2 --prompt "..."
fnk-swarm wait 2 [--any]
fnk-swarm result 2 [--full]
fnk-swarm merge 2 [3 ...]
fnk-swarm cost
fnk-swarm resume 2
fnk-swarm delete 2
fnk-swarm list
fnk-swarm stop [--all]
```

O Orquestrador usa os mesmos comandos: `new` responde com o número da instância, `send` manda outra
tarefa a ela, `wait` espera terminar e traz o resultado, `result` mostra a última resposta e `cost` soma
tokens e custo por sessão (hoje só o Claude Code informa). `--model haiku` barateia tarefas
simples. Se o limite de uso acabar, a instância do Claude fica pausada e retoma a mesma conversa quando
ele liberar, ou com `resume`.

`wait` e `result` mostram também a pasta, a branch e os arquivos alterados; `wait --any` volta assim que uma
instância termina. `merge` traz as mudanças de uma instância para a sua pasta, sem commit; se houver conflito,
nada muda. Para apagar depois o worktree, use o git: o `delete` mantém pastas com alterações.

**Contexto leve.** As sessões do Claude Code começam só com arquivos, shell, web e as instruções do projeto, para
gastar menos tokens. Se a tarefa precisar de skills, subagentes ou servidores MCP, escolha o contexto completo ao
criar a instância ou use `--full`. O padrão muda em Configurações.

As instâncias são numeradas na sidebar, e você pode citar o número nos pedidos. `delete` vale
para o app da pasta em que é rodado, e mantém o worktree que tiver trabalho pendente.
No modo Guiado, a opção de envio automático em Configurações faz o Orquestrador mandar as mensagens
às instâncias sozinho, com o texto completo na tela. Os passos do Claude Code (ferramentas e arquivos)
aparecem ao vivo.

**O que as instâncias podem fazer.** Elas trabalham sem um terminal para perguntar, então o CLI recusa o que pediria
confirmação. Por padrão, o Claude Code roda no modo automático dele, em que um classificador revisa cada ação (ou no
modo que você já escolheu nele), e o Codex e o Gemini podem editar arquivos na pasta da instância. Em Configurações dá
para limitar a edições de arquivos ou deixar só o que o próprio agente permite. O que for recusado aparece na tela.
Nenhum agente é iniciado com a opção que pula todas as confirmações.

**Segundo plano (Linux, WSL e macOS).** `q`, `Ctrl+C` ou fechar a janela só desconecta o terminal: o
Orquestrador e as instâncias continuam trabalhando. Rode `fnk-swarm` na mesma pasta para voltar, com o
histórico e o que foi feito enquanto estava fechado. Uma instância só termina com `d` ou `delete`;
`fnk-swarm stop` encerra tudo na pasta; `fnk-swarm stop --all`, em todas as pastas, de qualquer lugar. Reiniciar o computador também encerra. No Windows nativo, fechar
o app ainda encerra os agentes. O WSL desliga a distro ociosa pouco depois de a última janela fechar: para
evitar, ponha `instanceIdleTimeout=-1` em `[general]` e `vmIdleTimeout=-1` em `[wsl2]` no
`%UserProfile%\.wslconfig` e rode `wsl --shutdown` uma vez.

O badge no cabeçalho mostra o modo do teclado:

- **INSERT:** você está digitando uma tarefa.
- **NORMAL:** os atalhos de uma tecla funcionam.

| Tecla | Ação |
|---|---|
| `n` | Nova instância: pede o nome, já preenchido com o próximo `instance N`, e o agente (`Tab` troca o CLI) |
| `Ctrl+N` | Nova instância de qualquer lugar, até enquanto você digita |
| `N` | Nova instância com nome (opcional), prompt e agente |
| `i` / `Enter` | Começar a digitar uma tarefa (INSERT); `Enter` envia e `Ctrl+J` quebra a linha; `/` sugere comandos e `@` arquivos (setas, `Tab` ou `Enter`) |
| `r` | Renomear a instância ativa (o agente mantém o contexto) |
| `d` | Deletar o agente selecionado (pede confirmação; o Orquestrador fica) |
| `y` | Copiar a última resposta inteira |
| `1`–`9` | Copiar o `[ Prompt N ]` da última resposta |
| `Tab` | Trocar de aba: Terminal → Diff → Configurações |
| `Esc` | Sair do campo de texto → parar o agente em execução → voltar para a sidebar |
| `Ctrl+PgDn` / `Ctrl+PgUp` (`Alt+↓` / `Alt+↑`) | Próxima / sessão anterior |
| `Ctrl+B` | Mostrar ou esconder a sidebar |
| `Ctrl+W` | `d` na sessão ativa: apagar a instância, com confirmação |
| `,` | Configurações: idioma, cor de acento, cor das respostas, agente padrão, permissões das instâncias, economia de tokens e Ponytail (menos código) por agente, modo e prompt do Orquestrador (`Ctrl+S` salva) |
| `?` | Ajuda |
| `q` / `Ctrl+Q` | Fechar a tela; os agentes continuam em segundo plano |

A cópia usa o protocolo de área de transferência do terminal (OSC 52). Windows Terminal, iTerm2,
kitty, WezTerm e a maioria dos terminais modernos têm suporte. No tmux, ative
`set -g set-clipboard on`.

## Onde ficam seus dados

| O quê | Linux | macOS | Windows |
|---|---|---|---|
| Configurações (`config.json`, `.env` global) | `~/.config/fnk-swarm` | `~/Library/Application Support/fnk-swarm` | `%LOCALAPPDATA%\fnk-swarm` |
| Dados (fila de spawn, histórico) | `~/.local/share/fnk-swarm` | `~/Library/Application Support/fnk-swarm` | `%LOCALAPPDATA%\fnk-swarm` |

Dá para trocar os dois com `FNK_SWARM_CONFIG_DIR` e `FNK_SWARM_DATA_DIR`.

O FNK Swarm não coleta nem envia dados de uso. A única conexão que ele abre é a consulta diária ao repositório, para
avisar de versão nova; cada agente segue a política do próprio fornecedor.

## Contribuindo

Issues, forks e Pull Requests são bem-vindos. Leia o [`CONTRIBUTING.md`](CONTRIBUTING.md) para
preparar o projeto, rodar `uv run pytest` e abrir um PR.

Forks servem para contribuir de volta com o `FNK-Tech/fnk-swarm`, não para redistribuição. Ao enviar
um Pull Request, issue ou patch, você concorda com os termos de contribuição do
[`LICENSE`](LICENSE) (§3).

## Documentação e suporte

O FNK Swarm é desenvolvido e mantido pela **[FNK Tech](https://fnktech.com.br)**: desenvolvimento
web, nuvem AWS e infraestrutura de redes.

Um portal dedicado de documentação e suporte oficial do FNK Swarm está **em construção**. Até lá:

- use as [Issues do GitHub](https://github.com/FNK-Tech/fnk-swarm/issues) para bugs e ideias;
- fale com a FNK Tech em [fnktech.com.br](https://fnktech.com.br).

## Copyright e licença

Copyright © 2026 **FNK Tech (Erick da Cruz Fanka)**. Todos os direitos reservados.

O FNK Swarm é **source-available** (código disponível), não é open source:

- **Você pode** ler o código, clonar, fazer fork no GitHub e usar e modificar para uso pessoal ou
  interno próprio.
- **Você pode** enviar Pull Requests para o repositório oficial.
- **Você não pode** redistribuir, sublicenciar, revender, hospedar como serviço comercial nem
  publicar versões renomeadas ou derivadas.

Os termos completos estão no [`LICENSE`](LICENSE) (em inglês).

O FNK Swarm é um projeto independente, sem vínculo com a Anthropic, a OpenAI, o Google nem os outros autores dos agentes
citados; as marcas são dos respectivos donos. Cada agente é instalado e cobrado à parte, nos termos dele.

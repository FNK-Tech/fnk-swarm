# Plano: reduzir o custo do swarm (branch `perf/custo-swarm`)

Um commit por item, sem push. Medições em `~/.cache/fnk-swarm-bench/` (fora do repo).
Código da linha de base: worktree solto de `main` em `~/.cache/fnk-swarm-bench/code-base`.

## Fase 0: medição
- [x] `scripts/bench.py` (swarm × Claude sozinho, tarefas `small` e `medium`)
- [x] Linha de base 3x por cenário

## Fase 1: investigações
- [x] A. Cache entre sessões. Corpo das requisições capturado e comparado: o `CLAUDE.md` vai com o caminho
  absoluto do worktree, a branch entra no git status e o pedido do usuário vem **antes** de ambiente, skills e
  MCP, sem ponto de cache no meio. Na mesma pasta, com pedidos diferentes, a 2ª sessão também regrava tudo
  (33.557 criados, 11.421 lidos); só um pedido idêntico lê tudo (0 criados, 44.978 lidos). Mesmo cwd não resolve.
  Solução: bifurcar uma sessão-semente (`--resume <semente> --fork-session`): 15.478 criados; sem repetir o
  `CLAUDE.md` do worktree (`claudeMdExcludes`), 963 criados e 44.987 lidos. O agente sabe a pasta certa.
- [x] B. Bloco tardio de MCP: não invalida o cache, só acrescenta 4 a 6 mil tokens na 2ª chamada. Esperar os
  MCPs na semente não compensa: poupa ~2 mil por fork e deixa 4 mil a mais em toda chamada.
- [x] C. As 81 chamadas do Orquestrador num projeto de verdade ($4,99): responder ao usuário 21 ($0,91), ler resultado ou
  estado das instâncias 16 ($0,64), trabalho próprio e verificação 12 ($0,99), criar ou apagar 12 ($0,99),
  investigar antes de dividir 6 ($0,58), recuperar do limite ou queda 5 ($0,46), mandar mensagem 5 ($0,24),
  esperar 4 ($0,17). Itens 1 e 2 atacam 20 chamadas e $0,81 (16%).
- [x] D. Skills: ~10 mil tokens com 98 delas, mais da metade nas que o usuário instalou. As 13 instâncias usaram 5
  pela ferramenta e um só servidor MCP (97 chamadas). `--disable-slash-commands` desliga todas; `skillOverrides` em `--settings`, uma a uma.

## Fase 2: implementação
- [x] 1. Retorno das instâncias (`fnk-swarm result`)
- [x] 2. `fnk-swarm wait`
- [x] 3. Não dividir tarefa pequena; `fnk-swarm send`
- [x] 4. Pausa e retomada no limite de uso
- [x] 5. Correções de cache
- [x] 6. Orquestrador enxuto (opção)
- [x] 7. Perfis por instância
- [x] 8. Custo visível (`fnk-swarm cost`)
- [x] 9. Modelo por instância

## Fase 3
- [x] CLAUDE.md enxuto, aprovado e aplicado; os detalhes foram para `docs/dev/`

## Entrega
- [x] Benchmark final 3x por cenário, limpeza e relatório (Claude sozinho: 3x antes e 1x depois, o código não o afeta)

## Relatório (16/12/2026)
Custo médio por rodada informado pelo CLI, com a faixa entre parênteses. Na tarefa `medium`, todas as partes
passaram na verificação em todas as rodadas válidas.

| Cenário | n | small | medium |
|---|---|---|---|
| Claude sozinho (antes) | 3 | $0,43 (0,43–0,44) | $0,59 (0,59–0,60) |
| Swarm antes | 3 | $1,09 (1,08–1,10) | $1,79 (1,70–1,85) |
| Swarm depois | 3 | $0,46 (0,46–0,46) | $0,88 (0,68–1,24) |
| Swarm depois, Orquestrador enxuto | 3 | $0,16 (0,14–0,21) | $0,84 (0,73–0,97) |
| Swarm depois, instâncias em Haiku | 1 | - | $0,53 |

- Contra o swarm de antes: -58% na `small`, -51% na `medium`. Contra o Claude sozinho: +6% e +49%.
- Parte do ganho vem de dividir menos: nas rodadas de depois, o Orquestrador fez a `small` sozinho e usou uma
  instância só na `medium` (antes, duas e três). Não foi medido o custo com várias instâncias em paralelo.
- O enxuto só compensa quando o Orquestrador resolve sozinho; na `medium` a diferença está dentro da variação.
- A rodada de $1,24: Orquestrador e instância bifurcaram a semente, mas a 1ª chamada leu só 9 a 12 mil tokens do
  cache (normal: ~44 mil) e regravou ~36 mil. Aconteceu com 1 de 10 sementes; **causa não identificada**.
- Haiku tem uma rodada só: indício, não conclusão.

## Relatório (25/12/2026): contexto leve por padrão
Claude Code 2.1.358 no WSL, mesmas tarefas e mesmo commit. Em todas as rodadas, todas as partes passaram na verificação.

| Cenário | small | medium |
|---|---|---|
| Claude sozinho | $0,43 (16/12) | $0,66 (n=1) |
| Swarm antes (`main` de 24/12) | $0,46 (16/12) | $0,70 (0,69–0,71, n=2) |
| Swarm com o contexto leve | $0,14 (0,136–0,136, n=2) | $0,63 (0,62–0,64, n=3) |

- `small`: -70%. O Orquestrador leve começa com 9,5 mil tokens em vez de 46 mil e resolve sozinho, sem semente.
- `medium`: só -9%. A semente caiu de $0,28 para $0,16, mas o grosso é o trabalho da instância ($0,32–0,35: 25 mil tokens
  de arquivos lidos e 4 a 5 mil escritos), que o contexto leve não muda.
- O contexto inicial depende da máquina: aqui, de 44,5 para 25,4 mil tokens (o `CLAUDE.md` daquele commit é grande); num
  Windows com muitas skills e servidores MCP, de 29,1 para 13,1 mil.
- Numa das três `medium`, o Orquestrador releu o código e repetiu os testes da instância (+$0,04 e 9 s). A regra do `wait`
  passou a dizer para confiar no relato; nas duas seguintes não aconteceu.
- Tempo da `medium`: 74 e 79 s, contra 81 e 85 s. A terceira levou 123 s porque a instância rodou um arquivo de testes a mais.
- **Duração do cache, estudada e não adotada.** Na assinatura, o Claude Code grava o cache da conversa principal por 1 hora
  (2x o preço da entrada) e o dos subagentes por 5 minutos (1,25x). Com `CLAUDE_CODE_PROMPT_CACHE_TTL=5m` nas instâncias, a
  `medium` custaria uns $0,13 a menos, mas uma mensagem à instância depois de 5 minutos regravaria a conversa inteira
  (~$0,27). Só compensa se menos da metade delas receber mensagens tardias. É conta, não medição.

## Próximos passos
- [ ] Descobrir por que a bifurcação às vezes não lê o cache da semente. Tentado com Haiku (15 sementes, 30
  bifurcações): nele toda bifurcação perde parte do cache, mesmo com ferramentas e MCP iguais, então não serve de
  modelo para o Opus. Repetir no Opus custa ~$0,30 por semente
- [x] `result`/`wait` informarem pasta, branch e arquivos alterados (o Orquestrador gasta comandos procurando)
- [x] Trocar o `CLAUDE.md` pela proposta, com os detalhes em `docs/dev/`
- [x] `fnk-swarm merge N` e `wait --any`
- [x] Ponytail opcional por agente nas Settings

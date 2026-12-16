# Plano: reduzir o custo do swarm (branch `perf/custo-swarm`)

Um commit por item, sem push. Medições em `~/.cache/fnk-swarm-bench/` (fora do repo).
Código da linha de base: worktree solto de `main` em `~/.cache/fnk-swarm-bench/code-base`.

## Fase 0: medição
- [x] `scripts/bench.py` (swarm × Claude sozinho, tarefas `small` e `medium`)
- [ ] Linha de base 3x por cenário (1x feita; o limite de 5 h do usuário só renova às 15:20 de 16/12)

## Fase 1: investigações
- [x] A. Cache entre sessões. Corpo das requisições capturado e comparado: o `CLAUDE.md` vai com o caminho
  absoluto do worktree, a branch entra no git status e o pedido do usuário vem **antes** de ambiente, skills e
  MCP, sem ponto de cache no meio. Na mesma pasta, com pedidos diferentes, a 2ª sessão também regrava tudo
  (33.557 criados, 11.421 lidos); só um pedido idêntico lê tudo (0 criados, 44.978 lidos). Mesmo cwd não resolve.
  Solução: bifurcar uma sessão-semente (`--resume <semente> --fork-session`): 15.478 criados; sem repetir o
  `CLAUDE.md` do worktree (`claudeMdExcludes`), 963 criados e 44.987 lidos. O agente sabe a pasta certa.
- [x] B. Bloco tardio de MCP: não invalida o cache, só acrescenta 4 a 6 mil tokens na 2ª chamada. Esperar os
  MCPs na semente não compensa: poupa ~2 mil por fork e deixa 4 mil a mais em toda chamada.
- [x] C. As 81 chamadas do Orquestrador no portfolio ($4,99): responder ao usuário 21 ($0,91), ler resultado ou
  estado das instâncias 16 ($0,64), trabalho próprio e verificação 12 ($0,99), criar ou apagar 12 ($0,99),
  investigar antes de dividir 6 ($0,58), recuperar do limite ou queda 5 ($0,46), mandar mensagem 5 ($0,24),
  esperar 4 ($0,17). Itens 1 e 2 atacam 20 chamadas e $0,81 (16%).
- [x] D. Skills (~10 mil tokens): 38 do usuário 5,3 mil, 15 embutidas 2,5 mil, 15 do claude.ai 0,9 mil, 24 do
  plugin cloudflare 0,8 mil, 6 do ponytail 0,4 mil. As 13 instâncias usaram 5 pela ferramenta e só o MCP
  chrome-devtools (97 chamadas). `--disable-slash-commands` desliga todas; `skillOverrides` em `--settings`, uma a uma.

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
- [ ] Proposta de CLAUDE.md de ~5k tokens (só proposta)

## Entrega
- [ ] Benchmark final 3x por cenário, limpeza e relatório

## Retomada (parado em 16/12/2026 pelo limite de uso)
- Itens 1, 2, 3, 4, 5 e 8 commitados, suíte verde (908). **O item 5 só rodou com o agente falso**: validar primeiro
  com o Claude real (`bench.py run --label depois --repeat 1 --task small`).
- `scripts/bench.py` ainda não conta a semente: somar o custo dela como sessão própria e descontá-lo da 1ª vez
  de quem bifurca (o `total_cost_usd` do fork inclui o da semente). Sem isso, o "depois" sai errado.
- Faltam: itens 6, 7 e 9; Fase 3 (proposta do CLAUDE.md); CLAUDE.md e os 9 READMEs com os comandos novos
  (CLAUDE.md só com aprovação do dono); linha de base 2x a mais e o benchmark final 3x por cenário.
- Itens 6 e 7: com a semente, desligar skills obriga a começar fora do cache comum (~$0,16 contra ~$0,02). Medir antes.
- Linha de base parcial em `~/.cache/fnk-swarm-bench/runs/antes` (1x): small $0,445 sozinho e $1,099 swarm;
  medium $0,595 sozinho e $1,852 swarm.
- No fim, remover o worktree `~/.cache/fnk-swarm-bench/code-base`.

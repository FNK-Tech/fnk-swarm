# Visual

## Identidade: FNK Tech (acento sobre preto)

Paleta **estrita** de 7 cores, declaradas no topo de `main.tcss` e em `theme.py::PALETTE`:

| Variável TCSS | Hex | Uso |
|---|---|---|
| `$background` | `#080A0E` | canvas, terminal, footer |
| `$surface` | `#0D1017` | sidebar, inputs, Settings, diálogos |
| `$primary` | `#FF9900` | **acento** (muda com o preset): borda do painel, aba ativa, badges, teclas, cursor, RUNNING |
| `$secondary` | `#CC7A00` | acento secundário = acento 20 % em direção ao preto: abas inativas, ERROR |
| `$text` | `#FFFFFF` | branco puro: logo, títulos, itens ativos, READY |
| `$text-soft` | `#E6EDF3` | texto de leitura (a resposta dos agentes usa `response_color`) |
| `$text-muted` | `#8B949E` | hints, subtítulos, itens inativos, IDLE |

- Aliases com o mesmo hex: `$white` (= `$text`) e `$ink` (= `$background`, texto sobre acento).
  Tons intermediários só por transparência: `$text-muted 18%` (realce) e `$text-muted 35%`
  (divisores e bordas sem foco).
- **Hex permitidos no código**: as 7 da paleta + os acentos dos presets (`#00E58A`) e a cor de resposta
  padrão (`#FFCC80`), em `config.py`. `tests/test_theme.py` falha com qualquer outro hex em `src/` e valida os presets.
  O verde existe **só** como preset de acento escolhido pelo usuário; o padrão é laranja.
- **Acento ao vivo** (`FnkSwarmApp.apply_accent`): registra `make_theme(accent)` (markup de
  `Content`) e reinjeta o `main.tcss` com as linhas `$primary`/`$secondary` trocadas
  (`stylesheet.add_source` + `refresh_css`), porque a variável declarada no TCSS vence o tema.
- Em TCSS use `$white` em `background`/`border`: o `$text` do Textual vale `auto 87%`.
- Paleta fechada: nada de roxo/azul. Erro usa `$secondary` + `✕`, não vermelho.
- Badges de seção: fundo acento, texto `$ink` negrito. Bordas `round` em `$primary`.
- Empty state (`widgets/banner.py`), Rich markup com as cores de `TOKENS` e o acento atual:
  `█`, `◆` e letras em `$text` negrito; moldura/sombra (`╔ ╗ ╚ ╝ ═ ║ ◢ ◣ ◤ ◥ ╭ ╮ ╰ ╯ ─ ━`)
  no acento. Proibido pontilhado (`░`/`▒`). Abaixo, só a instrução inicial (`'n'` e `','` no
  acento); sem subtítulo e sem seletor de idioma.

```text
          ╭───────╮
        ◢◤  ◆ FNK  ◥◣
          ╰───────╯

███████╗███╗   ██╗██╗  ██╗
██╔════╝████╗  ██║██║ ██╔╝
█████╗  ██╔██╗ ██║█████╔╝
██╔══╝  ██║╚██╗██║██╔═██╗
██║     ██║ ╚████║██║  ██╗
╚═╝     ╚═╝  ╚═══╝╚═╝  ╚═╝

━━━━◆   S  W  A  R  M   ◆━━━━
```

## Responsividade

- **Proibido largura/altura fixa rígida nos painéis principais.** Use `1fr`, `%` ou `auto`
  com `min-width`/`max-width`. Alturas fixas só em linhas de 1-3 células (footer, abas,
  itens) e no `TextArea` do prompt (8 linhas, dentro de área rolável).
- Todo texto de sidebar, aba, footer e rótulo de Settings usa
  `text-wrap: nowrap; text-overflow: ellipsis;` (ou é desenhado já cortado no `render()`).
- Raiz com `overflow-x: hidden`; `overflow-y: auto` só nas listas da sidebar, na saída do
  agente, no Diff, na aba Settings e nos diálogos. Se usar `RichLog`, sempre `min_width=1`
  (o padrão 78 estoura telas estreitas).
- Breakpoints (`app.py::layout_mode`, aplicados à Screen no `on_resize`):

| Classe | Condição | Comportamento |
|---|---|---|
| `-wide` | `width >= 105` | sidebar `24%` (min 24, max 32), status por extenso, footer completo |
| `-medium` | `75 <= width < 105` | sidebar ~20 col, status só com ícone, footer enxuto |
| `-compact` | `width < 75` ou `height < 20` | sidebar recolhida (`Ctrl+B` mostra), painel 100%, footer essencial + badge `☰ ^B n` |

- Banner decide pelo **próprio** tamanho e nunca passa de `width - 4` (medido com `cell_len`):
  full (selo + FNK + assinatura), compact (FNK + assinatura), minimal (`◆ FNK SWARM`).
- `FolderTabs` encolhe os rótulos (completo → inicial) conforme a largura visual.
- Teste novos layouts em pelo menos 130×38, 90×30, 64×24 e 44×16, em `en` e num idioma CJK.

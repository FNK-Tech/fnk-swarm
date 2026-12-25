# Configuração (`config.json`)

`platformdirs.user_config_dir("fnk-swarm") / "config.json"`, UTF-8, gravado de forma atômica
(`save_config`). Ausente ou corrompido → padrões; campo inválido → padrão daquele campo.

| Campo | Tipo / valores | Padrão |
|---|---|---|
| `language` | `en` `pt` `es` `fr` `de` `ru` `zh` `ja` `ko` | `"en"` |
| `theme_preset` | `fnk-orange` (`#FF9900`), `terminal-green` (`#00E58A`), `arctic-white` (`#FFFFFF`), `custom` | `"fnk-orange"` |
| `custom_accent` | hex `#RRGGBB` validado (usado com `custom`) | `"#FF9900"` |
| `response_color` | hex `#RRGGBB`: texto das respostas dos agentes | `"#FFCC80"` |
| `default_agent` | nome do CLI (`claude`, `opencode`, … ou outro binário no PATH) | `"claude"` |
| `auto_start_orchestrator` | bool (abre a sessão do Orquestrador, parada, ao iniciar) | `true` |
| `check_updates` | bool (aviso `↑` no rodapé quando o repo tem commit novo) | `true` |
| `guided_auto_send` | bool (no modo `guided`, o Orquestrador envia os blocos `send` às instâncias) | `false` |
| `token_saver_agents` | lista de nomes de agentes que recebem a regra de economia; inválida → `[]` | `[]` (desligado) |
| `ponytail_agents` | lista de nomes de agentes cujas instâncias recebem a regra do Ponytail; inválida → `[]` | `[]` (desligado) |
| `share_context` | bool (sessões do Claude partem de um contexto inicial comum) | `true` |
| `light_context` | bool (sessões do Claude só com as ferramentas essenciais; `fnk-swarm new --full` ignora) | `true` |
| `permissions` | `auto` \| `edits` \| `agent`: o que as instâncias fazem sem perguntar (`docs/dev/agentes.md`) | `"auto"` |
| `orchestrator_mode` | `guided` \| `autonomous` | `"guided"` |
| `orchestrator_prompt` | regra enviada junto com o pedido do usuário; texto livre; vazio → padrão do i18n para (idioma, modo) | padrão `guided` em `en` |

- **Sincronização do prompt** (`AppConfig.with_changes` e a aba Settings): ao trocar
  `language` ou `orchestrator_mode`, se o prompt atual ainda é igual ao padrão do par
  anterior, ele vira o padrão do novo par; prompt escrito pelo usuário é preservado.
  "Restaurar padrão" preenche todos os campos com os padrões de AppConfig() (agente padrão:
  first_available_agent(), como no zero-config); só vale ao Salvar.
- Settings só aplica ao **Salvar** (botão ou `Ctrl+S`): grava o JSON, troca idioma e acento na
  hora. Acento personalizado inválido mostra aviso e nada é salvo.
- Testes nunca tocam o config real: `FnkSwarmApp(persist=False)` por padrão; com `persist=True`
  use `Settings(config_dir=tmp_path)`.

# Segundo plano (Linux, WSL, macOS)

- `fnk-swarm` num terminal **não roda o app nele**: conecta (`attach.py`) ao processo de fundo da pasta,
  subindo-o se preciso (`python -P -m fnk_swarm.background_host`, sessão própria). O app é o mesmo
  `FnkSwarmApp`, com `SocketDriver`; `app.host` só existe ali. No Windows, com stdin/stdout redirecionados
  e nos testes com `run_test()`, o app roda no próprio processo, como antes (`app.host is None`).
- `q`, `Ctrl+C` (sem seleção) e fechar a janela **desconectam**; agentes, fila e envio automático seguem.
  Só `d`, `Ctrl+W` (= `d` na sessão ativa, com confirmação), `/delete` e `fnk-swarm delete` encerram uma
  instância; `fnk-swarm stop`, tudo na pasta; `fnk-swarm stop --all`, tudo em todas as pastas
  (acha-as pelo `cwd` dos `.json`); `fnk-swarm list` mostra quais são e as sessões de
  cada uma. Sem instância e com o Orquestrador nunca usado (`worth_keeping`), desconectar encerra o processo.
- `<user_data_dir>/run/` (0700): `.lock` (flock enquanto vive: fonte da verdade), `.sock`, `.json` (id do app).
  Um terminal por vez, o mais novo assume. Sem terminal, o app não consome pedidos `new` sem dono.
- O estado vive na memória do processo: reiniciar a máquina (ou o WSL desligar a distro) o perde.
- O log (`logs/background-*.log`) nunca recebe o traceback do Textual, que mostra variáveis locais.
- Mudou o protocolo do socket? Suba `core/background.py::PROTOCOL` (o `STOP` tem de seguir valendo).
- `_exception` e `_xterm_parser` do Textual são internos: confira ao atualizar a dependência.

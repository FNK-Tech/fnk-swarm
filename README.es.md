<div align="center">

<a href="https://fnktech.com.br">
  <img src="assets/logo.svg" alt="Logo de FNK Swarm: panal con seis celdas negras, los agentes, alrededor de una celda naranja con un prompt de terminal, el Orquestador" width="160" height="160">
</a>

# FNK Swarm

**Un orquestador. Muchos agentes. Una terminal.**

Una interfaz de terminal para ejecutar y orquestar agentes de IA de programación (Claude Code,
OpenCode, Codex, Gemini, Aider) en paralelo, directamente en la carpeta de tu proyecto.<br>
Hecho por [FNK Tech](https://fnktech.com.br) · *do on-premises até a nuvem.*

![Python 3.12+](https://img.shields.io/badge/Python-3.12+-0C0E12?logo=python&logoColor=FFD43B)
![Linux | Windows | macOS](https://img.shields.io/badge/Linux_|_Windows_|_macOS-0C0E12?logo=gnometerminal&logoColor=FF9900)
![9 idiomas](https://img.shields.io/badge/9_idiomas-PT_·_EN_·_ES_·_FR_·_DE_·_RU_·_中文_·_日本語_·_한국어-0C0E12)
![Textual](https://img.shields.io/badge/Textual-TUI-0C0E12)
![Source-Available](https://img.shields.io/badge/licencia-Source--Available-C2410C)

🌐 [Português](README.md) · [English](README.en.md) · **Español** · [Français](README.fr.md) · [Deutsch](README.de.md) · [Русский](README.ru.md) · [中文](README.zh.md) · [日本語](README.ja.md) · [한국어](README.ko.md)

<img src="assets/screenshot.png" alt="FNK Swarm en una terminal: el Orquestador repartió el trabajo entre dos instancias y una tercera sigue en marcha" width="900">

</div>

---

## Por qué FNK Swarm

- **Orquestador + instancias.** Un Orquestador fijado arriba en la barra lateral planifica el
  trabajo. Las instancias ejecutan cada tarea en paralelo, cada una con su propio agente y su propia
  conversación.
- **Dos modos de Orquestador:**
  - **Guiado (Guided):** para cada tarea sugiere un nombre de instancia y un prompt listo para
    copiar. Cada prompt se convierte en un botón `[ Prompt N ]` que copias con un clic o una tecla.
  - **Autónomo (Autonomous):** crea y elimina instancias por sí mismo con `fnk-swarm new` y
    `fnk-swarm delete`; en Claude Code, solo tiene autorizados los comandos de FNK Swarm.
- **Sin `tmux` ni PTY.** Cada tarea ejecuta el CLI del agente en modo no interactivo, con el prompt
  enviado por stdin. Funciona igual en Windows Terminal, iTerm2, kitty, WezTerm o cualquier terminal
  Linux. Claude Code conserva el contexto entre tareas (`--session-id` / `--resume`).
- **Interfaz Dark Tech adaptable.** Acento naranja sobre negro, con tres puntos de corte, desde 44
  columnas hasta pantallas ultrapanorámicas. La salida de los agentes se puede seleccionar con el
  ratón, con atajos para copiar respuestas y prompts.
- **9 idiomas.** Português, English, Español, Français, Deutsch, Русский, 中文, 日本語 y 한국어, con
  un diseño correcto para los caracteres CJK de doble ancho.
- **Cero configuración.** En la primera ejecución detecta qué CLI de agente tienes instalado
  (`claude`, `opencode`, `codex`, `gemini`, `aider`) y lo usa. Las claves de API se quedan en tu entorno o en el
  `.env`, y FNK Swarm nunca las guarda en disco.

## Requisitos

- Al menos un CLI de agente en tu `PATH`:
  - [Claude Code](https://docs.claude.com/en/docs/claude-code), actualizado (`claude update`)
  - [OpenCode](https://opencode.ai)
  - [Codex](https://github.com/openai/codex)
  - Gemini CLI o Aider
- [uv](https://docs.astral.sh/uv/). Los instaladores de abajo se encargan de él, y él instala
  Python 3.12+ automáticamente.
- [Git](https://git-scm.com/downloads), para la instalación y los worktrees. En Windows, Claude Code usa
  además el Bash que viene con Git for Windows.
- En Windows, usa [Windows Terminal](https://aka.ms/terminal). La consola antigua dibuja mal los
  bloques y los caracteres CJK.

## Instalación

### Opción 1: Instalación rápida (un solo comando)

**Linux / macOS** (instala uv si hace falta y luego FNK Swarm):

```bash
curl -LsSf https://raw.githubusercontent.com/FNK-Tech/fnk-swarm/main/scripts/install.sh | sh
```

**Windows (PowerShell)**:

```powershell
powershell -ExecutionPolicy ByPass -c "irm https://raw.githubusercontent.com/FNK-Tech/fnk-swarm/main/scripts/install.ps1 | iex"
```

¿Ya tienes uv o pipx?

```bash
uv tool install git+https://github.com/FNK-Tech/fnk-swarm.git
# o
pipx install git+https://github.com/FNK-Tech/fnk-swarm.git
```

Para actualizar, ejecuta el mismo comando (`uv tool install --force ...` o `pipx upgrade fnk-swarm`).

### Opción 2: Clonar el repositorio

```bash
git clone https://github.com/FNK-Tech/fnk-swarm.git
cd fnk-swarm
uv tool install .              # comando global `fnk-swarm` desde este clon
# o, mientras modificas el código:
uv tool install --editable .   # los cambios se aplican sin reinstalar
```

Comprueba la instalación desde cualquier carpeta:

```bash
fnk-swarm --version
```

> Si no se encuentra el comando, abre una terminal nueva: la instalación de uv puede haber
> actualizado tu `PATH`. También puedes ejecutar `uv tool update-shell`.

**Actualizaciones:** instalado con el script o desde `git+https`, FNK Swarm comprueba una vez al día si el repositorio tiene un commit nuevo y muestra `↑ actualizar` en el pie. Ejecuta `fnk-swarm update` y luego `fnk-swarm stop` en las carpetas abiertas para cambiar de versión (cierra sus agentes). Se desactiva en Configuración.

## Uso y atajos de teclado

Abre una terminal **en el proyecto en el que deben trabajar los agentes** y ejecuta:

```bash
cd ~/proyectos/mi-app
fnk-swarm
```

El Orquestador se ejecuta en esa carpeta. En un repositorio git, cada instancia trabaja por defecto en
su propio worktree, en una rama `fnk/<nombre>`; al crearla puedes elegir la carpeta actual. Los cambios
sin commit y los archivos ignorados (como `.env`) no se copian al worktree.

Las variables de entorno se cargan
primero de `./.env` y luego del `.env` global, en la carpeta de configuración de FNK Swarm. Lo que
ya esté exportado en tu shell siempre tiene prioridad.

Para poner en cola una instancia desde un script o desde el Orquestador:

```bash
fnk-swarm new --name auth-api --prompt "Implementa el login con JWT en src/auth" [--agent claude] [--model haiku] [--full] [--main]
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

El Orquestador usa los mismos comandos: `new` responde con el número de la instancia, `send` le envía otra
tarea, `wait` espera a que termine y trae el resultado, `result` muestra la última respuesta y `cost` suma
tokens y costo por sesión (hoy solo Claude Code los informa). `--model haiku` abarata las tareas
simples. Si se agota el límite de uso, la instancia de Claude queda en pausa y reanuda la misma conversación
cuando se restablece, o con `resume`.

`wait` y `result` muestran también la carpeta, la rama y los archivos modificados; `wait --any` vuelve en cuanto
termina una instancia. `merge` trae los cambios de una instancia a tu carpeta, sin commit; si hay un conflicto,
no cambia nada. Para borrar después el worktree, usa git: `delete` conserva las carpetas con cambios.

**Contexto ligero.** Las sesiones de Claude Code empiezan solo con archivos, shell, web y las instrucciones del
proyecto, para gastar menos tokens. Si una tarea necesita skills, subagentes o servidores MCP, elige el contexto
completo al crear la instancia o usa `--full`. El valor predeterminado se cambia en Ajustes.

Las instancias están numeradas en la barra lateral y puedes citar el número en tus peticiones. `delete`
actúa sobre la app de la carpeta en la que se ejecuta, y conserva el worktree con trabajo pendiente.
En el modo Guiado, la opción de envío automático en Ajustes permite que el Orquestador envíe los mensajes
a las instancias por sí mismo, con el texto completo en pantalla. Los pasos de Claude Code (herramientas
y archivos) se muestran en vivo.

**Qué pueden hacer las instancias.** Trabajan sin una terminal donde preguntarte, así que el CLI rechaza lo que
pediría confirmación. De forma predeterminada, Claude Code funciona en su modo automático, en el que un clasificador
revisa cada acción (o en el modo que ya elegiste en él), y Codex y Gemini pueden editar archivos en la carpeta de la
instancia. En Ajustes puedes limitarlas a editar archivos o permitir solo lo que el propio agente permite. Lo que se
rechace aparece en pantalla. Ningún agente se inicia con la opción que omite todas las confirmaciones.

**Segundo plano (Linux, WSL y macOS).** `q`, `Ctrl+C` o cerrar la ventana solo desconecta la terminal: el
Orquestador y las instancias siguen trabajando. Ejecuta `fnk-swarm` en la misma carpeta para volver, con el
historial y lo hecho mientras estaba cerrado. Una instancia solo termina con `d` o `delete`;
`fnk-swarm stop` cierra todo en la carpeta; `fnk-swarm stop --all`, en todas las carpetas, desde cualquier lugar. Reiniciar el equipo también lo cierra. En Windows nativo,
cerrar la app todavía termina los agentes. WSL apaga la distro inactiva poco después de cerrar la última
ventana: para evitarlo, pon `instanceIdleTimeout=-1` en `[general]` y `vmIdleTimeout=-1` en `[wsl2]` en
`%UserProfile%\.wslconfig` y ejecuta `wsl --shutdown` una vez.

La insignia del encabezado muestra el modo del teclado:

- **INSERT:** estás escribiendo una tarea.
- **NORMAL:** funcionan los atajos de una tecla.

| Tecla | Acción |
|---|---|
| `n` | Nueva instancia: pide el nombre, ya relleno con el siguiente `instance N`, y el agente (`Tab` cambia el CLI) |
| `Ctrl+N` | Nueva instancia desde cualquier lugar, incluso mientras escribes |
| `N` | Nueva instancia con nombre (opcional), prompt y agente |
| `i` / `Enter` | Empezar a escribir una tarea (INSERT); `Enter` envía y `Ctrl+J` añade un salto de línea; `/` sugiere comandos y `@` archivos (flechas, `Tab` o `Enter`) |
| `r` | Renombrar la instancia activa (el agente conserva el contexto) |
| `d` | Eliminar el agente seleccionado (pide confirmación; el Orquestador se queda) |
| `y` | Copiar la última respuesta completa |
| `1`–`9` | Copiar el `[ Prompt N ]` de la última respuesta |
| `Tab` | Cambiar de pestaña: Terminal → Diff → Ajustes |
| `Esc` | Salir del campo de texto → detener el agente en ejecución → volver a la barra lateral |
| `Ctrl+PgDn` / `Ctrl+PgUp` (`Alt+↓` / `Alt+↑`) | Sesión siguiente / anterior |
| `Ctrl+B` | Mostrar u ocultar la barra lateral |
| `Ctrl+W` | `d` en la sesión activa: eliminar la instancia, con confirmación |
| `,` | Ajustes: idioma, color de acento, color de las respuestas, agente por defecto, permisos de las instancias, ahorro de tokens y Ponytail (menos código) por agente, modo y prompt del Orquestador (`Ctrl+S` guarda) |
| `?` | Ayuda |
| `q` / `Ctrl+Q` | Cerrar la pantalla; los agentes siguen en segundo plano |

La copia usa el protocolo de portapapeles de la terminal (OSC 52). Windows Terminal, iTerm2, kitty,
WezTerm y la mayoría de las terminales modernas lo admiten. En tmux, activa
`set -g set-clipboard on`.

## Dónde se guardan tus datos

| Qué | Linux | macOS | Windows |
|---|---|---|---|
| Configuración (`config.json`, `.env` global) | `~/.config/fnk-swarm` | `~/Library/Application Support/fnk-swarm` | `%LOCALAPPDATA%\fnk-swarm` |
| Datos (cola de spawn, historial) | `~/.local/share/fnk-swarm` | `~/Library/Application Support/fnk-swarm` | `%LOCALAPPDATA%\fnk-swarm` |

Puedes cambiar ambos con `FNK_SWARM_CONFIG_DIR` y `FNK_SWARM_DATA_DIR`.

FNK Swarm no recopila ni envía datos de uso. La única conexión que abre es la consulta diaria al repositorio para
avisar de una versión nueva; cada agente sigue la política de su propio proveedor.

## Contribuir

Issues, forks y Pull Requests son bienvenidos. Lee [`CONTRIBUTING.md`](CONTRIBUTING.md) para
preparar el proyecto, ejecutar `uv run pytest` y abrir un PR.

Los forks sirven para contribuir de vuelta a `FNK-Tech/fnk-swarm`, no para redistribuir. Al enviar
un Pull Request, issue o parche, aceptas los términos de contribución de [`LICENSE`](LICENSE) (§3).

## Documentación y soporte

FNK Swarm lo desarrolla y mantiene **[FNK Tech](https://fnktech.com.br)**: desarrollo web, nube AWS
e infraestructura de redes.

Un portal dedicado de documentación y soporte oficial de FNK Swarm está **en construcción**.
Mientras tanto:

- usa las [Issues de GitHub](https://github.com/FNK-Tech/fnk-swarm/issues) para errores e ideas;
- contacta con FNK Tech en [fnktech.com.br](https://fnktech.com.br).

## Copyright y licencia

Copyright © 2026 **FNK Tech (Erick da Cruz Fanka)**. Todos los derechos reservados.

FNK Swarm es **source-available** (código disponible), no open source:

- **Puedes** leer el código, clonarlo, hacer fork en GitHub y usarlo y modificarlo para tu uso
  personal o interno.
- **Puedes** enviar Pull Requests al repositorio oficial.
- **No puedes** redistribuirlo, sublicenciarlo, revenderlo, ofrecerlo como servicio comercial ni
  publicar versiones renombradas o derivadas.

Los términos completos están en [`LICENSE`](LICENSE) (en inglés).

FNK Swarm es un proyecto independiente, sin relación con Anthropic, OpenAI, Google ni los demás autores de los agentes
mencionados; las marcas pertenecen a sus dueños. Cada agente se instala y se cobra por separado, según sus términos.

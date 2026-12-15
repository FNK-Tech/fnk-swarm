<div align="center">

<a href="https://fnktech.com.br">
  <img src="assets/logo.svg" alt="Логотип FNK Swarm: печать FNK Tech 2×2 (F, N, K) с роем агентов в оранжевом квадрате" width="160" height="160">
</a>

# FNK Swarm

**Один оркестратор. Много агентов. Один терминал.**

Терминальный интерфейс для параллельного запуска и оркестрации ИИ-агентов для программирования
(Claude Code, OpenCode, Codex, Gemini, Aider) прямо в папке вашего проекта.<br>
Создано [FNK Tech](https://fnktech.com.br) · *do on-premises até a nuvem.*

![Python 3.12+](https://img.shields.io/badge/Python-3.12+-0C0E12?logo=python&logoColor=FFD43B)
![Linux | Windows | macOS](https://img.shields.io/badge/Linux_|_Windows_|_macOS-0C0E12?logo=gnometerminal&logoColor=FF9900)
![9 языков](https://img.shields.io/badge/9_языков-PT_·_EN_·_ES_·_FR_·_DE_·_RU_·_中文_·_日本語_·_한국어-0C0E12)
![Textual](https://img.shields.io/badge/Textual-TUI-0C0E12)
![Source-Available](https://img.shields.io/badge/лицензия-Source--Available-C2410C)

🌐 [Português](README.md) · [English](README.en.md) · [Español](README.es.md) · [Français](README.fr.md) · [Deutsch](README.de.md) · **Русский** · [中文](README.zh.md) · [日本語](README.ja.md) · [한국어](README.ko.md)

</div>

---

## Почему FNK Swarm

- **Оркестратор + экземпляры.** Оркестратор, закреплённый вверху боковой панели, планирует работу.
  Экземпляры выполняют задачи параллельно, у каждого свой агент и свой диалог.
- **Два режима Оркестратора:**
  - **Управляемый (Guided):** для каждой задачи он предлагает имя экземпляра и готовый промпт.
    Каждый промпт превращается в кнопку `[ Prompt N ]`, которую можно скопировать одним кликом или
    одной клавишей.
  - **Автономный (Autonomous):** он сам создаёт и удаляет экземпляры командами `fnk-swarm new` и
    `fnk-swarm delete`; в Claude Code ему разрешены только команды FNK Swarm.
- **Без `tmux` и PTY.** Каждая задача запускает CLI агента в неинтерактивном режиме, промпт
  передаётся через stdin. Всё работает одинаково в Windows Terminal, iTerm2, kitty, WezTerm и любом
  терминале Linux. Claude Code сохраняет контекст между задачами (`--session-id` / `--resume`).
- **Адаптивный интерфейс в стиле Dark Tech.** Оранжевый акцент на чёрном, три точки перестройки:
  от 44 колонок до сверхшироких мониторов. Вывод агентов можно выделять мышью, есть горячие клавиши
  для копирования ответов и промптов.
- **9 языков.** Português, English, Español, Français, Deutsch, Русский, 中文, 日本語 и 한국어, с
  правильной вёрсткой символов CJK двойной ширины.
- **Без настройки.** При первом запуске он определяет установленный CLI агента (`claude`,
  `opencode`, `codex`, `gemini`, `aider`) и использует его. Ключи API остаются в вашем окружении или в `.env`, и
  FNK Swarm никогда не записывает их на диск.

## Требования

- Хотя бы один CLI агента в вашем `PATH`:
  - [Claude Code](https://docs.claude.com/en/docs/claude-code)
  - [OpenCode](https://opencode.ai)
  - [Codex](https://github.com/openai/codex)
  - Gemini CLI или Aider
- [uv](https://docs.astral.sh/uv/). Установщики ниже настроят его сами, а он автоматически
  установит Python 3.12+.
- В Windows используйте [Windows Terminal](https://aka.ms/terminal). Старая консоль плохо
  отображает блочные символы и CJK.

## Установка

### Вариант 1: Быстрая установка (одна команда)

**Linux / macOS** (при необходимости ставит uv, затем FNK Swarm):

```bash
curl -LsSf https://raw.githubusercontent.com/FNK-Tech/fnk-swarm/main/scripts/install.sh | sh
```

**Windows (PowerShell)**:

```powershell
powershell -ExecutionPolicy ByPass -c "irm https://raw.githubusercontent.com/FNK-Tech/fnk-swarm/main/scripts/install.ps1 | iex"
```

Уже есть uv или pipx?

```bash
uv tool install git+https://github.com/FNK-Tech/fnk-swarm.git
# или
pipx install git+https://github.com/FNK-Tech/fnk-swarm.git
```

Для обновления запустите ту же команду (`uv tool install --force ...` или `pipx upgrade fnk-swarm`).

### Вариант 2: Клонирование репозитория

```bash
git clone https://github.com/FNK-Tech/fnk-swarm.git
cd fnk-swarm
uv tool install .              # глобальная команда `fnk-swarm` из этого клона
# или, пока вы меняете код:
uv tool install --editable .   # изменения применяются без переустановки
```

Проверьте установку из любой папки:

```bash
fnk-swarm --version
```

> Если команда не найдена, откройте новый терминал: установка uv могла только что изменить ваш
> `PATH`. Также можно выполнить `uv tool update-shell`.

**Обновления:** при установке скриптом или из `git+https` FNK Swarm раз в день проверяет, есть ли в репозитории новый коммит, и показывает `↑ обновить` в нижней строке. Закройте приложение и выполните `fnk-swarm update`. Отключается в настройках.

## Использование и горячие клавиши

Откройте терминал **в проекте, над которым должны работать агенты**, и запустите:

```bash
cd ~/projects/my-app
fnk-swarm
```

Оркестратор работает в этой папке. В git-репозитории каждый экземпляр по умолчанию работает в своём
worktree, в ветке `fnk/<имя>`; при создании можно выбрать текущую папку. Незакоммиченные изменения и
игнорируемые файлы (например, `.env`) в worktree не попадают.

Переменные окружения загружаются сначала из
`./.env`, затем из глобального `.env` в папке настроек FNK Swarm. Переменные, уже
экспортированные в вашей оболочке, всегда имеют приоритет.

Чтобы поставить экземпляр в очередь из скрипта или из Оркестратора:

```bash
fnk-swarm new --name auth-api --prompt "Реализуй вход по JWT в src/auth" [--agent claude] [--main]
fnk-swarm delete 2
```

Экземпляры пронумерованы в боковой панели, и номер можно указывать в запросах. `delete` работает, только
когда его вызывает агент, открытый в FNK Swarm, и сохраняет worktree с незавершённой работой. В режиме
Guided опция автоматической отправки в настройках позволяет Оркестратору самому отправлять сообщения
экземплярам, с полным текстом на экране. Шаги Claude Code (инструменты и файлы) видны в реальном времени.

Значок в заголовке показывает режим клавиатуры:

- **INSERT:** вы вводите задачу.
- **NORMAL:** работают горячие клавиши из одной клавиши.

| Клавиша | Действие |
|---|---|
| `n` | Новый экземпляр: спрашивает имя, уже заполненное следующим `instance N`, и агента (`Tab` — выбор CLI) |
| `Ctrl+N` | Новый экземпляр откуда угодно, даже во время ввода |
| `N` | Новый экземпляр с именем (необязательно), промптом и агентом |
| `i` / `Enter` | Начать ввод задачи (INSERT); `Enter` отправляет, `Ctrl+J` переносит строку |
| `r` | Переименовать активный экземпляр (агент сохраняет контекст) |
| `d` | Удалить выбранного агента (с подтверждением; Оркестратор остаётся) |
| `y` | Скопировать последний ответ целиком |
| `1`–`9` | Скопировать `[ Prompt N ]` из последнего ответа |
| `Tab` | Сменить вкладку: Terminal → Diff → Настройки |
| `Esc` | Выйти из текстового поля → остановить работающего агента → вернуться к боковой панели |
| `Ctrl+PgDn` / `Ctrl+PgUp` (`Alt+↓` / `Alt+↑`) | Следующая / предыдущая сессия |
| `Ctrl+B` | Показать или скрыть боковую панель |
| `Ctrl+W` | Закрыть сессию |
| `,` | Настройки: язык, цвет акцента, агент по умолчанию, экономия токенов по агентам, режим и промпт Оркестратора (`Ctrl+S` сохраняет) |
| `?` | Справка |
| `q` / `Ctrl+Q` | Выход |

Копирование использует протокол буфера обмена терминала (OSC 52). Его поддерживают Windows
Terminal, iTerm2, kitty, WezTerm и большинство современных терминалов. В tmux включите
`set -g set-clipboard on`.

## Где хранятся ваши данные

| Что | Linux | macOS | Windows |
|---|---|---|---|
| Настройки (`config.json`, глобальный `.env`) | `~/.config/fnk-swarm` | `~/Library/Application Support/fnk-swarm` | `%LOCALAPPDATA%\fnk-swarm` |
| Данные (очередь spawn, история) | `~/.local/share/fnk-swarm` | `~/Library/Application Support/fnk-swarm` | `%LOCALAPPDATA%\fnk-swarm` |

Оба пути можно изменить через `FNK_SWARM_CONFIG_DIR` и `FNK_SWARM_DATA_DIR`.

## Участие в разработке

Issues, форки и Pull Requests приветствуются. В [`CONTRIBUTING.md`](CONTRIBUTING.md) описано, как
подготовить проект, запустить `uv run pytest` и открыть PR.

Форки предназначены для участия в развитии `FNK-Tech/fnk-swarm`, а не для распространения.
Отправляя Pull Request, issue или патч, вы принимаете условия участия из [`LICENSE`](LICENSE) (§3).

## Документация и поддержка

FNK Swarm разрабатывает и поддерживает **[FNK Tech](https://fnktech.com.br)**: веб-разработка,
облако AWS и сетевая инфраструктура.

Отдельный портал официальной документации и поддержки FNK Swarm **находится в разработке**. А пока:

- используйте [GitHub Issues](https://github.com/FNK-Tech/fnk-swarm/issues) для ошибок и идей;
- свяжитесь с FNK Tech на [fnktech.com.br](https://fnktech.com.br).

## Авторские права и лицензия

Copyright © 2026 **FNK Tech (Erick da Cruz Fanka)**. Все права защищены.

FNK Swarm — это **source-available** (исходный код открыт для просмотра), а не open source:

- **Можно** читать код, клонировать его, делать форк на GitHub, использовать и изменять его для
  личного или внутреннего использования.
- **Можно** отправлять Pull Requests в официальный репозиторий.
- **Нельзя** распространять, сублицензировать, перепродавать, предоставлять как коммерческий сервис
  или публиковать переименованные или производные версии.

Полные условия — в [`LICENSE`](LICENSE) (на английском).

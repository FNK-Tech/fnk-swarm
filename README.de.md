<div align="center">

<a href="https://fnktech.com.br">
  <img src="assets/logo.svg" alt="FNK-Swarm-Logo: eine Wabe aus sechs schwarzen Zellen, den Agenten, um eine orangefarbene Zelle mit Terminal-Prompt, den Orchestrator" width="160" height="160">
</a>

# FNK Swarm

**Ein Orchestrator. Viele Agenten. Ein Terminal.**

Eine Terminal-Oberfläche, um KI-Coding-Agenten (Claude Code, OpenCode, Codex, Gemini, Aider)
parallel auszuführen und zu orchestrieren, direkt im Ordner deines Projekts.<br>
Entwickelt von [FNK Tech](https://fnktech.com.br) · *do on-premises até a nuvem.*

![Python 3.12+](https://img.shields.io/badge/Python-3.12+-0C0E12?logo=python&logoColor=FFD43B)
![Linux | Windows | macOS](https://img.shields.io/badge/Linux_|_Windows_|_macOS-0C0E12?logo=gnometerminal&logoColor=FF9900)
![9 Sprachen](https://img.shields.io/badge/9_Sprachen-PT_·_EN_·_ES_·_FR_·_DE_·_RU_·_中文_·_日本語_·_한국어-0C0E12)
![Textual](https://img.shields.io/badge/Textual-TUI-0C0E12)
![Source-Available](https://img.shields.io/badge/Lizenz-Source--Available-C2410C)

🌐 [Português](README.md) · [English](README.en.md) · [Español](README.es.md) · [Français](README.fr.md) · **Deutsch** · [Русский](README.ru.md) · [中文](README.zh.md) · [日本語](README.ja.md) · [한국어](README.ko.md)

<img src="assets/screenshot.png" alt="FNK Swarm im Terminal: Der Orchestrator hat die Arbeit auf zwei Instanzen verteilt, eine dritte läuft noch" width="900">

</div>

---

## Warum FNK Swarm

- **Orchestrator + Instanzen.** Ein oben in der Seitenleiste angehefteter Orchestrator plant die
  Arbeit. Die Instanzen erledigen jede Aufgabe parallel, jede mit eigenem Agenten und eigener
  Unterhaltung.
- **Zwei Orchestrator-Modi:**
  - **Geführt (Guided):** Für jede Aufgabe schlägt er einen Instanznamen und einen fertigen Prompt
    vor. Jeder Prompt wird zu einem Button `[ Prompt N ]`, den du mit einem Klick oder einer Taste
    kopierst.
  - **Autonom (Autonomous):** Er legt Instanzen mit `fnk-swarm new` selbst an und löscht sie mit
    `fnk-swarm delete`; in Claude Code sind für ihn nur die Befehle von FNK Swarm freigegeben.
- **Kein `tmux`, kein PTY.** Jede Aufgabe startet das Agenten-CLI im nicht interaktiven Modus, der
  Prompt geht über stdin. Das funktioniert gleich in Windows Terminal, iTerm2, kitty, WezTerm oder
  jedem Linux-Terminal. Claude Code behält den Kontext zwischen Aufgaben (`--session-id` /
  `--resume`).
- **Responsive Dark-Tech-Oberfläche.** Oranger Akzent auf Schwarz, mit drei Breakpoints von 44
  Spalten bis Ultrawide. Die Ausgabe der Agenten lässt sich mit der Maus markieren, dazu gibt es
  Kürzel zum Kopieren von Antworten und Prompts.
- **9 Sprachen.** Português, English, Español, Français, Deutsch, Русский, 中文, 日本語 und 한국어,
  mit korrektem Layout für doppelt breite CJK-Zeichen.
- **Keine Konfiguration nötig.** Beim ersten Start erkennt es, welches Agenten-CLI installiert ist
  (`claude`, `opencode`, `codex`, `gemini`, `aider`), und verwendet es. API-Schlüssel bleiben in deiner Umgebung oder
  in der `.env`; FNK Swarm schreibt sie nie auf die Festplatte.

## Voraussetzungen

- Mindestens ein Agenten-CLI in deinem `PATH`:
  - [Claude Code](https://docs.claude.com/en/docs/claude-code) in der aktuellen Version (`claude update`)
  - [OpenCode](https://opencode.ai)
  - [Codex](https://github.com/openai/codex)
  - Gemini CLI oder Aider
- [uv](https://docs.astral.sh/uv/). Die Installer unten richten es für dich ein, und es
  installiert Python 3.12+ automatisch.
- [Git](https://git-scm.com/downloads) für die Installation und die Worktrees. Unter Windows nutzt Claude
  Code außerdem das Bash aus Git for Windows.
- Unter Windows nutze [Windows Terminal](https://aka.ms/terminal). Die alte Konsole stellt
  Blockzeichen und CJK-Zeichen schlecht dar.

## Installation

### Option 1: Schnellinstallation (ein Befehl)

**Linux / macOS** (installiert bei Bedarf uv und dann FNK Swarm):

```bash
curl -LsSf https://raw.githubusercontent.com/FNK-Tech/fnk-swarm/main/scripts/install.sh | sh
```

**Windows (PowerShell)**:

```powershell
powershell -ExecutionPolicy ByPass -c "irm https://raw.githubusercontent.com/FNK-Tech/fnk-swarm/main/scripts/install.ps1 | iex"
```

Du hast schon uv oder pipx?

```bash
uv tool install git+https://github.com/FNK-Tech/fnk-swarm.git
# oder
pipx install git+https://github.com/FNK-Tech/fnk-swarm.git
```

Zum Aktualisieren denselben Befehl erneut ausführen (`uv tool install --force ...` oder
`pipx upgrade fnk-swarm`).

### Option 2: Repository klonen

```bash
git clone https://github.com/FNK-Tech/fnk-swarm.git
cd fnk-swarm
uv tool install .              # globaler Befehl `fnk-swarm` aus diesem Klon
# oder, während du am Code arbeitest:
uv tool install --editable .   # Änderungen wirken ohne Neuinstallation
```

Prüfe die Installation aus einem beliebigen Ordner:

```bash
fnk-swarm --version
```

> Wird der Befehl nicht gefunden, öffne ein neues Terminal: Die uv-Installation hat eventuell
> gerade deinen `PATH` geändert. Du kannst auch `uv tool update-shell` ausführen.

**Updates:** Per Skript oder über `git+https` installiert, prüft FNK Swarm einmal am Tag, ob das Repository einen neuen Commit hat, und zeigt `↑ Update` in der Fußzeile. `fnk-swarm update` ausführen und danach `fnk-swarm stop` in den offenen Ordnern, um die Version zu wechseln (das beendet deren Agenten). Abschaltbar in den Einstellungen.

## Nutzung und Tastenkürzel

Öffne ein Terminal **in dem Projekt, an dem die Agenten arbeiten sollen**, und starte:

```bash
cd ~/projekte/meine-app
fnk-swarm
```

Der Orchestrator läuft in diesem Ordner. In einem Git-Repository arbeitet jede Instanz standardmäßig in
einem eigenen Worktree auf einem Branch `fnk/<name>`; beim Anlegen kannst du den aktuellen Ordner wählen.
Nicht committete Änderungen und ignorierte Dateien (wie `.env`) werden nicht übernommen.

Umgebungsvariablen kommen zuerst aus
`./.env` und danach aus der globalen `.env` im Konfigurationsordner von FNK Swarm. Was in deiner
Shell bereits exportiert ist, hat immer Vorrang.

Um eine Instanz aus einem Skript oder vom Orchestrator aus einzureihen:

```bash
fnk-swarm new --name auth-api --prompt "Implementiere den JWT-Login in src/auth" [--agent claude] [--model haiku] [--full] [--main]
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

Der Orchestrator nutzt dieselben Befehle: `new` antwortet mit der Nummer der Instanz, `send` gibt ihr eine
weitere Aufgabe, `wait` wartet auf das Ende und liefert das Ergebnis, `result` zeigt die letzte Antwort und
`cost` summiert Tokens und Kosten pro Sitzung (derzeit meldet sie nur Claude Code). `--model haiku` macht
einfache Aufgaben günstiger. Ist das Nutzungslimit erreicht, pausiert eine Claude-Instanz und setzt
dasselbe Gespräch nach dem Zurücksetzen fort, oder mit `resume`.

`wait` und `result` zeigen auch Ordner, Branch und geänderte Dateien; `wait --any` kehrt zurück, sobald eine
Instanz fertig ist. `merge` übernimmt die Änderungen einer Instanz ohne Commit in deinen Ordner; bei einem
Konflikt ändert sich nichts. Den Worktree entfernst du danach mit git: `delete` behält Ordner mit Änderungen.

**Schlanker Kontext.** Claude-Code-Sitzungen starten nur mit Dateien, Shell, Web und den Anweisungen des Projekts,
um weniger Tokens zu verbrauchen. Braucht eine Aufgabe Skills, Subagenten oder MCP-Server, wähle beim Erstellen der
Instanz den vollen Kontext oder nutze `--full`. Die Vorgabe änderst du in den Einstellungen.

Die Instanzen sind in der Seitenleiste nummeriert, und du kannst die Nummer in deinen Aufträgen nennen.
`delete` gilt für die App des Ordners, in dem du es ausführst, und behält Worktrees mit
offener Arbeit. Im geführten Modus lässt die Option zum automatischen Senden in den Einstellungen den
Orchestrator Nachrichten selbst an die Instanzen schicken, mit dem vollständigen Text auf dem Bildschirm.
Die Schritte von Claude Code (Werkzeuge und Dateien) erscheinen live.

**Was Instanzen dürfen.** Sie arbeiten ohne Terminal, in dem sie nachfragen könnten, deshalb lehnt das CLI alles ab,
was eine Bestätigung bräuchte. Standardmäßig läuft Claude Code in seinem Auto-Modus, in dem ein Klassifikator jede
Aktion prüft (oder in dem Modus, den du dort schon gewählt hast), und Codex und Gemini dürfen Dateien im Ordner der
Instanz bearbeiten. In den Einstellungen kannst du sie auf Dateiänderungen beschränken oder nur erlauben, was der Agent
selbst zulässt. Abgelehntes erscheint auf dem Bildschirm. Kein Agent startet mit der Option, die alle Bestätigungen
überspringt.

**Hintergrund (Linux, WSL und macOS).** `q`, `Ctrl+C` oder das Schließen des Fensters trennt nur das
Terminal: Orchestrator und Instanzen arbeiten weiter. Starte `fnk-swarm` im selben Ordner, um
zurückzukehren, mit dem Verlauf und allem, was inzwischen passiert ist. Eine Instanz endet nur mit `d` oder
`delete`; `fnk-swarm stop` beendet alles im Ordner, `fnk-swarm stop --all` alles in allen Ordnern, von überall aus. Ein Neustart des Rechners ebenso. Unter nativem Windows
beendet das Schließen der App die Agenten weiterhin. WSL fährt eine untätige Distro kurz nach dem letzten
Fenster herunter: Setze dagegen `instanceIdleTimeout=-1` unter `[general]` und `vmIdleTimeout=-1` unter
`[wsl2]` in `%UserProfile%\.wslconfig` und führe einmal `wsl --shutdown` aus.

Das Badge in der Kopfzeile zeigt den Tastaturmodus:

- **INSERT:** Du tippst eine Aufgabe.
- **NORMAL:** Einzeltasten-Kürzel funktionieren.

| Taste | Aktion |
|---|---|
| `n` | Neue Instanz: fragt nach dem Namen, vorbelegt mit dem nächsten `instance N`, und dem Agenten (`Tab` wechselt das CLI) |
| `Ctrl+N` | Neue Instanz von überall, auch während der Eingabe |
| `N` | Neue Instanz mit Name (optional), Prompt und Agent |
| `i` / `Enter` | Mit der Eingabe einer Aufgabe beginnen (INSERT); `Enter` sendet, `Ctrl+J` fügt einen Zeilenumbruch ein; `/` schlägt Befehle vor, `@` Dateien (Pfeiltasten, `Tab` oder `Enter`) |
| `r` | Aktive Instanz umbenennen (der Agent behält seinen Kontext) |
| `d` | Ausgewählten Agenten löschen (mit Rückfrage; der Orchestrator bleibt) |
| `y` | Letzte vollständige Antwort kopieren |
| `1`–`9` | `[ Prompt N ]` der letzten Antwort kopieren |
| `Tab` | Tab wechseln: Terminal → Diff → Einstellungen |
| `Esc` | Textfeld verlassen → laufenden Agenten stoppen → zurück zur Seitenleiste |
| `Ctrl+PgDn` / `Ctrl+PgUp` (`Alt+↓` / `Alt+↑`) | Nächste / vorherige Sitzung |
| `Ctrl+B` | Seitenleiste ein- oder ausblenden |
| `Ctrl+W` | `d` für die aktive Sitzung: Instanz löschen, mit Bestätigung |
| `,` | Einstellungen: Sprache, Akzentfarbe, Antwortfarbe, Standardagent, Rechte der Instanzen, Token-Sparen und Ponytail (weniger Code) je Agent, Modus und Prompt des Orchestrators (`Ctrl+S` speichert) |
| `?` | Hilfe |
| `q` / `Ctrl+Q` | Ansicht schließen; die Agenten laufen im Hintergrund weiter |

Das Kopieren nutzt das Zwischenablage-Protokoll des Terminals (OSC 52). Windows Terminal, iTerm2,
kitty, WezTerm und die meisten modernen Terminals unterstützen es. In tmux aktiviere
`set -g set-clipboard on`.

## Wo deine Daten liegen

| Was | Linux | macOS | Windows |
|---|---|---|---|
| Einstellungen (`config.json`, globale `.env`) | `~/.config/fnk-swarm` | `~/Library/Application Support/fnk-swarm` | `%LOCALAPPDATA%\fnk-swarm` |
| Daten (Spawn-Warteschlange, Verlauf) | `~/.local/share/fnk-swarm` | `~/Library/Application Support/fnk-swarm` | `%LOCALAPPDATA%\fnk-swarm` |

Beides lässt sich mit `FNK_SWARM_CONFIG_DIR` und `FNK_SWARM_DATA_DIR` ändern.

FNK Swarm sammelt und sendet keine Nutzungsdaten. Die einzige Verbindung, die es aufbaut, ist die tägliche Abfrage des
Repositorys nach einer neuen Version; für jeden Agenten gilt die Richtlinie seines Anbieters.

## Mitwirken

Issues, Forks und Pull Requests sind willkommen. In [`CONTRIBUTING.md`](CONTRIBUTING.md) steht, wie
du das Projekt einrichtest, `uv run pytest` ausführst und einen PR öffnest.

Forks dienen dazu, zu `FNK-Tech/fnk-swarm` beizutragen, nicht zur Weiterverbreitung. Mit dem
Einreichen eines Pull Requests, Issues oder Patches stimmst du den Beitragsbedingungen in
[`LICENSE`](LICENSE) (§3) zu.

## Dokumentation und Support

FNK Swarm wird von **[FNK Tech](https://fnktech.com.br)** entwickelt und gepflegt:
Webentwicklung, AWS-Cloud und Netzwerkinfrastruktur.

Ein eigenes Portal für die offizielle Dokumentation und den Support von FNK Swarm ist **im Aufbau**.
Bis dahin:

- nutze die [GitHub Issues](https://github.com/FNK-Tech/fnk-swarm/issues) für Fehler und Ideen;
- kontaktiere FNK Tech über [fnktech.com.br](https://fnktech.com.br).

## Copyright und Lizenz

Copyright © 2026 **FNK Tech (Erick da Cruz Fanka)**. Alle Rechte vorbehalten.

FNK Swarm ist **Source-Available** (Quellcode einsehbar), nicht Open Source:

- **Du darfst** den Code lesen, klonen, auf GitHub forken sowie für deinen eigenen persönlichen
  oder internen Gebrauch nutzen und ändern.
- **Du darfst** Pull Requests an das offizielle Repository senden.
- **Du darfst nicht** weiterverbreiten, unterlizenzieren, weiterverkaufen, als kommerziellen Dienst
  hosten oder umbenannte bzw. abgeleitete Versionen veröffentlichen.

Die vollständigen Bedingungen stehen in [`LICENSE`](LICENSE) (auf Englisch).

FNK Swarm ist ein unabhängiges Projekt ohne Verbindung zu Anthropic, OpenAI, Google oder den anderen Autoren der
genannten Agenten; Marken gehören ihren Inhabern. Jeder Agent wird separat installiert und abgerechnet, zu seinen
eigenen Bedingungen.

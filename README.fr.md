<div align="center">

<a href="https://fnktech.com.br">
  <img src="assets/logo.svg" alt="Logo de FNK Swarm : une ruche de six cellules noires, les agents, autour d'une cellule orange avec une invite de terminal, l'Orchestrateur" width="160" height="160">
</a>

# FNK Swarm

**Un orchestrateur. Plusieurs agents. Un terminal.**

Une interface en terminal pour lancer et orchestrer des agents IA de programmation (Claude Code,
OpenCode, Codex, Gemini, Aider) en parallèle, directement dans le dossier de votre projet.<br>
Conçu par [FNK Tech](https://fnktech.com.br) · *do on-premises até a nuvem.*

![Python 3.12+](https://img.shields.io/badge/Python-3.12+-0C0E12?logo=python&logoColor=FFD43B)
![Linux | Windows | macOS](https://img.shields.io/badge/Linux_|_Windows_|_macOS-0C0E12?logo=gnometerminal&logoColor=FF9900)
![9 langues](https://img.shields.io/badge/9_langues-PT_·_EN_·_ES_·_FR_·_DE_·_RU_·_中文_·_日本語_·_한국어-0C0E12)
![Textual](https://img.shields.io/badge/Textual-TUI-0C0E12)
![Source-Available](https://img.shields.io/badge/licence-Source--Available-C2410C)

🌐 [Português](README.md) · [English](README.en.md) · [Español](README.es.md) · **Français** · [Deutsch](README.de.md) · [Русский](README.ru.md) · [中文](README.zh.md) · [日本語](README.ja.md) · [한국어](README.ko.md)

<img src="assets/screenshot.png" alt="FNK Swarm dans un terminal : l'Orchestrateur a réparti le travail entre deux instances et une troisième est encore en cours" width="900">

</div>

---

## Pourquoi FNK Swarm

- **Orchestrateur + instances.** Un Orchestrateur épinglé en haut de la barre latérale planifie le
  travail. Les instances exécutent chaque tâche en parallèle, chacune avec son propre agent et sa
  propre conversation.
- **Deux modes d'Orchestrateur :**
  - **Guidé (Guided) :** pour chaque tâche, il propose un nom d'instance et un prompt prêt à
    copier. Chaque prompt devient un bouton `[ Prompt N ]` que vous copiez d'un clic ou d'une touche.
  - **Autonome (Autonomous) :** il crée et supprime lui-même les instances avec `fnk-swarm new` et
    `fnk-swarm delete` ; dans Claude Code, seules les commandes de FNK Swarm lui sont autorisées.
- **Sans `tmux` ni PTY.** Chaque tâche lance le CLI de l'agent en mode non interactif, le prompt
  étant envoyé par stdin. Cela fonctionne de la même façon dans Windows Terminal, iTerm2, kitty,
  WezTerm ou n'importe quel terminal Linux. Claude Code garde le contexte entre les tâches
  (`--session-id` / `--resume`).
- **Interface Dark Tech adaptative.** Accent orange sur noir, avec trois points de rupture, de 44
  colonnes jusqu'aux écrans ultra-larges. La sortie des agents se sélectionne à la souris, avec des
  raccourcis pour copier les réponses et les prompts.
- **9 langues.** Português, English, Español, Français, Deutsch, Русский, 中文, 日本語 et 한국어, avec
  une mise en page correcte pour les caractères CJK à double largeur.
- **Zéro configuration.** Au premier lancement, il détecte le CLI d'agent installé (`claude`,
  `opencode`, `codex`, `gemini`, `aider`) et l'utilise. Les clés d'API restent dans votre environnement ou dans le
  `.env`, et FNK Swarm ne les écrit jamais sur le disque.

## Prérequis

- Au moins un CLI d'agent dans votre `PATH` :
  - [Claude Code](https://docs.claude.com/en/docs/claude-code), à jour (`claude update`)
  - [OpenCode](https://opencode.ai)
  - [Codex](https://github.com/openai/codex)
  - Gemini CLI ou Aider
- [uv](https://docs.astral.sh/uv/). Les installateurs ci-dessous s'en occupent, et il installe
  Python 3.12+ automatiquement.
- [Git](https://git-scm.com/downloads), pour l'installation et les worktrees. Sous Windows, Claude Code
  utilise aussi le Bash fourni avec Git for Windows.
- Sous Windows, utilisez [Windows Terminal](https://aka.ms/terminal). L'ancienne console affiche
  mal les blocs et les caractères CJK.

## Installation

### Option 1 : Installation rapide (une seule commande)

**Linux / macOS** (installe uv si besoin, puis FNK Swarm) :

```bash
curl -LsSf https://raw.githubusercontent.com/FNK-Tech/fnk-swarm/main/scripts/install.sh | sh
```

**Windows (PowerShell)** :

```powershell
powershell -ExecutionPolicy ByPass -c "irm https://raw.githubusercontent.com/FNK-Tech/fnk-swarm/main/scripts/install.ps1 | iex"
```

Vous avez déjà uv ou pipx ?

```bash
uv tool install git+https://github.com/FNK-Tech/fnk-swarm.git
# ou
pipx install git+https://github.com/FNK-Tech/fnk-swarm.git
```

Pour mettre à jour, relancez la même commande (`uv tool install --force ...` ou
`pipx upgrade fnk-swarm`).

### Option 2 : Cloner le dépôt

```bash
git clone https://github.com/FNK-Tech/fnk-swarm.git
cd fnk-swarm
uv tool install .              # commande globale `fnk-swarm` depuis ce clone
# ou, pendant que vous modifiez le code :
uv tool install --editable .   # les modifications s'appliquent sans réinstaller
```

Vérifiez l'installation depuis n'importe quel dossier :

```bash
fnk-swarm --version
```

> Si la commande est introuvable, ouvrez un nouveau terminal : l'installation de uv vient
> peut-être de mettre à jour votre `PATH`. Vous pouvez aussi lancer `uv tool update-shell`.

**Mises à jour :** installé par le script ou depuis `git+https`, FNK Swarm vérifie une fois par jour si le dépôt a un nouveau commit et affiche `↑ mise à jour` dans le pied de page. Lancez `fnk-swarm update`, puis `fnk-swarm stop` dans les dossiers ouverts pour changer de version (cela arrête leurs agents). Désactivable dans les Paramètres.

## Utilisation et raccourcis clavier

Ouvrez un terminal **dans le projet sur lequel les agents doivent travailler** et lancez :

```bash
cd ~/projets/mon-app
fnk-swarm
```

L'Orchestrateur s'exécute dans ce dossier. Dans un dépôt git, chaque instance travaille par défaut dans
son propre worktree, sur une branche `fnk/<nom>` ; à la création, vous pouvez choisir le dossier actuel.
Les modifications non commitées et les fichiers ignorés (comme `.env`) ne sont pas copiés.

Les variables d'environnement
sont chargées d'abord depuis `./.env`, puis depuis le `.env` global, dans le dossier de
configuration de FNK Swarm. Ce qui est déjà exporté dans votre shell est toujours prioritaire.

Pour mettre une instance en file d'attente depuis un script ou depuis l'Orchestrateur :

```bash
fnk-swarm new --name auth-api --prompt "Implémente la connexion JWT dans src/auth" [--agent claude] [--model haiku] [--full] [--main]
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

L'Orchestrateur utilise les mêmes commandes : `new` répond avec le numéro de l'instance, `send` lui donne une
autre tâche, `wait` attend la fin et rapporte le résultat, `result` affiche la dernière réponse et `cost`
additionne les tokens et le coût par session (seul Claude Code les fournit aujourd'hui). `--model haiku`
réduit le coût des tâches simples. Quand la limite d'utilisation est atteinte, l'instance
Claude se met en pause et reprend la même conversation à la réinitialisation, ou avec `resume`.

`wait` et `result` affichent aussi le dossier, la branche et les fichiers modifiés ; `wait --any` revient dès
qu'une instance termine. `merge` apporte les modifications d'une instance dans votre dossier, sans commit ; en cas
de conflit, rien ne change. Pour supprimer ensuite le worktree, utilisez git : `delete` garde les dossiers modifiés.

**Contexte léger.** Les sessions Claude Code démarrent avec seulement les fichiers, le shell, le web et les
instructions du projet, pour dépenser moins de tokens. Si une tâche a besoin de skills, de sous-agents ou de
serveurs MCP, choisissez le contexte complet en créant l'instance, ou utilisez `--full`. La valeur par défaut se
change dans les Paramètres.

Les instances sont numérotées dans la barre latérale, et vous pouvez citer ce numéro dans vos demandes.
`delete` agit sur l'app du dossier où il est lancé, et il conserve tout worktree
contenant du travail en attente. En mode Guidé, l'option d'envoi automatique des Paramètres permet à
l'Orchestrateur d'envoyer lui-même les messages aux instances, avec le texte complet à l'écran. Les étapes
de Claude Code (outils et fichiers) s'affichent en direct.

**Ce que les instances peuvent faire.** Elles travaillent sans terminal pour vous demander, donc le CLI refuse ce qui
exigerait une confirmation. Par défaut, Claude Code tourne dans son mode automatique, où un classificateur vérifie
chaque action (ou dans le mode que vous y avez déjà choisi), et Codex et Gemini peuvent modifier les fichiers du dossier
de l'instance. Dans les Paramètres, vous pouvez les limiter à la modification de fichiers ou n'autoriser que ce que
l'agent permet lui-même. Ce qui est refusé s'affiche à l'écran. Aucun agent n'est lancé avec l'option qui saute toutes
les confirmations.

**Arrière-plan (Linux, WSL et macOS).** `q`, `Ctrl+C` ou fermer la fenêtre ne fait que déconnecter le
terminal : l'Orchestrateur et les instances continuent de travailler. Lancez `fnk-swarm` dans le même
dossier pour revenir, avec l'historique et tout ce qui a été fait entre-temps. Une instance ne s'arrête
qu'avec `d` ou `delete` ; `fnk-swarm stop` arrête tout dans le dossier ; `fnk-swarm stop --all`, dans tous les dossiers, depuis n'importe où. Redémarrer l'ordinateur arrête tout
aussi. Sous Windows natif, fermer l'app arrête encore les agents. WSL éteint une distro inactive peu après
la fermeture de la dernière fenêtre : pour l'éviter, mettez `instanceIdleTimeout=-1` sous `[general]` et
`vmIdleTimeout=-1` sous `[wsl2]` dans `%UserProfile%\.wslconfig`, puis lancez `wsl --shutdown` une fois.

Le badge de l'en-tête indique le mode du clavier :

- **INSERT :** vous saisissez une tâche.
- **NORMAL :** les raccourcis à une touche fonctionnent.

| Touche | Action |
|---|---|
| `n` | Nouvelle instance : demande le nom, prérempli avec le prochain `instance N`, et l'agent (`Tab` pour changer de CLI) |
| `Ctrl+N` | Nouvelle instance depuis n'importe où, même pendant la saisie |
| `N` | Nouvelle instance avec nom (facultatif), prompt et agent |
| `i` / `Enter` | Commencer à saisir une tâche (INSERT) ; `Enter` envoie et `Ctrl+J` ajoute un saut de ligne ; `/` suggère des commandes et `@` des fichiers (flèches, `Tab` ou `Enter`) |
| `r` | Renommer l'instance active (l'agent garde son contexte) |
| `d` | Supprimer l'agent sélectionné (avec confirmation ; l'Orchestrateur reste) |
| `y` | Copier la dernière réponse complète |
| `1`–`9` | Copier le `[ Prompt N ]` de la dernière réponse |
| `Tab` | Changer d'onglet : Terminal → Diff → Paramètres |
| `Esc` | Quitter le champ de texte → arrêter l'agent en cours → revenir à la barre latérale |
| `Ctrl+PgDn` / `Ctrl+PgUp` (`Alt+↓` / `Alt+↑`) | Session suivante / précédente |
| `Ctrl+B` | Afficher ou masquer la barre latérale |
| `Ctrl+W` | `d` sur la session active : supprimer l'instance, avec confirmation |
| `,` | Paramètres : langue, couleur d'accent, couleur des réponses, agent par défaut, autorisations des instances, économie de tokens et Ponytail (moins de code) par agent, mode et prompt de l'Orchestrateur (`Ctrl+S` enregistre) |
| `?` | Aide |
| `q` / `Ctrl+Q` | Fermer l'écran ; les agents continuent en arrière-plan |

La copie utilise le protocole de presse-papiers du terminal (OSC 52). Windows Terminal, iTerm2,
kitty, WezTerm et la plupart des terminaux modernes le prennent en charge. Dans tmux, activez
`set -g set-clipboard on`.

## Où sont stockées vos données

| Quoi | Linux | macOS | Windows |
|---|---|---|---|
| Paramètres (`config.json`, `.env` global) | `~/.config/fnk-swarm` | `~/Library/Application Support/fnk-swarm` | `%LOCALAPPDATA%\fnk-swarm` |
| Données (file de spawn, historique) | `~/.local/share/fnk-swarm` | `~/Library/Application Support/fnk-swarm` | `%LOCALAPPDATA%\fnk-swarm` |

Vous pouvez changer les deux avec `FNK_SWARM_CONFIG_DIR` et `FNK_SWARM_DATA_DIR`.

FNK Swarm ne collecte ni n'envoie de données d'utilisation. La seule connexion qu'il ouvre est la vérification
quotidienne du dépôt, pour signaler une nouvelle version ; chaque agent suit la politique de son fournisseur.

## Contribuer

Les issues, forks et Pull Requests sont les bienvenus. Lisez [`CONTRIBUTING.md`](CONTRIBUTING.md)
pour préparer le projet, lancer `uv run pytest` et ouvrir une PR.

Les forks servent à contribuer en retour à `FNK-Tech/fnk-swarm`, pas à redistribuer. En envoyant
une Pull Request, une issue ou un patch, vous acceptez les conditions de contribution de
[`LICENSE`](LICENSE) (§3).

## Documentation et support

FNK Swarm est développé et maintenu par **[FNK Tech](https://fnktech.com.br)** : développement web,
cloud AWS et infrastructure réseau.

Un portail dédié à la documentation et au support officiel de FNK Swarm est **en construction**.
En attendant :

- utilisez les [Issues GitHub](https://github.com/FNK-Tech/fnk-swarm/issues) pour les bugs et les
  idées ;
- contactez FNK Tech sur [fnktech.com.br](https://fnktech.com.br).

## Copyright et licence

Copyright © 2026 **FNK Tech (Erick da Cruz Fanka)**. Tous droits réservés.

FNK Swarm est **source-available** (code source disponible), pas open source :

- **Vous pouvez** lire le code, le cloner, le forker sur GitHub, l'utiliser et le modifier pour
  votre usage personnel ou interne.
- **Vous pouvez** envoyer des Pull Requests au dépôt officiel.
- **Vous ne pouvez pas** le redistribuer, le sous-licencier, le revendre, l'héberger comme service
  commercial ni publier des versions renommées ou dérivées.

Les conditions complètes sont dans [`LICENSE`](LICENSE) (en anglais).

FNK Swarm est un projet indépendant, sans lien avec Anthropic, OpenAI, Google ni les autres auteurs des agents cités ;
les marques appartiennent à leurs propriétaires. Chaque agent est installé et facturé à part, selon ses propres
conditions.

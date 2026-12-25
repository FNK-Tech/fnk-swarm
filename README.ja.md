<div align="center">

<a href="https://fnktech.com.br">
  <img src="assets/logo.svg" alt="FNK Swarm のロゴ：エージェントを表す 6 つの黒いセルが、ターミナルのプロンプトが入ったオレンジのセル（オーケストレーター）を囲む蜂の巣" width="160" height="160">
</a>

# FNK Swarm

**オーケストレーターはひとつ。エージェントはたくさん。ターミナルはひとつ。**

AI コーディングエージェント（Claude Code、OpenCode、Codex、Gemini、Aider）を、プロジェクトの
フォルダーでそのまま並列に実行・オーケストレーションするターミナル UI です。<br>
開発：[FNK Tech](https://fnktech.com.br) · *do on-premises até a nuvem.*

![Python 3.12+](https://img.shields.io/badge/Python-3.12+-0C0E12?logo=python&logoColor=FFD43B)
![Linux | Windows | macOS](https://img.shields.io/badge/Linux_|_Windows_|_macOS-0C0E12?logo=gnometerminal&logoColor=FF9900)
![9 言語](https://img.shields.io/badge/9_言語-PT_·_EN_·_ES_·_FR_·_DE_·_RU_·_中文_·_日本語_·_한국어-0C0E12)
![Textual](https://img.shields.io/badge/Textual-TUI-0C0E12)
![Source-Available](https://img.shields.io/badge/ライセンス-Source--Available-C2410C)

🌐 [Português](README.md) · [English](README.en.md) · [Español](README.es.md) · [Français](README.fr.md) · [Deutsch](README.de.md) · [Русский](README.ru.md) · [中文](README.zh.md) · **日本語** · [한국어](README.ko.md)

<img src="assets/screenshot.png" alt="ターミナルで動く FNK Swarm：オーケストレーターが作業を 2 つのインスタンスに分け、3 つ目はまだ実行中" width="900">

</div>

---

## FNK Swarm の特長

- **オーケストレーター + インスタンス。** サイドバーの一番上に固定されたオーケストレーターが作業を
  計画し、各インスタンスがタスクを並列に実行します。インスタンスごとにエージェントと会話が独立
  しています。
- **2 つのオーケストレーターモード：**
  - **ガイド（Guided）：** タスクごとにインスタンス名と、そのまま使えるプロンプトを提案します。
    各プロンプトは `[ Prompt N ]` ボタンになり、クリックかキーひとつでコピーできます。
  - **自律（Autonomous）：** `fnk-swarm new` と `fnk-swarm delete` で自らインスタンスを作成・削除します。
    Claude Code で許可されるのは FNK Swarm のコマンドだけです。
- **`tmux` も PTY も不要。** 各タスクはエージェント CLI を非対話モードで実行し、プロンプトは
  stdin で渡します。Windows Terminal、iTerm2、kitty、WezTerm、どの Linux ターミナルでも同じように
  動きます。Claude Code はタスク間でコンテキストを保持します（`--session-id` / `--resume`）。
- **レスポンシブな Dark Tech UI。** 黒地にオレンジのアクセント。44 桁からウルトラワイドまで、
  3 つのブレークポイントで切り替わります。エージェントの出力はマウスで選択でき、返信や
  プロンプトをコピーするショートカットもあります。
- **9 言語。** Português、English、Español、Français、Deutsch、Русский、中文、日本語、한국어 に
  対応し、全角の CJK 文字も正しくレイアウトします。
- **設定不要。** 初回起動時にインストール済みのエージェント CLI（`claude`、`opencode`、`codex`、`gemini`、`aider`）を
  検出して使います。API キーは環境変数か `.env` に置いたままで、FNK Swarm がディスクに書き込む
  ことはありません。

## 必要なもの

- `PATH` 上にエージェント CLI が少なくとも 1 つ：
  - [Claude Code](https://docs.claude.com/en/docs/claude-code)、最新の状態で（`claude update`）
  - [OpenCode](https://opencode.ai)
  - [Codex](https://github.com/openai/codex)
  - Gemini CLI または Aider
- [uv](https://docs.astral.sh/uv/)。下のインストーラーが用意してくれます。Python 3.12+ も uv が
  自動でインストールします。
- [Git](https://git-scm.com/downloads)。インストールと worktree に使います。Windows では、Claude Code が
  Git for Windows 付属の Bash も使います。
- Windows では [Windows Terminal](https://aka.ms/terminal) を使ってください。古いコンソールでは
  ブロック文字や CJK 文字が正しく表示されません。

## インストール

### 方法 1：クイックインストール（コマンド 1 行）

**Linux / macOS**（必要なら uv を入れてから FNK Swarm をインストール）：

```bash
curl -LsSf https://raw.githubusercontent.com/FNK-Tech/fnk-swarm/main/scripts/install.sh | sh
```

**Windows（PowerShell）**：

```powershell
powershell -ExecutionPolicy ByPass -c "irm https://raw.githubusercontent.com/FNK-Tech/fnk-swarm/main/scripts/install.ps1 | iex"
```

uv か pipx がすでにある場合：

```bash
uv tool install git+https://github.com/FNK-Tech/fnk-swarm.git
# または
pipx install git+https://github.com/FNK-Tech/fnk-swarm.git
```

更新するときも同じコマンドを実行します（`uv tool install --force ...` または
`pipx upgrade fnk-swarm`）。

### 方法 2：リポジトリをクローン

```bash
git clone https://github.com/FNK-Tech/fnk-swarm.git
cd fnk-swarm
uv tool install .              # このクローンからグローバルコマンド `fnk-swarm` をインストール
# または、コードを編集しながら使うなら：
uv tool install --editable .   # 再インストールなしで変更が反映される
```

どのフォルダーからでもインストールを確認できます：

```bash
fnk-swarm --version
```

> コマンドが見つからない場合は、新しいターミナルを開いてください。uv のインストールで `PATH` が
> 更新されたばかりの可能性があります。`uv tool update-shell` を実行する方法もあります。

**アップデート：** スクリプトまたは `git+https` でインストールした場合、FNK Swarm は 1 日 1 回リポジトリに新しいコミットがあるか確認し、フッターに `↑ 更新あり` を表示します。`fnk-swarm update` を実行し、続けて開いているフォルダーで `fnk-swarm stop` を実行するとバージョンが切り替わります（そのエージェントは終了します）。設定でオフにできます。

## 使い方とキーボードショートカット

**エージェントに作業させたいプロジェクト**でターミナルを開き、次を実行します：

```bash
cd ~/projects/my-app
fnk-swarm
```

オーケストレーターはこのフォルダーで動きます。git リポジトリでは、各インスタンスは既定で専用の worktree
（`fnk/<名前>` ブランチ）で作業します。作成時に現在のフォルダーも選べます。未コミットの変更や無視された
ファイル（`.env` など）は worktree に入りません。

環境変数はまず `./.env` から、
次に FNK Swarm の設定フォルダーにあるグローバルな `.env` から読み込みます。シェルですでに
エクスポートされている値が常に優先されます。

スクリプトやオーケストレーターからインスタンスをキューに入れるには：

```bash
fnk-swarm new --name auth-api --prompt "src/auth に JWT ログインを実装して" [--agent claude] [--model haiku] [--full] [--main]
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

オーケストレーターも同じコマンドを使います。`new` はインスタンス番号を返し、`send` は次のタスクを渡し、`wait` は完了を
待って結果を返し、`result` は最後の回答を表示し、`cost` はセッションごとのトークンと費用を合計します（現在は Claude Code
のみ対応）。`--model haiku` は単純なタスクの費用を下げます。使用量の上限に達すると Claude のインスタンスは
一時停止し、解除後（または `resume` で）同じ会話を再開します。

`wait` と `result` はフォルダー、ブランチ、変更されたファイルも表示し、`wait --any` は 1 つのインスタンスが終わると
すぐに戻ります。`merge` はインスタンスの変更をコミットせずにあなたのフォルダーへ取り込み、競合があれば何も変更しません。
その後の worktree の削除には git を使ってください。`delete` は変更のあるフォルダーを残します。

**軽量コンテキスト。** Claude Code のセッションは、トークンを節約するため、ファイル、シェル、Web、プロジェクトの指示だけで
始まります。スキル、サブエージェント、MCP サーバーが必要なタスクでは、インスタンスの作成時に完全なコンテキストを選ぶか、
`--full` を使ってください。既定値は設定で変更できます。

インスタンスにはサイドバーで番号が付き、依頼の中で番号を指定できます。`delete` は実行した
フォルダーのアプリに対して動作し、未完了の作業がある worktree は残します。ガイドモードでは、設定の
自動送信オプションにより、オーケストレーターが自らインスタンスへメッセージを送り、全文を画面に表示します。
Claude Code の手順（ツールとファイル）はリアルタイムで表示されます。

**インスタンスができること。** インスタンスには確認を求める端末がないため、確認が必要な操作は CLI が拒否します。既定では、
Claude Code は分類器が各操作を確認する自動モード（または Claude Code ですでに選んだモード）で動き、Codex と Gemini は
インスタンスのフォルダー内のファイルを編集できます。設定では、ファイル編集だけに制限したり、エージェント自身が許可する
操作だけにしたりできます。拒否された操作は画面に表示されます。すべての確認を省くオプションでエージェントを起動することは
ありません。

**バックグラウンド（Linux、WSL、macOS）。** `q`、`Ctrl+C`、ウィンドウを閉じる操作は端末を切り離すだけで、
オーケストレーターとインスタンスは作業を続けます。同じフォルダーで `fnk-swarm` を実行すると、履歴と閉じている間の
作業内容を含めて戻れます。インスタンスが終了するのは `d` か `delete` だけです。`fnk-swarm stop` はそのフォルダーの
すべてを、`fnk-swarm stop --all` はどこからでも全フォルダーのすべてを終了します。再起動でも終了します。ネイティブの Windows では、アプリを閉じるとエージェントも終了します。WSL は
最後のウィンドウを閉じるとまもなくアイドル状態のディストリビューションを停止します。避けるには
`%UserProfile%\.wslconfig` の `[general]` に `instanceIdleTimeout=-1`、`[wsl2]` に `vmIdleTimeout=-1` を設定し、
`wsl --shutdown` を一度実行してください。

ヘッダーのバッジにキーボードモードが表示されます：

- **INSERT：** タスクを入力中です。
- **NORMAL：** 1 キーのショートカットが使えます。

| キー | 動作 |
|---|---|
| `n` | 新しいインスタンス：次の `instance N` が入力済みの名前入力を表示（`Tab` でエージェントを選択） |
| `Ctrl+N` | どこからでも新しいインスタンス（入力中でも可） |
| `N` | 名前（任意）、プロンプト、エージェントを指定して新しいインスタンス |
| `i` / `Enter` | タスクの入力を始める（INSERT）。`Enter` で送信、`Ctrl+J` で改行。`/` でコマンド、`@` でファイルを候補表示（矢印キー、`Tab` または `Enter`） |
| `r` | アクティブなインスタンスの名前を変更（エージェントはコンテキストを保持） |
| `d` | 選択したエージェントを削除（確認あり。オーケストレーターは削除不可） |
| `y` | 最後の返信をまるごとコピー |
| `1`–`9` | 最後の返信の `[ Prompt N ]` をコピー |
| `Tab` | タブを切り替え：Terminal → Diff → 設定 |
| `Esc` | テキスト欄から出る → 実行中のエージェントを停止 → サイドバーに戻る |
| `Ctrl+PgDn` / `Ctrl+PgUp`（`Alt+↓` / `Alt+↑`） | 次 / 前のセッション |
| `Ctrl+B` | サイドバーの表示・非表示 |
| `Ctrl+W` | アクティブなセッションに `d`：確認してインスタンスを削除 |
| `,` | 設定：言語、アクセントカラー、返信の色、既定のエージェント、インスタンスの権限、エージェントごとのトークン節約と Ponytail（最小のコード）、オーケストレーターのモードとプロンプト（`Ctrl+S` で保存） |
| `?` | ヘルプ |
| `q` / `Ctrl+Q` | 画面を閉じる。エージェントはバックグラウンドで継続 |

コピーにはターミナルのクリップボードプロトコル（OSC 52）を使います。Windows Terminal、iTerm2、
kitty、WezTerm など、ほとんどのモダンなターミナルが対応しています。tmux では
`set -g set-clipboard on` を有効にしてください。

## データの保存場所

| 内容 | Linux | macOS | Windows |
|---|---|---|---|
| 設定（`config.json`、グローバル `.env`） | `~/.config/fnk-swarm` | `~/Library/Application Support/fnk-swarm` | `%LOCALAPPDATA%\fnk-swarm` |
| データ（spawn キュー、履歴） | `~/.local/share/fnk-swarm` | `~/Library/Application Support/fnk-swarm` | `%LOCALAPPDATA%\fnk-swarm` |

どちらも `FNK_SWARM_CONFIG_DIR` と `FNK_SWARM_DATA_DIR` で変更できます。

FNK Swarm は利用データを収集も送信もしません。行う通信は、新しいバージョンを知らせるための 1 日 1 回のリポジトリ確認だけ
です。各エージェントには提供元のポリシーが適用されます。

## コントリビュート

Issue、フォーク、Pull Request を歓迎します。プロジェクトの準備、`uv run pytest` の実行、PR の
作り方は [`CONTRIBUTING.md`](CONTRIBUTING.md) を読んでください。

フォークは `FNK-Tech/fnk-swarm` に貢献を戻すためのもので、再配布のためのものではありません。
Pull Request、Issue、パッチを送ると、[`LICENSE`](LICENSE) の貢献条件（第 3 条）に同意したことに
なります。

## ドキュメントとサポート

FNK Swarm は **[FNK Tech](https://fnktech.com.br)** が開発・保守しています（Web 開発、AWS
クラウド、ネットワークインフラ）。

FNK Swarm 専用の公式ドキュメント・サポートポータルは**準備中**です。それまでは：

- バグやアイデアは [GitHub Issues](https://github.com/FNK-Tech/fnk-swarm/issues) へ；
- FNK Tech への連絡は [fnktech.com.br](https://fnktech.com.br) から。

## 著作権とライセンス

Copyright © 2026 **FNK Tech (Erick da Cruz Fanka)**. All Rights Reserved.

FNK Swarm は **source-available**（ソースコード公開）であり、オープンソースではありません：

- コードを読む、クローンする、GitHub でフォークする、個人または社内の用途で使い改変することが
  **できます**。
- 公式リポジトリに Pull Request を送ることが**できます**。
- 再配布、サブライセンス、再販売、商用サービスとしての提供、名前を変えた版や派生版の公開は
  **できません**。

全文は [`LICENSE`](LICENSE)（英語）にあります。

FNK Swarm は独立したプロジェクトで、Anthropic、OpenAI、Google、および記載したその他のエージェントの作者とは関係ありません。
商標は各所有者に帰属します。各エージェントは個別にインストールし、それぞれの条件と料金で利用します。

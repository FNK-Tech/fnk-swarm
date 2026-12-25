<div align="center">

<a href="https://fnktech.com.br">
  <img src="assets/logo.svg" alt="FNK Swarm 标志：蜂巢，六个黑色单元代表智能体，围绕着带终端提示符的橙色单元，即编排器" width="160" height="160">
</a>

# FNK Swarm

**一个编排器。多个智能体。一个终端。**

在你的项目文件夹中，用一个终端界面并行运行和编排 AI 编程智能体（Claude Code、OpenCode、Codex、
Gemini、Aider）。<br>
由 [FNK Tech](https://fnktech.com.br) 打造 · *do on-premises até a nuvem.*

![Python 3.12+](https://img.shields.io/badge/Python-3.12+-0C0E12?logo=python&logoColor=FFD43B)
![Linux | Windows | macOS](https://img.shields.io/badge/Linux_|_Windows_|_macOS-0C0E12?logo=gnometerminal&logoColor=FF9900)
![9 种语言](https://img.shields.io/badge/9_种语言-PT_·_EN_·_ES_·_FR_·_DE_·_RU_·_中文_·_日本語_·_한국어-0C0E12)
![Textual](https://img.shields.io/badge/Textual-TUI-0C0E12)
![Source-Available](https://img.shields.io/badge/许可证-Source--Available-C2410C)

🌐 [Português](README.md) · [English](README.en.md) · [Español](README.es.md) · [Français](README.fr.md) · [Deutsch](README.de.md) · [Русский](README.ru.md) · **中文** · [日本語](README.ja.md) · [한국어](README.ko.md)

<img src="assets/screenshot.png" alt="终端中的 FNK Swarm：编排器把工作分给了两个实例，第三个实例仍在运行" width="900">

</div>

---

## 为什么选择 FNK Swarm

- **编排器 + 实例。** 固定在侧边栏顶部的编排器负责规划工作，各个实例并行执行任务，每个实例都有
  自己的智能体和自己的对话。
- **两种编排器模式：**
  - **引导模式（Guided）：** 为每个任务建议实例名称和可直接复制的提示词。每个提示词都会变成一个
    `[ Prompt N ]` 按钮，点一下或按一个键即可复制。
  - **自主模式（Autonomous）：** 它通过 `fnk-swarm new` 和 `fnk-swarm delete` 自己创建和删除实例；
    在 Claude Code 中，只为它放行 FNK Swarm 的命令。
- **不需要 `tmux`，也不需要 PTY。** 每个任务都以非交互模式运行智能体 CLI，提示词通过 stdin
  传入。在 Windows Terminal、iTerm2、kitty、WezTerm 或任何 Linux 终端中表现一致。Claude Code
  会在任务之间保留上下文（`--session-id` / `--resume`）。
- **响应式 Dark Tech 界面。** 黑底橙色强调色，三个断点，从 44 列到超宽屏都能适配。智能体的输出
  可以用鼠标选择，还有复制回复和提示词的快捷键。
- **9 种语言。** Português、English、Español、Français、Deutsch、Русский、中文、日本語 和
  한국어，CJK 双宽字符排版正确。
- **零配置。** 首次运行时会检测已安装的智能体 CLI（`claude`、`opencode`、`codex`、`gemini`、`aider`）并直接使用。
  API 密钥保存在你的环境变量或 `.env` 中，FNK Swarm 从不把它们写入磁盘。

## 环境要求

- `PATH` 中至少有一个智能体 CLI：
  - [Claude Code](https://docs.claude.com/en/docs/claude-code)，保持最新版本（`claude update`）
  - [OpenCode](https://opencode.ai)
  - [Codex](https://github.com/openai/codex)
  - Gemini CLI 或 Aider
- [uv](https://docs.astral.sh/uv/)。下面的安装脚本会帮你装好，它也会自动安装 Python 3.12+。
- [Git](https://git-scm.com/downloads)，用于安装和 worktree。在 Windows 上，Claude Code 还会使用 Git for Windows
  自带的 Bash。
- 在 Windows 上请使用 [Windows Terminal](https://aka.ms/terminal)。旧版控制台无法正确显示方块
  字符和 CJK 字符。

## 安装

### 方式一：快速安装（一行命令）

**Linux / macOS**（需要时先安装 uv，再安装 FNK Swarm）：

```bash
curl -LsSf https://raw.githubusercontent.com/FNK-Tech/fnk-swarm/main/scripts/install.sh | sh
```

**Windows（PowerShell）**：

```powershell
powershell -ExecutionPolicy ByPass -c "irm https://raw.githubusercontent.com/FNK-Tech/fnk-swarm/main/scripts/install.ps1 | iex"
```

已经装好 uv 或 pipx？

```bash
uv tool install git+https://github.com/FNK-Tech/fnk-swarm.git
# 或
pipx install git+https://github.com/FNK-Tech/fnk-swarm.git
```

更新时运行同一条命令（`uv tool install --force ...` 或 `pipx upgrade fnk-swarm`）。

### 方式二：克隆仓库

```bash
git clone https://github.com/FNK-Tech/fnk-swarm.git
cd fnk-swarm
uv tool install .              # 从这个克隆安装全局命令 `fnk-swarm`
# 或者，在修改代码时：
uv tool install --editable .   # 修改代码后无需重新安装
```

在任意文件夹中检查安装：

```bash
fnk-swarm --version
```

> 如果找不到命令，请打开一个新终端：安装 uv 时可能刚刚更新了你的 `PATH`。也可以运行
> `uv tool update-shell`。

**更新：** 通过脚本或 `git+https` 安装时，FNK Swarm 每天检查一次仓库是否有新提交，并在底栏显示 `↑ 可更新`。运行 `fnk-swarm update`，再在已打开的文件夹中运行 `fnk-swarm stop` 以切换版本（会结束其中的智能体）。可在设置中关闭。

## 使用方法与快捷键

在**希望智能体工作的项目**中打开终端，然后运行：

```bash
cd ~/projects/my-app
fnk-swarm
```

编排器在这个文件夹中运行。在 git 仓库中，每个实例默认在自己的 worktree 中工作，使用 `fnk/<名称>` 分支；
创建时也可以选择当前文件夹。未提交的更改和被忽略的文件（如 `.env`）不会进入 worktree。

环境变量先从 `./.env` 加载，再从 FNK Swarm 配置文件夹中的
全局 `.env` 加载。shell 中已经导出的变量始终优先。

从脚本或编排器中排队创建一个实例：

```bash
fnk-swarm new --name auth-api --prompt "在 src/auth 中实现 JWT 登录" [--agent claude] [--model haiku] [--full] [--main]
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

编排器使用同样的命令：`new` 返回实例编号，`send` 给它新任务，`wait` 等待完成并带回结果，`result` 显示最后一次回答，
`cost` 按会话汇总 token 和费用（目前只有 Claude Code 提供）。`--model haiku` 可降低简单任务的成本。
用量限制耗尽时，Claude 实例会暂停，并在重置后（或用 `resume`）继续同一对话。

`wait` 和 `result` 还会显示文件夹、分支和已更改的文件；`wait --any` 在任一实例完成时立即返回。`merge` 把实例的更改
带到你的文件夹，不提交；如有冲突，则不做任何更改。之后要删除 worktree，请使用 git：`delete` 会保留有更改的文件夹。

**精简上下文。** Claude Code 会话启动时只带文件、shell、网络和项目说明，以减少 token 消耗。如果任务需要技能、子智能体或
MCP 服务器，请在创建实例时选择完整上下文，或使用 `--full`。默认值可在设置中更改。

实例在侧边栏中有编号，你可以在请求中引用编号。`delete` 作用于运行它的文件夹中的应用，
并会保留仍有未完成工作的 worktree。在引导模式下，设置中的自动发送选项可让编排器自行向实例发送消息，
并在屏幕上显示完整内容。Claude Code 的步骤（工具和文件）会实时显示。

**实例可以做什么。** 实例工作时没有可以询问你的终端，因此 CLI 会拒绝需要确认的操作。默认情况下，Claude Code 以其自动模式
运行，由分类器审查每个操作（或使用你已在其中选择的模式）；Codex 和 Gemini 可以编辑实例文件夹中的文件。你可以在设置中将其
限制为仅编辑文件，或只允许智能体自身许可的操作。被拒绝的操作会显示在屏幕上。任何智能体都不会以跳过所有确认的选项启动。

**后台运行（Linux、WSL 和 macOS）。** `q`、`Ctrl+C` 或关闭窗口只会断开终端：编排器和实例会继续工作。在同一文件夹
运行 `fnk-swarm` 即可返回，历史记录和关闭期间完成的内容都在。只有 `d` 或 `delete` 会结束实例；`fnk-swarm stop`
会结束该文件夹中的一切，`fnk-swarm stop --all` 可在任意位置结束所有文件夹中的一切。重启电脑也会结束。在原生 Windows 上，关闭应用仍会结束智能体。WSL 会在最后一个窗口关闭后
不久关闭空闲的发行版：如需避免，请在 `%UserProfile%\.wslconfig` 的 `[general]` 下设置 `instanceIdleTimeout=-1`，
在 `[wsl2]` 下设置 `vmIdleTimeout=-1`，然后运行一次 `wsl --shutdown`。

标题栏中的徽标显示键盘模式：

- **INSERT：** 你正在输入任务。
- **NORMAL：** 单键快捷键可用。

| 按键 | 操作 |
|---|---|
| `n` | 新建实例：询问名称，并预填下一个 `instance N`，并可选择智能体（按 `Tab` 切换 CLI） |
| `Ctrl+N` | 在任何地方新建实例，输入时也可以 |
| `N` | 带名称（可选）、提示词和智能体新建实例 |
| `i` / `Enter` | 开始输入任务（INSERT）；`Enter` 发送，`Ctrl+J` 换行；`/` 提示命令，`@` 提示文件（方向键、`Tab` 或 `Enter`） |
| `r` | 重命名当前实例（智能体保留上下文） |
| `d` | 删除所选智能体（需确认；编排器不可删除） |
| `y` | 复制最后一条完整回复 |
| `1`–`9` | 复制最后一条回复中的 `[ Prompt N ]` |
| `Tab` | 切换标签页：Terminal → Diff → 设置 |
| `Esc` | 离开文本框 → 停止正在运行的智能体 → 返回侧边栏 |
| `Ctrl+PgDn` / `Ctrl+PgUp`（`Alt+↓` / `Alt+↑`） | 下一个 / 上一个会话 |
| `Ctrl+B` | 显示或隐藏侧边栏 |
| `Ctrl+W` | 对当前会话执行 `d`：确认后删除实例 |
| `,` | 设置：语言、强调色、回复颜色、默认智能体、实例权限、按智能体节省 token 和 Ponytail（更少代码）、编排器模式和提示词（`Ctrl+S` 保存） |
| `?` | 帮助 |
| `q` / `Ctrl+Q` | 关闭界面；智能体继续在后台运行 |

复制功能使用终端剪贴板协议（OSC 52）。Windows Terminal、iTerm2、kitty、WezTerm 和大多数现代
终端都支持。在 tmux 中请启用 `set -g set-clipboard on`。

## 数据存放位置

| 内容 | Linux | macOS | Windows |
|---|---|---|---|
| 设置（`config.json`、全局 `.env`） | `~/.config/fnk-swarm` | `~/Library/Application Support/fnk-swarm` | `%LOCALAPPDATA%\fnk-swarm` |
| 数据（spawn 队列、历史记录） | `~/.local/share/fnk-swarm` | `~/Library/Application Support/fnk-swarm` | `%LOCALAPPDATA%\fnk-swarm` |

两者都可以通过 `FNK_SWARM_CONFIG_DIR` 和 `FNK_SWARM_DATA_DIR` 修改。

FNK Swarm 不收集也不发送使用数据。它唯一的网络连接是每天检查仓库是否有新版本；各智能体遵循其供应商的政策。

## 参与贡献

欢迎提交 Issue、Fork 和 Pull Request。请阅读 [`CONTRIBUTING.md`](CONTRIBUTING.md)，了解如何准备
项目、运行 `uv run pytest` 并提交 PR。

Fork 仅用于向 `FNK-Tech/fnk-swarm` 回馈贡献，不得用于再分发。提交 Pull Request、Issue 或补丁，
即表示你同意 [`LICENSE`](LICENSE) 中的贡献条款（第 3 条）。

## 文档与支持

FNK Swarm 由 **[FNK Tech](https://fnktech.com.br)** 开发和维护，业务涵盖网站开发、AWS 云和网络
基础设施。

FNK Swarm 官方文档与支持门户**正在建设中**。在此之前：

- 请通过 [GitHub Issues](https://github.com/FNK-Tech/fnk-swarm/issues) 报告问题和提出想法；
- 通过 [fnktech.com.br](https://fnktech.com.br) 联系 FNK Tech。

## 版权与许可

Copyright © 2026 **FNK Tech (Erick da Cruz Fanka)**。保留所有权利。

FNK Swarm 是 **source-available**（源码可见），不是开源软件：

- **你可以** 阅读代码、克隆仓库、在 GitHub 上 Fork，并在个人或内部范围内使用和修改。
- **你可以** 向官方仓库提交 Pull Request。
- **你不可以** 再分发、再许可、转售、作为商业服务托管，或发布改名或衍生版本。

完整条款见 [`LICENSE`](LICENSE)（英文）。

FNK Swarm 是独立项目，与 Anthropic、OpenAI、Google 及文中提到的其他智能体的作者均无关联；商标归各自所有者所有。每个智能体
需单独安装和付费，并遵循其自身条款。

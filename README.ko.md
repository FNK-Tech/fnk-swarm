<div align="center">

<a href="https://fnktech.com.br">
  <img src="assets/logo.svg" alt="FNK Swarm 로고: 에이전트를 나타내는 검은색 셀 6개가 터미널 프롬프트가 있는 주황색 셀(오케스트레이터)을 둘러싼 벌집" width="160" height="160">
</a>

# FNK Swarm

**오케스트레이터는 하나. 에이전트는 여럿. 터미널은 하나.**

AI 코딩 에이전트(Claude Code, OpenCode, Codex, Gemini, Aider)를 프로젝트 폴더에서 바로 병렬로
실행하고 오케스트레이션하는 터미널 UI입니다.<br>
제작: [FNK Tech](https://fnktech.com.br) · *do on-premises até a nuvem.*

![Python 3.12+](https://img.shields.io/badge/Python-3.12+-0C0E12?logo=python&logoColor=FFD43B)
![Linux | Windows | macOS](https://img.shields.io/badge/Linux_|_Windows_|_macOS-0C0E12?logo=gnometerminal&logoColor=FF9900)
![9개 언어](https://img.shields.io/badge/9개_언어-PT_·_EN_·_ES_·_FR_·_DE_·_RU_·_中文_·_日本語_·_한국어-0C0E12)
![Textual](https://img.shields.io/badge/Textual-TUI-0C0E12)
![Source-Available](https://img.shields.io/badge/라이선스-Source--Available-C2410C)

🌐 [Português](README.md) · [English](README.en.md) · [Español](README.es.md) · [Français](README.fr.md) · [Deutsch](README.de.md) · [Русский](README.ru.md) · [中文](README.zh.md) · [日本語](README.ja.md) · **한국어**

<img src="assets/screenshot.png" alt="터미널에서 실행 중인 FNK Swarm: 오케스트레이터가 작업을 두 인스턴스에 나눴고, 세 번째 인스턴스는 아직 실행 중" width="900">

</div>

---

## FNK Swarm을 쓰는 이유

- **오케스트레이터 + 인스턴스.** 사이드바 맨 위에 고정된 오케스트레이터가 작업을 계획하고,
  인스턴스들이 각 작업을 병렬로 실행합니다. 인스턴스마다 에이전트와 대화가 따로 있습니다.
- **두 가지 오케스트레이터 모드:**
  - **가이드(Guided):** 작업마다 인스턴스 이름과 바로 쓸 수 있는 프롬프트를 제안합니다. 각
    프롬프트는 `[ Prompt N ]` 버튼이 되어 클릭 한 번이나 키 하나로 복사할 수 있습니다.
  - **자율(Autonomous):** `fnk-swarm new`와 `fnk-swarm delete`로 직접 인스턴스를 만들고 삭제합니다.
    Claude Code에서는 FNK Swarm 명령만 허용됩니다.
- **`tmux`도 PTY도 필요 없음.** 각 작업은 에이전트 CLI를 비대화형 모드로 실행하고, 프롬프트는
  stdin으로 전달합니다. Windows Terminal, iTerm2, kitty, WezTerm, 어떤 Linux 터미널에서도 똑같이
  동작합니다. Claude Code는 작업 사이에 컨텍스트를 유지합니다(`--session-id` / `--resume`).
- **반응형 Dark Tech UI.** 검은 바탕에 주황색 강조색, 44열부터 울트라와이드까지 세 단계
  브레이크포인트를 지원합니다. 에이전트 출력은 마우스로 선택할 수 있고, 답변과 프롬프트를
  복사하는 단축키도 있습니다.
- **9개 언어.** Português, English, Español, Français, Deutsch, Русский, 中文, 日本語, 한국어를
  지원하며, 전각 CJK 문자도 올바르게 배치합니다.
- **설정 불필요.** 처음 실행하면 설치된 에이전트 CLI(`claude`, `opencode`, `codex`, `gemini`, `aider`)를 감지해
  사용합니다. API 키는 환경 변수나 `.env`에 그대로 두며, FNK Swarm은 이를 디스크에 쓰지 않습니다.

## 요구 사항

- `PATH`에 에이전트 CLI가 하나 이상:
  - [Claude Code](https://docs.claude.com/en/docs/claude-code), 최신 버전 (`claude update`)
  - [OpenCode](https://opencode.ai)
  - [Codex](https://github.com/openai/codex)
  - Gemini CLI 또는 Aider
- [uv](https://docs.astral.sh/uv/). 아래 설치 스크립트가 알아서 준비하며, Python 3.12+도 uv가
  자동으로 설치합니다.
- [Git](https://git-scm.com/downloads): 설치와 worktree에 필요합니다. Windows에서는 Claude Code가
  Git for Windows에 포함된 Bash도 사용합니다.
- Windows에서는 [Windows Terminal](https://aka.ms/terminal)을 사용하세요. 기존 콘솔은 블록
  문자와 CJK 문자를 제대로 표시하지 못합니다.

## 설치

### 방법 1: 빠른 설치(명령 한 줄)

**Linux / macOS**(필요하면 uv를 설치한 뒤 FNK Swarm 설치):

```bash
curl -LsSf https://raw.githubusercontent.com/FNK-Tech/fnk-swarm/main/scripts/install.sh | sh
```

**Windows(PowerShell)**:

```powershell
powershell -ExecutionPolicy ByPass -c "irm https://raw.githubusercontent.com/FNK-Tech/fnk-swarm/main/scripts/install.ps1 | iex"
```

이미 uv나 pipx가 있다면:

```bash
uv tool install git+https://github.com/FNK-Tech/fnk-swarm.git
# 또는
pipx install git+https://github.com/FNK-Tech/fnk-swarm.git
```

업데이트할 때도 같은 명령을 실행합니다(`uv tool install --force ...` 또는
`pipx upgrade fnk-swarm`).

### 방법 2: 저장소 복제

```bash
git clone https://github.com/FNK-Tech/fnk-swarm.git
cd fnk-swarm
uv tool install .              # 이 복제본에서 전역 명령 `fnk-swarm` 설치
# 또는 코드를 수정하면서 쓸 때:
uv tool install --editable .   # 다시 설치하지 않아도 변경 사항이 반영됨
```

아무 폴더에서나 설치를 확인하세요:

```bash
fnk-swarm --version
```

> 명령을 찾을 수 없다면 새 터미널을 여세요. uv를 설치하면서 `PATH`가 방금 바뀌었을 수 있습니다.
> `uv tool update-shell`을 실행해도 됩니다.

**업데이트:** 스크립트나 `git+https`로 설치하면 FNK Swarm이 하루에 한 번 저장소에 새 커밋이 있는지 확인하고 하단 바에 `↑ 업데이트`를 표시합니다. `fnk-swarm update`를 실행한 뒤 열려 있는 폴더에서 `fnk-swarm stop`을 실행하면 버전이 바뀝니다(해당 에이전트는 종료됩니다). 설정에서 끌 수 있습니다.

## 사용법과 키보드 단축키

**에이전트가 작업할 프로젝트**에서 터미널을 열고 다음을 실행합니다:

```bash
cd ~/projects/my-app
fnk-swarm
```

오케스트레이터는 이 폴더에서 실행됩니다. git 저장소에서는 각 인스턴스가 기본적으로 자체 worktree의
`fnk/<이름>` 브랜치에서 작업하며, 만들 때 현재 폴더를 선택할 수도 있습니다. 커밋하지 않은 변경 사항과
무시된 파일(`.env` 등)은 worktree로 옮겨지지 않습니다.

환경 변수는 먼저 `./.env`에서, 그다음
FNK Swarm 설정 폴더의 전역 `.env`에서 불러옵니다. 셸에 이미 export된 값이 항상 우선합니다.

스크립트나 오케스트레이터에서 인스턴스를 대기열에 넣으려면:

```bash
fnk-swarm new --name auth-api --prompt "src/auth에 JWT 로그인을 구현해 줘" [--agent claude] [--model haiku] [--full] [--main]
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

오케스트레이터도 같은 명령을 사용합니다. `new` 는 인스턴스 번호를 알려 주고, `send` 는 다음 작업을 전달하며, `wait` 는
끝날 때까지 기다렸다가 결과를 가져옵니다. `result` 는 마지막 답변을 보여 주고 `cost` 는 세션별 토큰과 비용을 합산합니다
(현재는 Claude Code 만 지원). `--model haiku` 는 단순한 작업의 비용을 줄입니다. 사용량 한도에 도달하면 Claude
인스턴스는 일시 중지되고, 한도가 초기화된 뒤(또는 `resume` 으로) 같은 대화를 이어 갑니다.

`wait` 와 `result` 는 폴더, 브랜치, 변경된 파일도 보여 주고, `wait --any` 는 인스턴스 하나가 끝나면 바로 돌아옵니다.
`merge` 는 인스턴스의 변경 사항을 커밋 없이 내 폴더로 가져오며, 충돌이 있으면 아무것도 바꾸지 않습니다. 이후
worktree 를 지우려면 git 을 사용하세요. `delete` 는 변경 사항이 있는 폴더를 남겨 둡니다.

**가벼운 컨텍스트.** Claude Code 세션은 토큰을 아끼기 위해 파일, 셸, 웹, 프로젝트 지침만으로 시작합니다. 작업에 스킬,
하위 에이전트, MCP 서버가 필요하면 인스턴스를 만들 때 전체 컨텍스트를 선택하거나 `--full` 을 사용하세요. 기본값은
설정에서 바꿀 수 있습니다.

인스턴스에는 사이드바에서 번호가 붙으며, 요청에서 그 번호를 언급할 수 있습니다. `delete`는 실행한
폴더의 앱에 적용되고, 남은 작업이 있는 worktree는 보존합니다. 가이드 모드에서는 설정의 자동
전송 옵션으로 오케스트레이터가 인스턴스에 직접 메시지를 보내며, 전체 내용이 화면에 표시됩니다.
Claude Code의 단계(도구와 파일)는 실시간으로 표시됩니다.

**인스턴스가 할 수 있는 일.** 인스턴스에는 물어볼 터미널이 없으므로, 확인이 필요한 작업은 CLI가 거부합니다. 기본적으로
Claude Code는 분류기가 각 작업을 검토하는 자동 모드(또는 Claude Code에서 이미 고른 모드)로 실행되고, Codex와 Gemini는
인스턴스 폴더의 파일을 편집할 수 있습니다. 설정에서 파일 편집만 허용하거나 에이전트 자체가 허용하는 것만 하도록 제한할 수
있습니다. 거부된 작업은 화면에 표시됩니다. 모든 확인을 건너뛰는 옵션으로 실행되는 에이전트는 없습니다.

**백그라운드(Linux, WSL, macOS).** `q`, `Ctrl+C` 또는 창 닫기는 터미널 연결만 끊습니다. 오케스트레이터와
인스턴스는 계속 작업합니다. 같은 폴더에서 `fnk-swarm`을 실행하면 기록과 닫혀 있는 동안 한 일까지 그대로 돌아옵니다.
인스턴스는 `d`나 `delete`로만 종료되며, `fnk-swarm stop`은 그 폴더의 모든 것을, `fnk-swarm stop --all`은 어디서든 모든 폴더의 모든 것을 종료합니다. 컴퓨터를 다시 시작해도
종료됩니다. 네이티브 Windows에서는 앱을 닫으면 에이전트도 종료됩니다. WSL은 마지막 창을 닫으면 곧 유휴 배포판을
종료합니다. 이를 막으려면 `%UserProfile%\.wslconfig`의 `[general]`에 `instanceIdleTimeout=-1`, `[wsl2]`에
`vmIdleTimeout=-1`을 설정하고 `wsl --shutdown`을 한 번 실행하세요.

헤더의 배지가 키보드 모드를 보여 줍니다:

- **INSERT:** 작업을 입력하는 중입니다.
- **NORMAL:** 한 키 단축키가 동작합니다.

| 키 | 동작 |
|---|---|
| `n` | 새 인스턴스: 다음 `instance N`이 미리 채워진 이름 입력 창(`Tab`으로 에이전트 선택) |
| `Ctrl+N` | 어디서든 새 인스턴스(입력 중에도 가능) |
| `N` | 이름(선택), 프롬프트, 에이전트로 새 인스턴스 |
| `i` / `Enter` | 작업 입력 시작(INSERT). `Enter`는 전송, `Ctrl+J`는 줄바꿈. `/`는 명령, `@`는 파일을 제안(화살표, `Tab` 또는 `Enter`) |
| `r` | 활성 인스턴스 이름 변경(에이전트는 컨텍스트 유지) |
| `d` | 선택한 에이전트 삭제 (확인 후; 오케스트레이터는 유지) |
| `y` | 마지막 답변 전체 복사 |
| `1`–`9` | 마지막 답변의 `[ Prompt N ]` 복사 |
| `Tab` | 탭 전환: Terminal → Diff → 설정 |
| `Esc` | 텍스트 입력란에서 나가기 → 실행 중인 에이전트 중지 → 사이드바로 돌아가기 |
| `Ctrl+PgDn` / `Ctrl+PgUp`(`Alt+↓` / `Alt+↑`) | 다음 / 이전 세션 |
| `Ctrl+B` | 사이드바 보이기·숨기기 |
| `Ctrl+W` | 활성 세션에 `d`: 확인 후 인스턴스 삭제 |
| `,` | 설정: 언어, 강조색, 응답 색상, 기본 에이전트, 인스턴스 권한, 에이전트별 토큰 절약과 Ponytail(최소 코드), 오케스트레이터 모드와 프롬프트(`Ctrl+S`로 저장) |
| `?` | 도움말 |
| `q` / `Ctrl+Q` | 화면 닫기. 에이전트는 백그라운드에서 계속 실행 |

복사는 터미널 클립보드 프로토콜(OSC 52)을 사용합니다. Windows Terminal, iTerm2, kitty, WezTerm 등
대부분의 최신 터미널이 지원합니다. tmux에서는 `set -g set-clipboard on`을 켜세요.

## 데이터 저장 위치

| 항목 | Linux | macOS | Windows |
|---|---|---|---|
| 설정(`config.json`, 전역 `.env`) | `~/.config/fnk-swarm` | `~/Library/Application Support/fnk-swarm` | `%LOCALAPPDATA%\fnk-swarm` |
| 데이터(spawn 대기열, 기록) | `~/.local/share/fnk-swarm` | `~/Library/Application Support/fnk-swarm` | `%LOCALAPPDATA%\fnk-swarm` |

둘 다 `FNK_SWARM_CONFIG_DIR`와 `FNK_SWARM_DATA_DIR`로 바꿀 수 있습니다.

FNK Swarm은 사용 데이터를 수집하거나 보내지 않습니다. 유일한 네트워크 연결은 새 버전을 알리기 위해 하루 한 번 저장소를
확인하는 것이며, 각 에이전트는 해당 공급업체의 정책을 따릅니다.

## 기여하기

Issue, 포크, Pull Request를 환영합니다. 프로젝트 준비, `uv run pytest` 실행, PR 여는 방법은
[`CONTRIBUTING.md`](CONTRIBUTING.md)를 참고하세요.

포크는 `FNK-Tech/fnk-swarm`에 다시 기여하기 위한 것이며 재배포용이 아닙니다. Pull Request, Issue,
패치를 보내면 [`LICENSE`](LICENSE)의 기여 조건(제3조)에 동의하는 것입니다.

## 문서와 지원

FNK Swarm은 **[FNK Tech](https://fnktech.com.br)**가 개발하고 유지합니다(웹 개발, AWS 클라우드,
네트워크 인프라).

FNK Swarm 전용 공식 문서·지원 포털은 **준비 중**입니다. 그전까지는:

- 버그와 아이디어는 [GitHub Issues](https://github.com/FNK-Tech/fnk-swarm/issues)에 남겨 주세요;
- FNK Tech에는 [fnktech.com.br](https://fnktech.com.br)에서 연락하세요.

## 저작권과 라이선스

Copyright © 2026 **FNK Tech (Erick da Cruz Fanka)**. All Rights Reserved.

FNK Swarm은 **source-available**(소스 공개)이며 오픈 소스가 아닙니다:

- 코드를 읽고, 복제하고, GitHub에서 포크하고, 개인 또는 내부 용도로 사용하고 수정할 **수
  있습니다**.
- 공식 저장소에 Pull Request를 보낼 **수 있습니다**.
- 재배포, 재라이선스, 재판매, 상업 서비스로 호스팅, 이름을 바꾼 버전이나 파생 버전 공개는 **할 수
  없습니다**.

전체 조건은 [`LICENSE`](LICENSE)(영문)에 있습니다.

FNK Swarm은 독립 프로젝트이며 Anthropic, OpenAI, Google 및 언급된 다른 에이전트의 제작자와 관련이 없습니다. 상표는 각
소유자의 것입니다. 각 에이전트는 따로 설치하고 각자의 조건에 따라 요금을 냅니다.

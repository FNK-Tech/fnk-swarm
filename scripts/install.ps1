# FNK Swarm installer for Windows (PowerShell 5.1+).
#   powershell -ExecutionPolicy ByPass -c "irm https://raw.githubusercontent.com/FNK-Tech/fnk-swarm/main/scripts/install.ps1 | iex"
# Installs uv (Astral's official installer) when missing, then `fnk-swarm` as a global uv tool.
$ErrorActionPreference = "Stop"

$Repo = if ($env:FNK_SWARM_REPO) { $env:FNK_SWARM_REPO } else { "git+https://github.com/FNK-Tech/fnk-swarm.git" }
$PathChanged = $false

function Say($Text) { Write-Host "$([char]0x25C6) " -ForegroundColor DarkYellow -NoNewline; Write-Host $Text }

# uv downloads FNK Swarm with git, and each instance works in its own git worktree.
if (-not (Get-Command git -ErrorAction SilentlyContinue)) {
    Write-Error "fnk-swarm: git is required. Install it from https://git-scm.com/downloads, open a new terminal and run this again"
    exit 1
}

if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
    Say "uv not found: installing it with the official Astral installer..."
    $env:UV_PRINT_QUIET = "1"
    Invoke-RestMethod https://astral.sh/uv/install.ps1 | Invoke-Expression
    # The uv installer puts uv.exe here; make it visible to the rest of this script.
    $env:Path = "$env:USERPROFILE\.local\bin;$env:Path"
    $PathChanged = $true
}

if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
    Write-Error "fnk-swarm: uv was installed but is not on PATH; open a new terminal and run this again"
    exit 1
}

Say "Installing FNK Swarm..."
uv tool install --force $Repo
if ($LASTEXITCODE -ne 0) { Write-Error "fnk-swarm: uv tool install failed"; exit $LASTEXITCODE }

if (-not (Get-Command fnk-swarm -ErrorAction SilentlyContinue)) {
    uv tool update-shell *> $null
    $PathChanged = $true
}

Write-Host ""
Say "FNK Swarm installed. Open any project and run:"
Write-Host ""
Write-Host "    cd your-project; fnk-swarm"
Write-Host ""
if ($PathChanged) { Say "Your PATH was updated: open a new terminal (Windows Terminal) before running fnk-swarm." }

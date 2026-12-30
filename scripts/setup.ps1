<#
.SYNOPSIS
    One-click setup script for PROTO-X-ROVA v2 on Windows.
.DESCRIPTION
    Checks Python 3.11+ and Node.js 20+, creates .venv, installs Python backend
    dependencies, installs/builds the React frontend (when present), and creates
    .env from .env.example if missing.
.EXAMPLE
    .\scripts\setup.ps1
#>
[CmdletBinding()]
param(
    [switch]$SkipFrontend,
    [switch]$GenerateCert
)

$ErrorActionPreference = "Stop"
$RepoRoot = Resolve-Path (Join-Path $PSScriptRoot "..")
Push-Location $RepoRoot

try {
    Write-Host "`n=============================================" -ForegroundColor Cyan
    Write-Host "  PROTO-X-ROVA v2 — Windows Turnkey Setup" -ForegroundColor Cyan
    Write-Host "=============================================`n" -ForegroundColor Cyan

    # 1. Check Python 3.11+
    $pythonCmd = Get-Command python -ErrorAction SilentlyContinue
    if (-not $pythonCmd) {
        throw "Python is not installed or not in PATH. Install Python 3.11+ from https://www.python.org/downloads/ (check 'Add Python to PATH')."
    }
    $pyVerOut = & python -c "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}')"
    $pyParts = $pyVerOut.Trim().Split('.')
    if ([int]$pyParts[0] -lt 3 -or ([int]$pyParts[0] -eq 3 -and [int]$pyParts[1] -lt 11)) {
        throw "Python $pyVerOut detected, but Python 3.11+ is required."
    }
    Write-Host "[OK] Python $pyVerOut detected" -ForegroundColor Green

    # 2. Check Node.js 20+ (needed for React + Vite frontend)
    $nodeCmd = Get-Command node -ErrorAction SilentlyContinue
    if (-not $SkipFrontend) {
        if (-not $nodeCmd) {
            Write-Host "[WARN] Node.js not found. Install Node.js 20 LTS from https://nodejs.org/ to build the React frontend." -ForegroundColor Yellow
        } else {
            $nodeVer = (& node -v).Trim()
            Write-Host "[OK] Node.js $nodeVer detected" -ForegroundColor Green
        }
    }

    # 3. Create / update Python virtual environment
    $venvDir = Join-Path $RepoRoot ".venv"
    $venvPython = Join-Path $venvDir "Scripts\python.exe"
    if (-not (Test-Path $venvPython)) {
        Write-Host "`nCreating Python virtual environment in .venv..." -ForegroundColor Cyan
        & python -m venv $venvDir
    } else {
        Write-Host "[OK] Existing .venv found" -ForegroundColor Green
    }

    Write-Host "Installing Python dependencies (software/requirements.txt)..." -ForegroundColor Cyan
    & $venvPython -m pip install --upgrade pip
    & $venvPython -m pip install -r (Join-Path $RepoRoot "software\requirements.txt")
    if ($LASTEXITCODE -ne 0) { throw "pip install failed." }
    Write-Host "[OK] Python backend dependencies installed" -ForegroundColor Green

    # 4. Install & build React frontend if package.json exists
    $frontendDir = Join-Path $RepoRoot "software\frontend"
    $pkgJson = Join-Path $frontendDir "package.json"
    if (-not $SkipFrontend -and (Test-Path $pkgJson)) {
        if (-not $nodeCmd) {
            throw "software/frontend/package.json found, but Node.js is not installed. Install Node.js 20+ and re-run setup."
        }
        Write-Host "`nInstalling & building React + TypeScript frontend..." -ForegroundColor Cyan
        Push-Location $frontendDir
        try {
            & npm install
            if ($LASTEXITCODE -ne 0) { throw "npm install failed." }
            & npm run build
            if ($LASTEXITCODE -ne 0) { throw "npm run build failed." }
        } finally {
            Pop-Location
        }
        Write-Host "[OK] React frontend built into software/frontend/dist/" -ForegroundColor Green
    } elseif (-not $SkipFrontend) {
        Write-Host "[INFO] React package.json not scaffolded yet — skipping frontend build for now." -ForegroundColor DarkYellow
    }

    # 5. Create .env from .env.example if missing
    $envFile = Join-Path $RepoRoot ".env"
    $envExample = Join-Path $RepoRoot ".env.example"
    if (-not (Test-Path $envFile)) {
        Copy-Item $envExample $envFile
        Write-Host "`n[CREATED] .env copied from .env.example — remember to add your GEMINI_API_KEY!" -ForegroundColor Yellow
    } else {
        Write-Host "[OK] Existing .env preserved" -ForegroundColor Green
    }

    # 6. Optional local HTTPS certificate generation
    if ($GenerateCert) {
        Write-Host "`nGenerating local self-signed TLS certificate for Phone HTTPS..." -ForegroundColor Cyan
        & $venvPython (Join-Path $RepoRoot "software\tools\generate_cert.py")
    }

    # 7. Show pre-bundled AI agent skills
    $skillsDir = Join-Path $RepoRoot ".agents\skills"
    if (Test-Path $skillsDir) {
        $skillNames = (Get-ChildItem -Directory $skillsDir | Select-Object -ExpandProperty Name) -join ", "
        Write-Host "`n[OK] Pre-bundled workspace AI skills ready: $skillNames" -ForegroundColor Green
    }

    Write-Host "`n=============================================" -ForegroundColor Green
    Write-Host "  Setup Complete!" -ForegroundColor Green
    Write-Host "=============================================" -ForegroundColor Green
    Write-Host "Next steps:"
    Write-Host "  1. Open .env and set GEMINI_API_KEY (from https://aistudio.google.com/apikey)"
    Write-Host "  2. Start ROVA (HTTP):  .\scripts\start.ps1"
    Write-Host "  3. Start ROVA (HTTPS): .\scripts\start.ps1 -Https   (for phone mic/camera on LAN)"
    Write-Host ""
} finally {
    Pop-Location
}

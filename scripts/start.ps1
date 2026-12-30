<#
.SYNOPSIS
    One-click launcher for the PROTO-X-ROVA v2 server on Windows.
.EXAMPLE
    .\scripts\start.ps1
    .\scripts\start.ps1 -Https
    .\scripts\start.ps1 -Dev
#>
[CmdletBinding()]
param(
    [switch]$Https,
    [switch]$Dev,
    [int]$Port = 0
)

$ErrorActionPreference = "Stop"
$RepoRoot = Resolve-Path (Join-Path $PSScriptRoot "..")
Push-Location $RepoRoot

try {
    $venvPython = Join-Path $RepoRoot ".venv\Scripts\python.exe"
    if (-not (Test-Path $venvPython)) {
        throw "Virtual environment (.venv) not found. Run '.\scripts\setup.ps1' first."
    }

    $appMain = Join-Path $RepoRoot "software\backend\app\api\main.py"
    if (-not (Test-Path $appMain)) {
        throw "Backend app (software/backend/app/api/main.py) has not been implemented yet. See docs/roadmap.md."
    }

    # Load .env checks
    $envFile = Join-Path $RepoRoot ".env"
    if (-not (Test-Path $envFile)) {
        Copy-Item (Join-Path $RepoRoot ".env.example") $envFile
        Write-Host "[WARN] Created .env from .env.example. Set GEMINI_API_KEY before using Gemini Live!" -ForegroundColor Yellow
    } else {
        $envText = Get-Content -Raw $envFile
        if ($envText -match "GEMINI_API_KEY=your_gemini_api_key_here" -or $envText -notmatch "GEMINI_API_KEY=\S+") {
            Write-Host "[WARN] GEMINI_API_KEY in .env looks unset or placeholder — Gemini Live voice/vision will not connect until updated." -ForegroundColor Yellow
        }
        if ($Port -eq 0 -and $envText -match "(?m)^WEB_PORT=(\d+)") {
            $Port = [int]$Matches[1]
        }
    }
    if ($Port -eq 0) { $Port = 8080 }

    # Detect local LAN IPv4 addresses for phone & ESP32 convenience
    $lanIps = Get-NetIPAddress -AddressFamily IPv4 -ErrorAction SilentlyContinue |
        Where-Object {
            $_.IPAddress -notlike "127.*" -and
            $_.IPAddress -notlike "169.254.*" -and
            $_.PrefixOrigin -ne "WellKnown"
        } |
        Select-Object -ExpandProperty IPAddress -Unique

    $uvicornArgs = @(
        "-m", "uvicorn", "app.api.main:app",
        "--app-dir", "software/backend",
        "--host", "0.0.0.0",
        "--port", "$Port"
    )

    if ($Dev) {
        $uvicornArgs += "--reload"
    }

    $scheme = "http"
    if ($Https) {
        $certFile = Join-Path $RepoRoot "certs\cert.pem"
        $keyFile = Join-Path $RepoRoot "certs\key.pem"
        if (-not (Test-Path $certFile) -or -not (Test-Path $keyFile)) {
            Write-Host "Generating self-signed TLS certificate in certs/..." -ForegroundColor Cyan
            & $venvPython (Join-Path $RepoRoot "software\tools\generate_cert.py")
            if ($LASTEXITCODE -ne 0) { throw "Failed to generate TLS certificate." }
        }
        $uvicornArgs += @("--ssl-certfile", $certFile, "--ssl-keyfile", $keyFile)
        $scheme = "https"
    }

    Write-Host "`n=============================================" -ForegroundColor Cyan
    Write-Host "  Starting PROTO-X-ROVA v2 Server" -ForegroundColor Cyan
    Write-Host "=============================================" -ForegroundColor Cyan
    Write-Host "  Laptop URL : ${scheme}://localhost:${Port}" -ForegroundColor Green
    foreach ($ip in $lanIps) {
        Write-Host "  Phone/LAN  : ${scheme}://${ip}:${Port}   (ESP32 serverIP: ${ip})" -ForegroundColor Green
    }
    Write-Host "  ESP32 Ports: Chassis/Audio TCP :4000 | Arms TCP :4001" -ForegroundColor DarkCyan
    if ($Https) {
        Write-Host "  [HTTPS ON] Accept the local self-signed cert warning once on your phone." -ForegroundColor Yellow
    }
    Write-Host "=============================================`n" -ForegroundColor Cyan

    & $venvPython @uvicornArgs
} finally {
    Pop-Location
}

# Sonu installer — Windows
# PowerShell script: installs Python deps + Ollama (if missing), pulls a
# default local model, and launches Sonu.
$ErrorActionPreference = "Stop"
$SonuDir = Split-Path -Parent $PSScriptRoot
$Model = if ($env:SONU_MODEL) { $env:SONU_MODEL } else { "qwen2.5:7b" }
$Port = if ($env:SONU_PORT) { $env:SONU_PORT } else { "8140" }

Write-Host "🤖 Installing Sonu - fully local AI assistant" -ForegroundColor Cyan

# 1. Python
if (-not (Get-Command python -ErrorAction SilentlyContinue)) {
    Write-Host "❌ Python not found. Install Python 3.11+ from python.org first." -ForegroundColor Red
    exit 1
}

# 2. Virtual env + deps
$Venv = Join-Path $SonuDir ".venv"
if (-not (Test-Path $Venv)) { python -m venv $Venv }
$Pip = Join-Path $Venv "Scripts\pip.exe"
& $Pip install --quiet --upgrade pip
& $Pip install --quiet -r (Join-Path $SonuDir "requirements.txt")

# 3. Ollama + model
if (-not (Get-Command ollama -ErrorAction SilentlyContinue)) {
    Write-Host "🔧 Ollama not found. Please install it: https://ollama.com/download" -ForegroundColor Yellow
}
if (Get-Command ollama -ErrorAction SilentlyContinue) {
    $has = (& ollama list 2>$null) | Select-String "$Model"
    if (-not $has) {
        Write-Host "⬇️  Pulling local model $Model (this may take a while)…"
        & ollama pull $Model
    }
}

Write-Host "✅ Sonu installed. Launching…" -ForegroundColor Green
$Python = Join-Path $Venv "Scripts\python.exe"
Set-Location $SonuDir
Start-Process -FilePath $Python -ArgumentList "-m sonu_core --port $Port"

# JARVIS setup for Windows. Run from the project folder:
#   powershell -ExecutionPolicy Bypass -File .\setup.ps1
# Safe to run again: it keeps your existing .env and only fills in what is missing.
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

if (-not (Get-Command python -ErrorAction SilentlyContinue)) {
    Write-Host "Python was not found. Run: winget install Python.Python.3.12" -ForegroundColor Yellow
    Write-Host "Then close PowerShell, open a new one, and run this script again." -ForegroundColor Yellow
    exit 1
}
python --version

if (-not (Test-Path ".venv")) { python -m venv .venv }
$py = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"
& $py -m pip install --upgrade pip | Out-Null
& $py -m pip install -r requirements.txt

if (-not (Test-Path ".env")) { Copy-Item ".env.example" ".env"; Write-Host "Created .env" }

function Get-EnvValue($name) {
    $m = Select-String -Path ".env" -Pattern "^$name=(.*)$" | Select-Object -First 1
    if ($m) { return $m.Matches[0].Groups[1].Value.Trim() } else { return "" }
}
function Set-EnvValue($name, $value) {
    $lines = @(Get-Content ".env")
    if ($lines -match "^$name=") { $lines = $lines -replace "^$name=.*", "$name=$value" } else { $lines += "$name=$value" }
    Set-Content ".env" $lines
}

$key = Get-EnvValue "LLM_API_KEY"
if ($key -eq "" -or $key -like "paste-your*") {
    $key = (Read-Host "Paste your Gemini API key (get one at https://aistudio.google.com/apikey)").Trim()
    Set-EnvValue "LLM_API_KEY" $key
}

$base = Get-EnvValue "LLM_BASE_URL"
if ($base -like "*generativelanguage.googleapis.com*") {
    Write-Host "Testing which Gemini models your key can use (this can take a minute)..."
    $list = @()
    try {
        $list = (Invoke-RestMethod "https://generativelanguage.googleapis.com/v1beta/models?key=$key").models |
            Where-Object { $_.supportedGenerationMethods -contains "generateContent" } |
            ForEach-Object { $_.name -replace '^models/', '' } |
            Where-Object { $_ -match '^gemini-[\d.]+-flash(-lite)?$' } |
            Sort-Object { [version]([regex]::Match($_, 'gemini-([\d.]+)').Groups[1].Value + '.0') } -Descending
    } catch {
        Write-Host "Could not list models: $($_.Exception.Message)" -ForegroundColor Yellow
        Write-Host "Check that the key in .env is correct." -ForegroundColor Yellow
    }
    $ok = @()
    foreach ($m in $list) {
        $body = @{ model = $m; messages = @(@{ role = "user"; content = "Reply with the single word: ready" }) } | ConvertTo-Json -Depth 5
        try {
            Invoke-RestMethod -Uri "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions" -Method Post -Headers @{ Authorization = "Bearer $key" } -ContentType "application/json" -Body $body -TimeoutSec 25 | Out-Null
            Write-Host "$m : OK"
            $ok += $m
        } catch { Write-Host "$m : not usable right now" }
    }
    if ($ok.Count -gt 0) {
        Set-EnvValue "JARVIS_MODEL" $ok[0]
        Set-EnvValue "JARVIS_FALLBACK_MODELS" (($ok | Select-Object -Skip 1 -First 3) -join ",")
        Write-Host "Main model: $($ok[0])" -ForegroundColor Green
    } else {
        Write-Host "No Gemini model answered. See messages above." -ForegroundColor Yellow
    }
} else {
    Write-Host "Not using the Gemini endpoint, so model detection was skipped."
}

Write-Host "Checking the model..."
& $py check_llm.py
Write-Host ""
Write-Host "Setup done. Start JARVIS with:  powershell -ExecutionPolicy Bypass -File .\start.ps1" -ForegroundColor Green
Write-Host "Then open http://127.0.0.1:8765 in Chrome or Edge."

# Starts JARVIS using the project's own Python environment.
Set-Location $PSScriptRoot
& (Join-Path $PSScriptRoot ".venv\Scripts\python.exe") run.py

# Replace the live database with a verified restore (recovery step of the incident runbook).
# Usage: .\ops\promote-restore.ps1 -Yes [-Source acp_restore]
# Stops the API, keeps the current database as acp_before_<timestamp> (nothing is dropped),
# renames the restore to acp and starts the API again. Run .\ops\restore.ps1 first.
param([switch]$Yes, [string]$Source = "acp_restore")
$ErrorActionPreference = "Stop"
Set-Location (Join-Path $PSScriptRoot "..")
if (-not $Yes) { throw "This replaces the live database; re-run with -Yes." }
if ($Source -notmatch '^[a-z_][a-z0-9_]*$' -or $Source -eq "acp") { throw "Invalid source." }
function Invoke-Checked { & $args[0] $args[1..($args.Count - 1)]; if ($LASTEXITCODE -ne 0) { throw "failed: $args" } }
$keep = "acp_before_" + (Get-Date).ToUniversalTime().ToString("yyyyMMdd_HHmmss") + "z"
Invoke-Checked docker compose stop api
Invoke-Checked docker compose exec -T db psql -U postgres -v ON_ERROR_STOP=1 -q `
  -c "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname IN ('acp', '$Source') AND pid <> pg_backend_pid()" `
  -c "ALTER DATABASE acp RENAME TO $keep" `
  -c "ALTER DATABASE $Source RENAME TO acp"
Invoke-Checked docker compose start api
Write-Host "Live database replaced; previous copy kept as $keep"

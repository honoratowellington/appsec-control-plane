# Backup of the local compose database (SEC-05): custom-format dump + manifest + SHA-256.
# Usage (PowerShell, repository root):  $env:ACP_PG_SUPERUSER_PASSWORD="<.env value>"; .\ops\backup.ps1 [-Out backups]
# The dump holds every tenant's data: keep it encrypted and out of the repository.
param([string]$Out = "backups")
$ErrorActionPreference = "Stop"
Set-Location (Join-Path $PSScriptRoot "..")
if (-not $env:ACP_PG_SUPERUSER_PASSWORD) { throw "Set ACP_PG_SUPERUSER_PASSWORD (same value as in .env)." }
$env:PGPASSWORD = $env:ACP_PG_SUPERUSER_PASSWORD
function Invoke-Checked { & $args[0] $args[1..($args.Count - 1)]; if ($LASTEXITCODE -ne 0) { throw "failed: $args" } }

New-Item -ItemType Directory -Force -Path $Out | Out-Null
$name = "acp-" + (Get-Date).ToUniversalTime().ToString("yyyyMMddTHHmmssZ")
Invoke-Checked docker compose exec -T db pg_dump -U postgres -d acp -Fc -Z 6 -f "/tmp/$name.dump"
Invoke-Checked docker compose cp "db:/tmp/$name.dump" (Join-Path $Out "$name.dump")
Invoke-Checked docker compose exec -T db rm -f "/tmp/$name.dump"
# Manifest content is ASCII (names, counts, hex digests); written as UTF-8 without BOM.
$abs = (Resolve-Path $Out).Path
$manifest = docker compose run --rm --no-deps -T -e PGPASSWORD migrate `
  python -m acp.dbcheck manifest --url "postgresql+psycopg://postgres@db:5432/acp"
if ($LASTEXITCODE -ne 0) { throw "manifest failed" }
[System.IO.File]::WriteAllText((Join-Path $abs "$name.manifest.json"), (($manifest -join "`n") + "`n"))
$lines = foreach ($f in "$name.dump", "$name.manifest.json") {
  "{0}  {1}" -f (Get-FileHash -Algorithm SHA256 (Join-Path $Out $f)).Hash.ToLower(), $f
}
[System.IO.File]::WriteAllLines((Join-Path $abs "$name.sha256"), $lines)
Write-Host "backup: $Out\$name.dump"

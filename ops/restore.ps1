# Restore a backup into a SEPARATE database and verify it (SEC-05). Never touches `acp`.
# Usage: $env:ACP_PG_SUPERUSER_PASSWORD="<.env value>"; .\ops\restore.ps1 -Dump backups\acp-<ts>.dump [-Target acp_restore]
param([Parameter(Mandatory = $true)][string]$Dump, [string]$Target = "acp_restore", [string]$AppPassword = "acp_app_dev")
$ErrorActionPreference = "Stop"
Set-Location (Join-Path $PSScriptRoot "..")
if (-not $env:ACP_PG_SUPERUSER_PASSWORD) { throw "Set ACP_PG_SUPERUSER_PASSWORD (same value as in .env)." }
if ($Target -notmatch '^[a-z_][a-z0-9_]*$' -or $Target -eq "acp") { throw "Invalid target (never 'acp')." }
$env:PGPASSWORD = $env:ACP_PG_SUPERUSER_PASSWORD
function Invoke-Checked { & $args[0] $args[1..($args.Count - 1)]; if ($LASTEXITCODE -ne 0) { throw "failed: $args" } }

$dir = (Resolve-Path (Split-Path $Dump -Parent)).Path
$base = [System.IO.Path]::GetFileNameWithoutExtension($Dump)
foreach ($line in Get-Content (Join-Path $dir "$base.sha256")) {
  $hash, $file = $line -split '\s+', 2
  if ((Get-FileHash -Algorithm SHA256 (Join-Path $dir $file)).Hash.ToLower() -ne $hash) { throw "checksum mismatch: $file" }
}
Invoke-Checked docker compose cp $Dump "db:/tmp/$base.dump"
Invoke-Checked docker compose exec -T db psql -U postgres -v ON_ERROR_STOP=1 -q `
  -c "DROP DATABASE IF EXISTS $Target WITH (FORCE)" `
  -c "CREATE DATABASE $Target OWNER acp_migrator" `
  -c "GRANT CONNECT ON DATABASE $Target TO acp_app"
Invoke-Checked docker compose exec -T db pg_restore -U postgres -d $Target --exit-on-error "/tmp/$base.dump"
Invoke-Checked docker compose exec -T db rm -f "/tmp/$base.dump"
Invoke-Checked docker compose run --rm --no-deps -T -e PGPASSWORD -v "${dir}:/backup:ro" migrate `
  python -m acp.dbcheck verify --url "postgresql+psycopg://postgres@db:5432/$Target" `
  --manifest "/backup/$base.manifest.json" --app-url "postgresql+psycopg://acp_app:$AppPassword@db:5432/$Target"

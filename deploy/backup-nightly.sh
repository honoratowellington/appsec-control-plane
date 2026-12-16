#!/usr/bin/env bash
# Scheduled backup on the VPS (cron, see docs/ops/DEPLOY-VPS.md). For each run:
#   1. ops/backup.sh: application database dump + manifest + SHA-256 (SEC-05);
#   2. pg_dump of the Keycloak database (users, passwords, MFA enrollments);
#   3. one tar file encrypted with age to the public key in deploy/backup-recipient.txt.
#      The VPS never holds the private key: a stolen backup cannot be read.
#   4. retention: encrypted files older than ACP_BACKUP_KEEP_DAYS (default 14) are deleted;
#   5. optional off-site copy with rclone when ACP_BACKUP_RCLONE_DEST is set in deploy/.env.
set -euo pipefail
umask 077
cd "$(dirname "$0")/.."
set -a; . deploy/.env; set +a
export ACP_COMPOSE="docker compose -f deploy/compose.yaml --env-file deploy/.env"
recipient=deploy/backup-recipient.txt
[[ -s "$recipient" ]] || { echo "missing $recipient (age public key)" >&2; exit 2; }
dest=${ACP_BACKUP_DIR:-/var/backups/acp}
keep=${ACP_BACKUP_KEEP_DAYS:-14}
mkdir -p "$dest"
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
ts=$(date -u +%Y%m%dT%H%M%SZ)

ops/backup.sh "$work/app" >/dev/null
$ACP_COMPOSE exec -T -e PGPASSWORD="$ACP_PG_SUPERUSER_PASSWORD" db \
  pg_dump -U postgres -d keycloak -Fc -Z 6 > "$work/keycloak-$ts.dump"
(cd "$work" && sha256sum "keycloak-$ts.dump" > "keycloak-$ts.sha256")
# Readable inside the archive: ops/restore.sh verifies from a container running as uid 10001.
# The archive itself is encrypted and the backup directory is root-only (0700).
chmod 755 "$work" "$work/app"
chmod 644 "$work"/app/* "$work"/keycloak-*

out="$dest/acp-backup-$ts.tar.age"
tar -C "$work" -cf - . | age -R "$recipient" -o "$out.partial"
mv "$out.partial" "$out"
find "$dest" -name 'acp-backup-*.tar.age' -mtime "+$keep" -delete

if [[ -n "${ACP_BACKUP_RCLONE_DEST:-}" ]]; then
  rclone copy "$out" "$ACP_BACKUP_RCLONE_DEST" --no-traverse
  echo "off-site: copied to $ACP_BACKUP_RCLONE_DEST"
fi
echo "backup ok: $out ($(du -h "$out" | cut -f1))"

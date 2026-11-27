#!/usr/bin/env bash
# Restore a backup:  sudo bash scripts/restore.sh backups/pokebot-YYYYMMDD-HHMMSS.sql.gz
# This REPLACES the current database with the backup.
set -euo pipefail
cd "$(dirname "$0")/.."
f="${1:-}"
[ -f "$f" ] || { echo "Usage: sudo bash scripts/restore.sh backups/<file>.sql.gz"; ls -1t backups | head; exit 1; }
read -r -p "Replace ALL current data with $f? Type yes: " ok
[ "$ok" = yes ] || exit 1
./scripts/backup-now.sh || true
docker compose stop api worker
docker compose exec -T db psql -U pokebot -d postgres -c "DROP DATABASE IF EXISTS pokebot;" -c "CREATE DATABASE pokebot OWNER pokebot;"
gunzip -c "$f" | docker compose exec -T db psql -q -U pokebot -d pokebot
docker compose start api worker
echo "Restored from $f"

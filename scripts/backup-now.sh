#!/usr/bin/env bash
# Make a database backup right now (nightly backups happen automatically).
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p backups
f="backups/pokebot-manual-$(date +%Y%m%d-%H%M%S).sql.gz"
docker compose exec -T db pg_dump -U pokebot -d pokebot | gzip > "$f"
echo "Saved $f"

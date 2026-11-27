#!/usr/bin/env bash
# Get the newest version and restart. Your data and settings are kept.
set -euo pipefail
cd "$(dirname "$0")/.."
./scripts/backup-now.sh
git pull --ff-only
docker compose up -d --build
docker compose ps

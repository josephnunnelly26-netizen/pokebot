#!/usr/bin/env bash
# Quick health check: what's running, recent errors, disk space.
cd "$(dirname "$0")/.."
docker compose ps
echo; curl -fsS "https://$(grep '^DOMAIN=' .env | cut -d= -f2-)/api/health" && echo
echo; docker compose logs --since 1h worker | grep -iE "error|critical" | tail -10
echo; df -h / | tail -1

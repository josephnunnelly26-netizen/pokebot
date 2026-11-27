#!/bin/sh
# Runs inside the backup container: one compressed database backup every night at ~3:30 AM server time,
# plus one right after start. Old backups are deleted after BACKUP_KEEP_DAYS days.
set -eu
backup() {
  f="/backups/pokebot-$(date +%Y%m%d-%H%M%S).sql.gz"
  if pg_dump -h db -U pokebot -d pokebot | gzip > "$f.tmp"; then
    mv "$f.tmp" "$f"; echo "backup ok: $f"
  else
    rm -f "$f.tmp"; echo "BACKUP FAILED" >&2
  fi
  find /backups -name 'pokebot-*.sql.gz' -mtime +"${BACKUP_KEEP_DAYS:-14}" -delete
}
backup
while true; do
  now=$(date +%s)
  next=$(date -d "$(date +%Y-%m-%d) 03:30" +%s 2>/dev/null || echo $((now + 86400)))
  [ "$next" -le "$now" ] && next=$((next + 86400))
  sleep $((next - now))
  backup
done

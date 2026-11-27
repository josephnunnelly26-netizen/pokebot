#!/usr/bin/env bash
# One-command installer for a fresh Ubuntu 22.04/24.04 server.
#   sudo bash scripts/install.sh
# Safe to run again: it keeps your existing .env and data.
set -euo pipefail
cd "$(dirname "$0")/.."
APP_DIR="$(pwd)"
say() { printf '\n\033[1;33m==> %s\033[0m\n' "$*"; }

if [ "$(id -u)" -ne 0 ]; then echo "Please run with sudo:  sudo bash scripts/install.sh"; exit 1; fi

say "Updating Ubuntu and installing basics (takes a few minutes)"
export DEBIAN_FRONTEND=noninteractive NEEDRESTART_MODE=a
apt-get update -y
apt-get upgrade -y
apt-get install -y ca-certificates curl git ufw fail2ban unattended-upgrades openssl python3
dpkg-reconfigure -f noninteractive unattended-upgrades || true   # automatic security updates

if ! command -v docker >/dev/null; then
  say "Installing Docker"
  curl -fsSL https://get.docker.com | sh
fi
systemctl enable --now docker   # Docker (and so the app) starts on every reboot

# Small servers: add 2 GB swap so builds don't run out of memory
if [ "$(free -m | awk '/Mem:/{print $2}')" -lt 3000 ] && ! swapon --show | grep -q swapfile; then
  say "Adding 2 GB swap"
  fallocate -l 2G /swapfile && chmod 600 /swapfile && mkswap /swapfile && swapon /swapfile
  grep -q '/swapfile' /etc/fstab || echo '/swapfile none swap sw 0 0' >> /etc/fstab
fi

say "Turning on the firewall (only SSH, HTTP, HTTPS allowed)"
ufw allow OpenSSH >/dev/null
ufw allow 80/tcp >/dev/null
ufw allow 443/tcp >/dev/null
ufw allow 443/udp >/dev/null
ufw --force enable
systemctl enable --now fail2ban   # blocks repeated SSH password guessing

if [ ! -f .env ]; then
  say "Creating your settings file (.env) with fresh random secrets"
  IP="$(curl -fsS4 https://api.ipify.org || hostname -I | awk '{print $1}')"
  DEFAULT_DOMAIN="$(echo "$IP" | tr . -).sslip.io"
  echo "Your server's IP address is $IP."
  echo "If you own a domain, point it at that IP first and type it here."
  read -r -p "Dashboard address [press Enter to use free $DEFAULT_DOMAIN]: " DOMAIN </dev/tty || true
  DOMAIN="${DOMAIN:-$DEFAULT_DOMAIN}"
  ADMIN_PASSWORD="$(openssl rand -base64 18 | tr -d '/+=' | cut -c1-20)"
  cat > .env <<ENV
DOMAIN=$DOMAIN
APP_BASE_URL=https://$DOMAIN
ADMIN_USERNAME=admin
ADMIN_PASSWORD=$ADMIN_PASSWORD
POSTGRES_PASSWORD=$(openssl rand -hex 24)
ENCRYPTION_KEY=$(python3 -c 'import base64,os;print(base64.urlsafe_b64encode(os.urandom(32)).decode())')
COOKIE_SECURE=true
HEALTHCHECKS_PING_URL=
DEMO_MODE=true
BACKUP_KEEP_DAYS=14
LOG_LEVEL=INFO
ENV
  chmod 600 .env
  NEW_INSTALL=1
fi

mkdir -p backups && chmod 700 backups

say "Building and starting the app (first time takes 3-6 minutes)"
docker compose up -d --build

# weekly cleanup of old Docker images so the disk doesn't fill up
cat > /etc/cron.weekly/pokebot-docker-prune <<'CRON'
#!/bin/sh
docker image prune -af --filter "until=168h" >/dev/null 2>&1 || true
CRON
chmod +x /etc/cron.weekly/pokebot-docker-prune

say "Waiting for the app to report healthy"
for i in $(seq 1 60); do
  if docker compose exec -T api python -c "import urllib.request;urllib.request.urlopen('http://127.0.0.1:8000/api/health',timeout=3)" >/dev/null 2>&1; then OK=1; break; fi
  sleep 5
done

DOMAIN="$(grep '^DOMAIN=' .env | cut -d= -f2-)"
echo
if [ "${OK:-}" = 1 ]; then echo "✅ Your restock monitor is running!"; else echo "⚠️  Still starting. Check with: docker compose ps"; fi
echo
echo "   Dashboard:  https://$DOMAIN   (HTTPS certificate can take a minute the first time)"
echo "   Username:   $(grep '^ADMIN_USERNAME=' .env | cut -d= -f2-)"
if [ "${NEW_INSTALL:-}" = 1 ]; then
  echo "   Password:   $(grep '^ADMIN_PASSWORD=' .env | cut -d= -f2-)"
  echo
  echo "   ➜ Save this password in your password manager now. Change it any time in Settings."
fi
echo
echo "   App folder: $APP_DIR    Backups: $APP_DIR/backups"

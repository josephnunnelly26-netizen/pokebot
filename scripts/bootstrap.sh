#!/usr/bin/env bash
# Downloads the app to /opt/pokebot and runs the installer.
# Usage on a fresh server:  curl -fsSL <raw URL of this file> | sudo bash
set -euo pipefail
export DEBIAN_FRONTEND=noninteractive NEEDRESTART_MODE=a
REPO_URL="${REPO_URL:-https://github.com/josephnunnelly26-netizen/pokebot.git}"
apt-get update -y >/dev/null && apt-get install -y git >/dev/null
if [ -d /opt/pokebot/.git ]; then
  git -C /opt/pokebot pull --ff-only
else
  git clone "$REPO_URL" /opt/pokebot
fi
exec bash /opt/pokebot/scripts/install.sh

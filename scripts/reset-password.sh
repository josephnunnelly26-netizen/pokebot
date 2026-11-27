#!/usr/bin/env bash
# Forgot your dashboard password? Run:  sudo bash scripts/reset-password.sh
set -euo pipefail
cd "$(dirname "$0")/.."
read -r -s -p "New password (12+ characters): " PW; echo
docker compose exec -T -e NEWPW="$PW" api python -c "
import os
from app.db import session_scope
from app.models import User, UserSession
from app.security import hash_password, password_problems
pw = os.environ['NEWPW']
p = password_problems(pw)
if p: raise SystemExit(p)
with session_scope() as db:
    u = db.query(User).first(); u.password_hash = hash_password(pw)
    db.query(UserSession).delete()
print('Password changed for', u.username)
"

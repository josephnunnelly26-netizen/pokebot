# Security

| Area | What the app does |
|---|---|
| Login | One admin account. Password hashed with bcrypt (cost 12), minimum 12 characters. |
| Brute force | 5 failed logins per IP per 15 minutes, then a lockout. All API calls limited to 300/minute per IP. fail2ban protects SSH. |
| Sessions | Random 256-bit token in an HttpOnly, Secure, SameSite=Strict cookie. Only a SHA-256 hash is stored server-side. 7-day expiry. "Log out all devices" button. Changing the password logs out other devices. |
| CSRF | Every change request must carry a custom header that other websites can't send, on top of SameSite=Strict cookies. |
| HTTPS | Caddy gets and renews free Let's Encrypt certificates automatically, with HSTS turned on. |
| Secrets | API keys, webhook URLs, bot tokens and email passwords are encrypted in the database (Fernet / AES) with `ENCRYPTION_KEY`, which lives only in `.env`. The dashboard shows masked values only. |
| No hardcoded secrets | All secrets come from `.env` (permissions 600), generated randomly by the installer. `.env` is git-ignored. |
| Payment data | None stored. No CVVs. Logs and alerts are scrubbed of card-like numbers, API keys and webhook tokens. |
| Browser hardening | Content-Security-Policy, X-Frame-Options DENY, nosniff, no-referrer. No API docs exposed publicly. |
| Network | Only ports 22, 80 and 443 open (ufw). The database and API aren't reachable from the internet; only Caddy is. |
| Containers | The app runs as a non-root user inside its container. Logs are size-capped. |
| Updates | Ubuntu security updates install automatically. `scripts/update.sh` updates the app. |
| Backups | Nightly compressed `pg_dump`, kept 14 days. Backups contain your encrypted secrets, so keep backups and `.env` private. |

**Keep `ENCRYPTION_KEY` safe.** If you move to a new server and restore a backup, copy your old `.env` too. Without the same key, saved API keys and webhooks can't be decrypted and must be re-entered (everything else still works).

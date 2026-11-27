# Poké Restock Monitor

A private, always-on Pokémon TCG restock monitor and purchase helper that runs on your own cloud server. You control it from a dark, phone-friendly dashboard.

**What it does**
- Watches products at Best Buy, Walmart, Amazon, Target, Pokémon Center, GameStop, Costco, Sam's Club and other stores, each through its own module.
- Detects restocks and price changes, checks high-priority items first, and alerts you once per change (no spam).
- Sends alerts to **Discord** (pushes to your phone), Telegram, email, plus pop-ups and sound on the open dashboard.
- Runs your purchase rules on every restock: max price, max quantity, daily/weekly/monthly/total budgets, duplicate-order protection, and a tax/shipping estimate. Then it alerts you, opens the page, hands you the cart link, waits for your **Approve** tap, or checks out automatically where a store offers an approved way to do that.
- Has a global purchasing switch and an emergency stop.
- Tracks purchases, inventory, spending, resale estimates, marketplace fees and profit.
- Restarts itself after crashes and reboots, backs up the database nightly, and warns you if the monitor goes down.

**How it stays on the right side of store rules.** It uses official APIs where stores offer them (Best Buy, Walmart). Stores with no API get "manual watch": your list, budget and one-tap links, with an optional slow page check that you switch on only if that store's terms allow it. It never bypasses CAPTCHAs, bot checks, queues or purchase limits, and it doesn't rotate proxies or identities. If a store refuses a request, the app backs off for hours. None of the big stores offers an approved checkout API today, so for real stores the fastest path is: instant Discord alert, one tap to the cart, done. Only the practice **Demo Store** checks out automatically, so you can safely watch the whole flow work.

## Start here
1. **[docs/SETUP.md](docs/SETUP.md)**: rent a server (about $12/month) and install with one command.
2. **[docs/NOTIFICATIONS.md](docs/NOTIFICATIONS.md)**: get Discord alerts on your phone (5 minutes).
3. **[docs/RETAILERS.md](docs/RETAILERS.md)**: get the free Best Buy key, set up Walmart, and add your products.
4. [docs/USING.md](docs/USING.md): a tour of the dashboard and what each purchase mode does.
5. [docs/TROUBLESHOOTING.md](docs/TROUBLESHOOTING.md) and [docs/SECURITY.md](docs/SECURITY.md).

## What's inside (for the curious)
| Part | Tech | Folder |
|---|---|---|
| Dashboard | React (Vite), dark theme, installable on your phone's home screen | `frontend/` |
| API + login | Python, FastAPI, bcrypt passwords, server-side sessions, encrypted secrets | `backend/app/api`, `security.py` |
| Monitor worker | asyncio engine with priorities, per-store rate limits, retries, backoff, watchdog | `backend/app/worker/` |
| Store modules | one file per store, found automatically | `backend/app/retailers/` |
| Database | PostgreSQL 16 | Docker volume `pgdata` |
| HTTPS | Caddy (free automatic certificates) | `Caddyfile` |
| Everything | Docker Compose with health checks and auto-restart | `docker-compose.yml` |

Run the tests: `docker compose run --rm api python -m pytest -q tests`

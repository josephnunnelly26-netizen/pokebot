# Setup: from nothing to running in about 20 minutes

You don't need to know how to program. You'll copy and paste a few commands.

## 1. Rent a server (about $12/month)

**What you need:** Ubuntu 24.04, **2 GB RAM**, 1 or 2 CPUs, 25 GB or more disk, in a US East region. That's plenty for hundreds of products.

| Provider | Plan | Approx. price | Notes |
|---|---|---|---|
| **DigitalOcean** (recommended for beginners) | Basic Droplet, Regular, 2 GB / 1 CPU / 50 GB | **$12/mo** | Easiest website, browser console, New York region |
| Hetzner Cloud | CPX11 or CPX21 (Ashburn, VA) | ~$5 to $10/mo | Cheaper, slightly less beginner-friendly |
| Vultr | Regular Cloud Compute 2 GB | ~$10 to $12/mo | Similar to DigitalOcean |

Prices change, so check the provider's site. Optional: turn on the provider's weekly **Backups** add-on (about $2 to $3/mo). It's a second safety net on top of the app's own nightly database backups.

### DigitalOcean, step by step
1. Sign up at digitalocean.com and add a payment method.
2. Click **Create → Droplets**.
3. **Region:** New York. **Image:** Ubuntu 24.04 (LTS) x64.
4. **Size:** Basic → Regular → **$12/mo (2 GB / 1 CPU)**.
5. **Authentication:** choose **Password** and create a long one (save it in a password manager). SSH keys are more secure; see "Extra security" below.
6. Click **Create Droplet**. Wait about a minute and copy its **IP address** (looks like `203.0.113.5`).

## 2. Open the server's terminal

Easiest: in DigitalOcean, click your Droplet → **Access → Launch Droplet Console**. A black terminal window opens in your browser, already logged in as `root`.

(Or from your computer: on Mac open Terminal, on Windows open PowerShell, then type `ssh root@YOUR_IP` and enter the password.)

## 3. Install with one command

Paste this into the server terminal and press Enter:

```bash
curl -fsSL https://raw.githubusercontent.com/josephnunnelly26-netizen/pokebot/main/scripts/bootstrap.sh | sudo bash
```

It will:
- update Ubuntu and switch on automatic security updates
- install Docker, a firewall (only web + SSH open) and fail2ban (blocks password guessing)
- ask for your dashboard address. **Just press Enter** to use a free address like `203-0-113-5.sslip.io`. If you own a domain, point it at the server's IP first and type it in.
- create random secrets and your admin password
- build and start everything, with HTTPS

At the end it prints your **dashboard link, username and password**. Save the password now.

## 4. Log in

Open the link on your phone or computer and sign in. You'll see the **Demo Store** with four practice products that randomly "restock". Within a few minutes you'll see restock alerts and an approval request. Try **Approve** to watch the purchase flow (nothing real is bought).

On your phone, use **Share → Add to Home Screen** (iPhone) or **⋮ → Install app** (Android). The dashboard then opens like an app.

## 5. Next steps
1. [Set up Discord alerts](NOTIFICATIONS.md) and press **Settings → Send test alert**.
2. [Add your Best Buy API key and products](RETAILERS.md).
3. Set your budgets in **Settings → Budgets**.
4. When you're comfortable, switch off the Demo Store on the **Stores** page.

## Everyday commands (run in the server terminal)

First go to the app folder: `cd /opt/pokebot`

| What | Command |
|---|---|
| Is everything running? | `bash scripts/status.sh` |
| Update to the newest version | `sudo bash scripts/update.sh` |
| Back up right now | `sudo bash scripts/backup-now.sh` |
| Restore a backup | `sudo bash scripts/restore.sh backups/<file>.sql.gz` |
| Forgot dashboard password | `sudo bash scripts/reset-password.sh` |
| See the monitor's live log | `docker compose logs -f worker` (Ctrl+C to exit) |
| Restart everything | `docker compose restart` |

## How it keeps running 24/7
- Every part has `restart: unless-stopped`, and Docker starts at boot, so the app comes back after crashes **and** server reboots.
- Health checks: the web server checks the database; the monitor writes a heartbeat every 15 seconds. If the monitor's loop freezes for 3 minutes it exits on purpose and Docker restarts it fresh.
- The dashboard and Discord warn you if the monitor stops, and send "back online, was down X minutes" when it returns.
- **If the whole server goes down**, it can't alert you itself. For that, create a free check at [healthchecks.io](https://healthchecks.io) (choose "1 minute" period), paste its ping URL into `HEALTHCHECKS_PING_URL` in `/opt/pokebot/.env`, then run `docker compose up -d`. Healthchecks.io emails you (or posts to Discord) if the pings stop.
- Backups: one database backup at startup and every night at 3:30 AM (server time), kept 14 days in `/opt/pokebot/backups`. To keep copies off the server, download them occasionally (for example with an SFTP app like Cyberduck or WinSCP), or turn on the provider's Backups add-on.

## Extra security (recommended once you're set up)
- Use an SSH key instead of a password: DigitalOcean → Settings → Security → Add SSH Key, then follow their guide to disable password login.
- Change your dashboard password in **Settings → Account**.
- Never share `/opt/pokebot/.env`. It holds your secrets.

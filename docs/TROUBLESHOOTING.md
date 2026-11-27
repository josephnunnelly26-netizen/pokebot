# Troubleshooting

Run commands in the server terminal after `cd /opt/pokebot`.

**The dashboard won't load**
- `docker compose ps`: every line should say `Up` (and `healthy` for api, db and worker).
- Just installed? The HTTPS certificate can take 1 to 2 minutes. Check `docker compose logs caddy | tail -20`.
- Using your own domain? Its DNS "A record" must point to the server IP.

**"Monitor isn't running" banner**
- `docker compose logs --tail 50 worker` shows why. It restarts itself automatically; `docker compose restart worker` forces it.

**A product shows "Error"**
- Hover the error or open **Details**. Common causes: missing API key (Stores page), a wrong SKU or item ID, or a product link that changed.

**A store shows "Paused by store"**
- The store refused a request (HTTP 403/429 or a bot check). The app waits 30 minutes to 6 hours, then tries again. Make intervals longer for that store. The app never tries to get around these blocks.

**Discord test alert didn't arrive**
- **History → Notifications** shows `discord: error …` with the reason. Usually the webhook was deleted or pasted incompletely. Create a new one and paste it again.

**Best Buy "quota reached"**
- You're over 50,000 requests a day. Raise intervals (60s or more) or watch fewer products there.

**Disk almost full**
- `df -h /`. Clean old images with `docker image prune -af`. Old backups older than 14 days are removed automatically.

**Forgot the dashboard password**
- `sudo bash scripts/reset-password.sh`

**Start completely fresh (deletes ALL data)**
- `docker compose down -v` then `docker compose up -d`.

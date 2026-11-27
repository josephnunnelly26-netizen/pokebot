# Alerts setup

## Discord (recommended: instant phone push, free)
1. Install the Discord app on your phone and sign in (or create an account).
2. Create a private server for yourself: tap **＋** → **Create My Own** → **For me and my friends**. Name it "Restocks".
3. Make a channel called `#restocks` (or use `#general`).
4. On a computer (or in the app): channel → **Edit Channel (⚙)** → **Integrations** → **Webhooks** → **New Webhook** → **Copy Webhook URL**.
5. In the dashboard: **Settings → Alerts → Discord**. Turn it on, paste the URL, and click **Save alerts**, then **Send test alert**.
6. Make it loud on your phone. In Discord, long-press the channel → **Notification settings** → **All messages**. Also allow notifications for Discord in your phone settings.
   - Want restocks to break through even when the server is muted? Put `@everyone` in **Ping on restock**.

Each alert shows the product, store, price, link, time and status, with a coloured label (green RESTOCK, orange APPROVAL NEEDED, red FAILED, and so on).

## Phone or desktop pop-ups and sound (while the dashboard is open)
**Settings → Alerts → This device → Allow notifications on this device**, then **Test sound**. Keep a dashboard tab open on your computer for a beep plus pop-up on every restock. Products set to "Open page" or "Cart assist" open automatically in a new tab. If your browser blocks pop-ups, allow them for your dashboard address.

Phones only show these while the dashboard is open. Discord is what wakes your phone up.

## Telegram (optional)
1. In Telegram, message **@BotFather** → `/newbot` → follow the prompts → copy the **token**.
2. Send any message to your new bot.
3. Message **@userinfobot** to get your **chat ID**.
4. Paste both into **Settings → Alerts → Telegram**, then turn it on and save.

## Email (optional)
For Gmail: turn on 2-Step Verification, then create an **App Password** at myaccount.google.com → Security → App passwords. Use server `smtp.gmail.com`, port `587`, your Gmail address as username and from, the app password as password, and your address as "Send to".

## Which events alert you
**Settings → Alerts → Send alerts for** lets you switch each type on or off: restocks, price changes, cart ready, approval needed, purchase success or failure, monitor problems, downtime, critical errors, and budget warnings. Each product also has its own "Restock alerts" and "Price-change alerts" switches.

Duplicate protection: an alert fires only when something changes (out of stock → in stock, or a price move). A product that flickers in and out won't re-alert within the cooldown (10 minutes by default, set in Settings).

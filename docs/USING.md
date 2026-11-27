# Using the dashboard

## Pages
- **Overview**: monitor status, product and restock counts, what's in stock right now, recent restocks, budgets and server health (CPU, memory, disk). It also holds the **Pause monitoring** and **⛔ Emergency stop** buttons.
- **Products**: search, filter by store, status or type, sort by clicking column headers, and add, edit, pause, check now, duplicate or delete. Select several to pause, resume or delete in bulk. Click a name for its price chart and stock history.
- **Purchases**: approvals waiting for you, orders and inventory with profit, and every purchase attempt with each safety step shown.
- **Stores**: turn stores on or off, enter API keys (stored encrypted), set rate limits, and test the connection.
- **History**: restocks, price changes, purchases, every notification sent (and where it went), and the full activity log.
- **Settings**: purchasing switch, budgets, tax and shipping estimates, alerts, time zone and password.

## What happens on a restock (purchase modes)
Pick one per product under **When it restocks → Action**:

| Mode | What happens |
|---|---|
| Monitor only | Recorded in history. No alert. |
| Alert | Discord/phone alert with the product link. |
| Open page | Alert, and any open dashboard opens the product page in a new tab. |
| Cart assist | Alert with the store's **add-to-cart link** (Best Buy, Walmart, Amazon), which opens with the item already in your cart. This is the fastest manual checkout. |
| Human confirm | All safety checks run, then an **Approve** card appears (alert + dashboard). Approve opens the cart; after buying, tap **I bought it** to record the real price. |
| Auto checkout | Same checks, then it buys automatically, but **only** at stores with an approved checkout interface and only with the global purchasing switch ON. Real stores don't offer one today, so they fall back to Human confirm. The Demo Store supports it, so you can watch it work. |

### Safety checks (Human confirm and Auto checkout)
1. **Verify product**: the store's title must contain your keywords.
2. **Price limit**: at or below both the product's max price and the global max price per item.
3. **Quantity / duplicates**: never more than the max quantity per 24 hours, counting pending requests. A double-tap on Approve can't order twice.
4. **Estimate**: subtotal + tax (your %) + shipping (your default, free over your threshold).
5. **Budgets**: daily, weekly, monthly, total and per-product, counting money held by pending approvals.
6. Approval requests expire after 15 minutes (configurable), so a stale price can't be approved hours later. Everything is re-checked at the moment you approve.

### Emergency stop
Turns the purchasing switch off, cancels every pending approval, and blocks new purchase requests until you clear it. Monitoring and alerts keep working.

## Payment information
The app never asks for, stores or logs card numbers or CVVs. Checkout always happens on the store's own site with the payment method saved in your store account. Logs and alerts are scrubbed of anything that looks like a card number or secret.

## Profit tracking
On **Purchases → Orders & inventory → Edit**, enter an estimated resale price per item and the marketplace fee (eBay is about 13.25%). As you sell, update **Units sold** and **Money received**. The page shows inventory cost, units on hand, realized profit and estimated profit on unsold items.

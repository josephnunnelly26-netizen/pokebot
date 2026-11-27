# Stores and adding products

| Store | How it's checked | Speed | What you need |
|---|---|---|---|
| **Best Buy** | Official Products API | Every 30s+ | Free API key |
| **Walmart** | Official Walmart.io Affiliate API | Every 60s+ | Free Walmart.io + Impact affiliate account |
| **Amazon** | Manual watch + official "Add to Cart" links | none | ASIN for cart links |
| **Target** | Manual watch; optional polite page check | 5 min+ | Opt in on the Stores page |
| **Pokémon Center** | Manual watch | none | (see note) |
| GameStop, Costco, Sam's Club | Manual watch; optional polite page check | 5 min+ | Opt in |
| Other store | Polite page check (schema.org product data) | 3 min+ | Product URL |
| Demo Store | Simulated, for practice | 10s | nothing |

## Best Buy (do this first: it's the most reliable)
1. Go to **developer.bestbuy.com**, click **Get API Key**, and sign up (free). The key arrives by email, sometimes after a short wait.
2. Dashboard → **Stores → Best Buy → Settings & API key**, paste the key, then **Run test** with any SKU and **Save**.
3. Add a product: **Products → Add product**, Store = Best Buy, and paste the **SKU**. That's the number at the end of the product link (`…/6614234.p?skuId=6614234` → `6614234`). Name, price, picture and the cart link fill in automatically on the first check.

Limits: Best Buy allows 5 requests per second and 50,000 per day. At a 30-second interval you can watch about 15 products around the clock within the daily limit (each product uses 2,880 requests/day at 30s). Use 60s for less important items.

## Walmart
Walmart's official product API needs two free accounts and a key file. It takes 20 to 30 minutes and approval can take a few days.
1. Sign up as a publisher at **impact.com** and apply to the **Walmart** affiliate program. Note your publisher ID.
2. Create an account at **walmart.io**, create an application for the **Affiliate API**, and follow their guide to generate an RSA key pair. Upload the public key; keep the private key text.
3. Dashboard → **Stores → Walmart → Settings**: paste Consumer ID, Key version (usually `1`), the private key (the whole `-----BEGIN PRIVATE KEY-----` block) and Publisher ID. Then **Run test** with an item ID.
4. Add products with the **item ID**: the number at the end of the link (`walmart.com/ip/…/123456789` → `123456789`).

> The Walmart module follows Walmart.io's published docs, but I haven't been able to try it with a live key. If the test fails, the error message says why. Send it to me and I'll adjust it.

## Amazon
Amazon's rules forbid automated reading of its pages, and its official product API (Associates / Creators API) only opens after an Associates account makes qualifying sales. So Amazon products are **manual watch**: they appear in your list with budget tracking, and if you enter the **ASIN** (the `B0…` code in the link), the cart link uses Amazon's official "add to cart" form. For drop alerts, turn on notifications in the Amazon app or use "Notify me" on the product page. If you get Associates API access later, a module can be added.

## Target, Pokémon Center, GameStop, Costco, Sam's Club
None of these offer a public stock API. They start as **manual watch**. On the Stores page, **Settings → Allow polite page checks** turns on a slow check that:
- reads only the public product data on the page (the same data search engines read)
- obeys the site's robots.txt and waits 15 seconds or more between requests
- stops for 30 minutes to 6 hours if the store refuses, and alerts you
- never bypasses CAPTCHAs, bot checks or waiting rooms

**Only switch this on if that store's terms of use allow automated access.** Pokémon Center's terms prohibit automated access and it uses a waiting room, so leave it as manual watch and rely on its official email or app announcements. Target's pages build their stock info inside the browser, so even with page checks on, Target items will often show "Unknown".

## Product profile fields
- **Keywords**: words the store's product title must contain (comma separated) before any purchase step starts. This protects against a SKU pointing at the wrong item.
- **Max price / Max quantity / Budget**: hard limits. Purchases that break them are blocked and logged.
- **Priority**: Critical items are checked first and can use the store's minimum interval.
- **Check every**: seconds between checks. The store's minimum always wins.
- **Action** (purchase mode): see [USING.md](USING.md).
- **Duplicate** (⧉ button) copies a profile, paused, so you can switch the store or link. Good for watching the same ETB at several stores.

## Adding a new store (for later)
Each store is one Python file in `backend/app/retailers/`. Copy `generic.py` (page check) or `bestbuy.py` (official API), change `key` and `name`, implement `check()`, and end the file with `MODULE = YourStore()`. After `sudo bash scripts/update.sh` it appears on the Stores page automatically. Or ask me to write it.

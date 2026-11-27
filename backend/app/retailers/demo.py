"""Demo store: a pretend retailer so you can test alerts, approvals, budgets and checkout safely.
It flips products in and out of stock and 'places' fake orders. No real money, no real store."""
import random

from .base import CheckResult, RetailerModule


class Demo(RetailerModule):
    key = "demo"
    name = "Demo Store (practice)"
    homepage = "https://example.com"
    method = "simulated"
    description = "Practice store. Randomly restocks so you can see the whole flow work end to end."
    terms_note = "Nothing here is real. Turn it off once you're comfortable."
    default_enabled = True
    default_request_gap = 0.2
    default_min_interval = 10
    supports_cart_link = True
    supports_checkout = True
    restock_chance = 0.15

    async def check(self, product, creds, http):
        was = bool(product.in_stock)
        in_stock = (random.random() > 0.4) if was else (random.random() < self.restock_chance)
        base = product.msrp or 49.99
        price = round(base * random.choice([1, 1, 1, 1, 0.9, 1.1]), 2)
        return CheckResult(
            in_stock=in_stock, status="in_stock" if in_stock else "out_of_stock", price=price,
            title=product.name, url=product.url or f"https://example.com/p/{product.id}",
            cart_url=self.cart_link(product, 1),
        )

    def cart_link(self, product, qty):
        return f"https://example.com/cart?add={product.id}&qty={qty}"

    async def checkout(self, product, qty, max_total, creds, http):
        total = round((product.price or 0) * qty, 2)
        if total > max_total:
            raise ValueError("Total went above the approved amount")
        return {"order_number": f"DEMO-{random.randint(100000, 999999)}", "total": total}


MODULE = Demo()

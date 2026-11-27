"""Amazon: Amazon does not allow automated reading of its pages. Its official product API requires an
approved Amazon Associates account, so this module is 'manual watch' with official add-to-cart links."""
from .base import RetailerModule


class Amazon(RetailerModule):
    key = "amazon"
    name = "Amazon"
    homepage = "https://www.amazon.com"
    method = "manual"
    description = ("Manual watch. Amazon's rules forbid scraping, and its product API needs an approved Associates "
                   "account. The app keeps your list, budget and one-tap cart links (official 'Add to Cart' form).")
    terms_note = "Tip: turn on Amazon's own app notifications / 'Notify me' for drops."
    default_enabled = True
    supports_cart_link = True

    def cart_link(self, product, qty):
        asin = (product.sku or "").strip()
        return f"https://www.amazon.com/gp/aws/cart/add.html?ASIN.1={asin}&Quantity.1={qty}" if asin else ""


MODULE = Amazon()

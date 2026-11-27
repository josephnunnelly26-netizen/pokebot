"""Walmart: uses the official Walmart.io Affiliate Product API (free with an Impact affiliate account).

Built from Walmart.io's published docs; verify with your own key (see docs/RETAILERS.md)."""
import base64
import time

import httpx
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding

from .base import CheckResult, ConfigError, CredentialField, RetailerModule, TransientError, raise_for_status

API = "https://developer.api.walmart.com/api-proxy/service/affil/product/v2"


def sign(consumer_id: str, key_version: str, private_key_pem: str, ts_ms: str) -> str:
    # Walmart signs the sorted header values joined by newlines, with a trailing newline.
    msg = f"{consumer_id}\n{ts_ms}\n{key_version}\n".encode()
    try:
        key = serialization.load_pem_private_key(private_key_pem.encode(), password=None)
    except (ValueError, TypeError) as e:
        raise ConfigError("Walmart private key could not be read. Paste the whole PEM text.") from e
    sig = key.sign(msg, padding.PKCS1v15(), hashes.SHA256())
    return base64.b64encode(sig).decode()


STOCK = {"available": ("in_stock", True), "limited supply": ("limited", True), "last few items": ("limited", True),
         "not available": ("out_of_stock", False)}


class Walmart(RetailerModule):
    key = "walmart"
    name = "Walmart"
    homepage = "https://www.walmart.com"
    method = "official_api"
    description = "Official Walmart.io Affiliate Product API (needs consumer ID, key version, private key, publisher ID)."
    terms_note = "Walmart.io allows 5,000 calls/day by default. Keep intervals at 60s+ for a handful of items."
    credential_fields = [
        CredentialField("consumer_id", "Consumer ID", secret=False),
        CredentialField("key_version", "Key version", secret=False, help="Usually 1"),
        CredentialField("private_key", "Private key (PEM)", multiline=True),
        CredentialField("publisher_id", "Impact publisher ID", secret=False),
    ]
    default_enabled = True
    default_request_gap = 2.0
    default_min_interval = 60
    supports_cart_link = True

    async def check(self, product, creds, http):
        need = ["consumer_id", "key_version", "private_key"]
        if any(not creds.get(k) for k in need):
            raise ConfigError("Walmart API credentials are incomplete. Add them on the Retailers page.")
        ts = str(int(time.time() * 1000))
        headers = {
            "WM_CONSUMER.ID": creds["consumer_id"], "WM_CONSUMER.INTIMESTAMP": ts,
            "WM_SEC.KEY_VERSION": str(creds["key_version"]),
            "WM_SEC.AUTH_SIGNATURE": sign(creds["consumer_id"], str(creds["key_version"]), creds["private_key"], ts),
        }
        params = {}
        if creds.get("publisher_id"):
            params["publisherId"] = creds["publisher_id"]
        if product.sku:
            url = f"{API}/items/{product.sku.strip()}"
        elif product.upc:
            url, params["upc"] = f"{API}/items", product.upc.strip()
        else:
            raise ConfigError("Walmart products need the item ID (the number at the end of the product link).")
        try:
            r = await http.get(url, headers=headers, params=params, timeout=15)
        except (httpx.TimeoutException, httpx.NetworkError) as e:
            raise TransientError(f"Walmart API network problem ({type(e).__name__}).") from e
        raise_for_status(r, "Walmart")
        data = r.json()
        if "items" in data:
            if not data["items"]:
                raise ConfigError("Walmart has no item with that UPC.")
            data = data["items"][0]
        status, in_stock = STOCK.get(str(data.get("stock", "")).lower(), ("unknown", None))
        if data.get("availableOnline") is False:
            status, in_stock = "out_of_stock", False
        return CheckResult(
            in_stock=in_stock, status=status, price=data.get("salePrice"), msrp=data.get("msrp"),
            title=data.get("name", ""), image_url=data.get("largeImage") or data.get("mediumImage") or "",
            url=data.get("productUrl") or product.url, cart_url=self.cart_link(product, 1, data.get("itemId")),
            extra={"seller": data.get("sellerInfo", "")},
        )

    def cart_link(self, product, qty, item_id=None):
        item_id = item_id or product.sku
        return f"https://affil.walmart.com/cart/addToCart?items={item_id}|{qty}" if item_id else ""


MODULE = Walmart()

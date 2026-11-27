"""Best Buy: uses the official Best Buy Products API (free key from developer.bestbuy.com)."""
from .base import (
    BlockedError, CheckResult, ConfigError, CredentialField, RetailerModule, TransientError, raise_for_status,
)
import httpx

API = "https://api.bestbuy.com/v1"
FIELDS = "sku,name,salePrice,regularPrice,onlineAvailability,orderable,image,largeFrontImage,url,addToCartUrl,upc"

ORDERABLE = {
    "available": ("in_stock", True), "preorder": ("preorder", True), "soldout": ("out_of_stock", False),
    "comingsoon": ("coming_soon", False), "backorder": ("backorder", False), "specialorder": ("limited", True),
}


class BestBuy(RetailerModule):
    key = "bestbuy"
    name = "Best Buy"
    homepage = "https://www.bestbuy.com"
    method = "official_api"
    description = "Official Best Buy Products API. Most reliable option. Needs a free API key."
    terms_note = "Uses Best Buy's developer API within its published limits (5 requests/second, 50,000/day)."
    credential_fields = [CredentialField("api_key", "API key", help="Get one free at https://developer.bestbuy.com")]
    default_enabled = True
    default_request_gap = 1.0
    default_min_interval = 30
    supports_cart_link = True

    async def check(self, product, creds, http: httpx.AsyncClient) -> CheckResult:
        key = creds.get("api_key")
        if not key:
            raise ConfigError("Best Buy API key is missing. Add it on the Retailers page.")
        sku = (product.sku or "").strip()
        if sku:
            url = f"{API}/products/{sku}.json"
        elif product.upc:
            url = f"{API}/products(upc={product.upc.strip()})"
        else:
            raise ConfigError("Best Buy products need a SKU (the number in the product link after 'skuId=').")
        try:
            r = await http.get(url, params={"apiKey": key, "show": FIELDS, "format": "json"}, timeout=15)
        except (httpx.TimeoutException, httpx.NetworkError) as e:
            raise TransientError(f"Best Buy API network problem ({type(e).__name__}).") from e
        if r.status_code == 403 and "invalid" in r.text.lower():
            raise ConfigError("Best Buy says the API key is invalid.")
        if r.status_code == 403 and "quota" in r.text.lower():
            raise BlockedError("Best Buy API daily quota reached. Lower check frequency.", 3600)
        raise_for_status(r, "Best Buy")
        data = r.json()
        if "products" in data:
            if not data["products"]:
                raise ConfigError("Best Buy has no product with that UPC.")
            data = data["products"][0]
        status, in_stock = ORDERABLE.get(str(data.get("orderable", "")).lower(), ("unknown", None))
        if data.get("onlineAvailability") is True and in_stock is None:
            status, in_stock = "in_stock", True
        if data.get("onlineAvailability") is False and status == "in_stock":
            status, in_stock = "out_of_stock", False
        return CheckResult(
            in_stock=in_stock, status=status, price=data.get("salePrice"), msrp=data.get("regularPrice"),
            title=data.get("name", ""), image_url=data.get("largeFrontImage") or data.get("image") or "",
            url=data.get("url", ""), cart_url=self.cart_link(product, 1, data.get("sku")),
        )

    def cart_link(self, product, qty, sku=None):
        sku = sku or product.sku
        return f"https://api.bestbuy.com/click/-/{sku}/cart" if sku else ""


MODULE = BestBuy()

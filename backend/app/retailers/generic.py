"""Any other store: reads the standard product data (schema.org) that the page publishes for search engines.
Respects robots.txt, sends an honest user agent, and backs off if the store refuses."""
from ..config import get_settings
from .base import CheckResult, ConfigError, RetailerModule, parse_structured_data, polite_get


class PageCheck(RetailerModule):
    key = "generic"
    name = "Other store (page check)"
    method = "page_check"
    description = ("Polite page check: reads the public product data on the page. Respects robots.txt and "
                   "store rate limits. Works on many smaller stores.")
    terms_note = "Only enable for stores whose terms allow automated checks."
    default_request_gap = 10.0
    default_min_interval = 180

    async def check(self, product, creds, http) -> CheckResult:
        if not product.url:
            raise ConfigError("Page checks need the product URL.")
        html = await polite_get(http, product.url, self.name, get_settings().user_agent)
        res = parse_structured_data(html)
        res.url = product.url
        res.cart_url = self.cart_link(product, 1)
        if res.in_stock is None and res.price is None and not res.title:
            res.status = "unknown"
        return res


MODULE = PageCheck()

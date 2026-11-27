"""Shared pieces every retailer module builds on.

To add a store: copy `generic.py` (page check) or `bestbuy.py` (official API) into a new file
in this folder, change `key`/`name`, and set `MODULE = YourClass()` at the bottom. It is picked
up automatically on the next restart. See docs/RETAILERS.md.
"""
from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass, field
from html import unescape
from urllib.parse import urlparse
from urllib.robotparser import RobotFileParser

import httpx


@dataclass
class CheckResult:
    in_stock: bool | None
    status: str = "unknown"  # in_stock | out_of_stock | preorder | limited | unknown
    price: float | None = None
    title: str = ""
    image_url: str = ""
    url: str = ""
    cart_url: str = ""
    msrp: float | None = None
    extra: dict = field(default_factory=dict)


class RetailerError(Exception):
    """Base error. `retryable` errors are retried a few times with backoff."""
    retryable = False


class TransientError(RetailerError):
    retryable = True


class BlockedError(RetailerError):
    """The store refused us (403, 429, CAPTCHA, robots.txt). We back off. We never try to get around it."""

    def __init__(self, msg: str, retry_after: float | None = None):
        super().__init__(msg)
        self.retry_after = retry_after


class ConfigError(RetailerError):
    """Missing/invalid API key or product info. Needs you to fix a setting."""


class NotSupported(RetailerError):
    pass


@dataclass
class CredentialField:
    name: str
    label: str
    secret: bool = True
    help: str = ""
    multiline: bool = False


class RetailerModule:
    key: str = ""
    name: str = ""
    homepage: str = ""
    # official_api | page_check | manual | simulated
    method: str = "manual"
    description: str = ""
    terms_note: str = ""
    credential_fields: list[CredentialField] = []
    default_enabled: bool = False
    default_request_gap: float = 5.0
    default_min_interval: int = 120
    supports_cart_link: bool = False
    # Page-check stores: checks run only after you opt in on the Stores page.
    optional_page_check: bool = False
    # True only where the store provides an approved way for software to place the order.
    supports_checkout: bool = False

    # ---- to implement ----
    async def check(self, product, creds: dict, http: httpx.AsyncClient) -> CheckResult:
        raise NotSupported(
            f"{self.name} has no approved automated stock check. Use manual watching and one-tap links."
        )

    def cart_link(self, product, qty: int) -> str:
        return ""

    async def add_to_cart(self, product, qty: int, creds: dict, http: httpx.AsyncClient) -> str:
        """Return a cart URL or raise NotSupported."""
        link = self.cart_link(product, qty)
        if link:
            return link
        raise NotSupported(f"{self.name} does not support adding to cart from outside its site.")

    async def checkout(self, product, qty: int, max_total: float, creds: dict, http) -> dict:
        """Place an order through an approved interface. Return {'order_number':..., 'total':...}."""
        raise NotSupported(f"{self.name} does not offer an approved checkout interface.")

    def info(self) -> dict:
        return {
            "key": self.key, "name": self.name, "homepage": self.homepage, "method": self.method,
            "description": self.description, "terms_note": self.terms_note,
            "supports_cart_link": self.supports_cart_link, "optional_page_check": self.optional_page_check, "supports_checkout": self.supports_checkout,
            "credential_fields": [f.__dict__ for f in self.credential_fields],
        }


# ---------------- helpers for polite page checks ----------------
_robots_cache: dict[str, tuple[float, RobotFileParser | None]] = {}
CAPTCHA_MARKERS = (
    "captcha", "are you a robot", "verify you are human", "access denied", "px-captcha",
    "incapsula", "_incapsula_resource", "request unsuccessful", "please enable js and disable any ad blocker",
)


async def robots_allows(http: httpx.AsyncClient, url: str, user_agent: str) -> bool:
    p = urlparse(url)
    base = f"{p.scheme}://{p.netloc}"
    cached = _robots_cache.get(base)
    if cached and time.time() - cached[0] < 6 * 3600:
        rp = cached[1]
    else:
        rp = RobotFileParser()
        try:
            r = await http.get(base + "/robots.txt", timeout=10)
            if r.status_code >= 400:
                rp = None  # no robots.txt -> allowed
            else:
                rp.parse(r.text.splitlines())
        except httpx.HTTPError:
            rp = None
        _robots_cache[base] = (time.time(), rp)
    return True if rp is None else rp.can_fetch(user_agent, url)


def raise_for_status(r: httpx.Response, store: str):
    if r.status_code in (401, 403):
        raise BlockedError(f"{store} refused the request (HTTP {r.status_code}).", _retry_after(r))
    if r.status_code == 429:
        raise BlockedError(f"{store} asked us to slow down (HTTP 429).", _retry_after(r))
    if r.status_code == 404:
        raise ConfigError(f"{store} says this product doesn't exist (HTTP 404). Check the URL/SKU.")
    if r.status_code >= 500:
        raise TransientError(f"{store} server error (HTTP {r.status_code}).")
    if r.status_code >= 400:
        raise RetailerError(f"{store} returned HTTP {r.status_code}.")


def _retry_after(r: httpx.Response) -> float | None:
    v = r.headers.get("retry-after")
    try:
        return float(v) if v else None
    except ValueError:
        return None


async def polite_get(http: httpx.AsyncClient, url: str, store: str, user_agent: str) -> str:
    if not url.startswith(("http://", "https://")):
        raise ConfigError("Product URL must start with https://")
    if not await robots_allows(http, url, user_agent):
        raise BlockedError(f"{store}'s robots.txt does not allow automated checks of this page.", 24 * 3600)
    try:
        r = await http.get(url, timeout=20, follow_redirects=True)
    except (httpx.TimeoutException, httpx.NetworkError) as e:
        raise TransientError(f"{store}: network problem ({type(e).__name__}).") from e
    raise_for_status(r, store)
    body = r.text
    low = body[:20000].lower()
    if any(m in low for m in CAPTCHA_MARKERS) and "application/ld+json" not in low:
        raise BlockedError(f"{store} showed a bot check / CAPTCHA page. Backing off (we never bypass these).")
    return body


_LD = re.compile(r'<script[^>]+type=["\']application/ld\+json["\'][^>]*>(.*?)</script>', re.S | re.I)
_META = re.compile(r'<meta[^>]+(?:property|name)=["\']([^"\']+)["\'][^>]+content=["\']([^"\']*)["\']', re.I)

AVAIL = {
    "instock": ("in_stock", True), "onlineonly": ("in_stock", True), "limitedavailability": ("limited", True),
    "instoreonly": ("in_store_only", False), "outofstock": ("out_of_stock", False), "soldout": ("out_of_stock", False),
    "discontinued": ("out_of_stock", False), "preorder": ("preorder", True), "presale": ("preorder", True),
    "backorder": ("backorder", False),
}


def _iter_nodes(obj):
    if isinstance(obj, list):
        for o in obj:
            yield from _iter_nodes(o)
    elif isinstance(obj, dict):
        yield obj
        for k in ("@graph", "mainEntity", "itemListElement"):
            if k in obj:
                yield from _iter_nodes(obj[k])


def _is_type(node, name):
    t = node.get("@type")
    return t == name or (isinstance(t, list) and name in t)


def _to_price(v) -> float | None:
    if v is None:
        return None
    try:
        return round(float(str(v).replace("$", "").replace(",", "").strip()), 2)
    except ValueError:
        return None


def parse_structured_data(html: str) -> CheckResult:
    """Read standard schema.org Product data that stores publish for search engines."""
    product = None
    for block in _LD.findall(html):
        try:
            data = json.loads(unescape(block.strip()))
        except (ValueError, TypeError):
            continue
        for node in _iter_nodes(data):
            if _is_type(node, "Product"):
                product = node
                break
        if product:
            break
    metas = {k.lower(): v for k, v in _META.findall(html)}
    res = CheckResult(in_stock=None)
    if product:
        res.title = str(product.get("name", ""))
        img = product.get("image")
        if isinstance(img, list):
            img = img[0] if img else ""
        if isinstance(img, dict):
            img = img.get("url", "")
        res.image_url = str(img or "")
        offers = product.get("offers") or []
        if isinstance(offers, dict):
            offers = offers.get("offers", [offers]) if _is_type(offers, "AggregateOffer") and "offers" in offers else [offers]
        best_status = None
        for o in offers:
            if not isinstance(o, dict):
                continue
            price = _to_price(o.get("price") or o.get("lowPrice"))
            if price is not None and (res.price is None or price < res.price):
                res.price = price
            avail = str(o.get("availability", "")).rsplit("/", 1)[-1].lower()
            if avail in AVAIL:
                st = AVAIL[avail]
                if best_status is None or (st[1] and not best_status[1]):
                    best_status = st
        if best_status:
            res.status, res.in_stock = best_status
    if not res.title:
        res.title = unescape(metas.get("og:title", ""))
    if not res.image_url:
        res.image_url = metas.get("og:image", "")
    if res.price is None:
        res.price = _to_price(metas.get("product:price:amount") or metas.get("og:price:amount"))
    if res.in_stock is None:
        av = metas.get("product:availability", "").lower().replace(" ", "")
        if av in AVAIL:
            res.status, res.in_stock = AVAIL[av]
    return res

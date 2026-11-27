import asyncio

import httpx
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

from app.models import Product
from app.retailers import registry
from app.retailers.base import BlockedError, ConfigError, NotSupported


def call(mod, product, creds, handler):
    async def go():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
            return await mod.check(product, creds, http)
    return asyncio.run(go())


def test_bestbuy_api():
    def handler(req):
        assert req.url.path == "/v1/products/6543210.json" and req.url.params["apiKey"] == "K"
        return httpx.Response(200, json={"sku": 6543210, "name": "Pokémon ETB", "salePrice": 49.99,
                                         "regularPrice": 49.99, "onlineAvailability": True, "orderable": "Available",
                                         "image": "https://img", "url": "https://bestbuy.com/x"})
    res = call(registry.get("bestbuy"), Product(sku="6543210"), {"api_key": "K"}, handler)
    assert res.in_stock and res.price == 49.99 and "6543210/cart" in res.cart_url


def test_bestbuy_sold_out_and_errors():
    sold = lambda req: httpx.Response(200, json={"name": "x", "salePrice": 1, "onlineAvailability": False,  # noqa
                                                 "orderable": "SoldOut"})
    assert call(registry.get("bestbuy"), Product(sku="1"), {"api_key": "K"}, sold).in_stock is False
    with pytest.raises(ConfigError):
        call(registry.get("bestbuy"), Product(sku="1"), {}, sold)
    with pytest.raises(BlockedError):
        call(registry.get("bestbuy"), Product(sku="1"), {"api_key": "K"}, lambda r: httpx.Response(429))


def test_walmart_signed_request():
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    pem = key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                            serialization.NoEncryption()).decode()

    def handler(req):
        assert req.headers["WM_CONSUMER.ID"] == "cid" and req.headers["WM_SEC.AUTH_SIGNATURE"]
        return httpx.Response(200, json={"itemId": 555, "name": "Pokémon Tin", "salePrice": 24.97,
                                         "stock": "Available", "availableOnline": True})
    res = call(registry.get("walmart"), Product(sku="555"),
               {"consumer_id": "cid", "key_version": "1", "private_key": pem}, handler)
    assert res.in_stock and res.price == 24.97 and "555|1" in res.cart_url


def test_amazon_is_manual_with_cart_link():
    amz = registry.get("amazon")
    with pytest.raises(NotSupported):
        call(amz, Product(sku="B0TEST"), {}, lambda r: httpx.Response(200))
    assert "ASIN.1=B0TEST" in amz.cart_link(Product(sku="B0TEST"), 2)


def test_page_check_respects_robots_and_captcha():
    from app.retailers import base
    base._robots_cache.clear()

    def handler(req):
        if req.url.path == "/robots.txt":
            return httpx.Response(200, text="User-agent: *\nDisallow: /private/")
        if req.url.path.startswith("/captcha"):
            return httpx.Response(200, text="<html>Please verify you are human (captcha)</html>")
        return httpx.Response(200, text='<script type="application/ld+json">{"@type":"Product","name":"ETB",'
                                        '"offers":{"price":"49.99","availability":"InStock"}}</script>')
    g = registry.get("generic")
    assert call(g, Product(url="https://shop.test/p/1"), {}, handler).in_stock is True
    with pytest.raises(BlockedError):
        call(g, Product(url="https://shop.test/private/1"), {}, handler)
    with pytest.raises(BlockedError):
        call(g, Product(url="https://shop.test/captcha"), {}, handler)

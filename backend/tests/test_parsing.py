from app.retailers.base import parse_structured_data
from app.security import redact


def test_jsonld_in_stock():
    html = '''<html><head><script type="application/ld+json">{"@context":"https://schema.org","@type":"Product",
    "name":"Pokemon TCG Elite Trainer Box","image":["https://x/img.jpg"],
    "offers":{"@type":"Offer","price":"49.99","availability":"https://schema.org/InStock"}}</script></head></html>'''
    r = parse_structured_data(html)
    assert r.in_stock is True and r.price == 49.99 and r.status == "in_stock"
    assert r.title.startswith("Pokemon") and r.image_url == "https://x/img.jpg"


def test_jsonld_graph_out_of_stock():
    html = '''<script type="application/ld+json">{"@graph":[{"@type":"WebPage"},{"@type":"Product","name":"Tin",
    "offers":[{"@type":"Offer","price":24.99,"availability":"http://schema.org/OutOfStock"}]}]}</script>'''
    r = parse_structured_data(html)
    assert r.in_stock is False and r.status == "out_of_stock" and r.price == 24.99


def test_meta_fallback():
    html = '<meta property="og:title" content="Booster Bundle"><meta property="product:price:amount" content="26.94">'
    r = parse_structured_data(html)
    assert r.title == "Booster Bundle" and r.price == 26.94 and r.in_stock is None


def test_redaction():
    s = redact("card 4111 1111 1111 1111 key apiKey=abc123 https://discord.com/api/webhooks/1/SECRET")
    assert "4111" not in s and "abc123" not in s and "SECRET" not in s

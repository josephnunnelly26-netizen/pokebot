from sqlalchemy.orm import Session

from ..models import Product, Retailer
from ..retailers import registry


def sync_retailers(db: Session):
    """Make sure every retailer module has a row in the database."""
    for key, mod in registry.all_modules().items():
        row = db.get(Retailer, key)
        if row is None:
            db.add(Retailer(key=key, name=mod.name, enabled=mod.default_enabled,
                            request_gap_seconds=mod.default_request_gap,
                            min_interval_seconds=mod.default_min_interval, credentials_enc={},
                            status="idle" if mod.default_enabled else "disabled"))
        else:
            row.name = mod.name
    db.flush()


DEMO_PRODUCTS = [
    dict(name="Prismatic Evolutions Elite Trainer Box", category="etb", msrp=49.99, max_price=60,
         priority="critical", purchase_mode="human_confirm", max_quantity=2,
         image_url="https://images.pokemontcg.io/sv8pt5/logo.png"),
    dict(name="Surging Sparks Booster Bundle", category="booster_bundle", msrp=26.94, max_price=30,
         priority="high", purchase_mode="auto_checkout", max_quantity=1),
    dict(name="Scarlet & Violet 151 Booster Box (Japanese)", category="japanese", language="japanese",
         msrp=59.99, max_price=80, priority="normal", purchase_mode="alert"),
    dict(name="Pokémon Center Exclusive Pikachu Tin", category="pokemon_center_exclusive", msrp=24.99,
         priority="low", purchase_mode="cart_assist"),
]


def seed_demo(db: Session):
    if db.query(Product).filter(Product.retailer_key == "demo").count():
        return
    for d in DEMO_PRODUCTS:
        db.add(Product(retailer_key="demo", interval_seconds=20, url="https://example.com/demo",
                       keywords="", **d))
    db.flush()

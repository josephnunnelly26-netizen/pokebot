from sqlalchemy import inspect, text

from app.db import engine, init_db


def test_missing_column_is_added():
    with engine.begin() as c:
        c.execute(text("ALTER TABLE retailers DROP COLUMN page_checks_allowed"))
    assert "page_checks_allowed" not in {x["name"] for x in inspect(engine).get_columns("retailers")}
    init_db()
    assert "page_checks_allowed" in {x["name"] for x in inspect(engine).get_columns("retailers")}
    with engine.connect() as c:
        assert c.execute(text("select page_checks_allowed from retailers where key='target'")).scalar() in (0, False)

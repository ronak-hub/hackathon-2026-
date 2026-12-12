import os
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text

backend_dir = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(backend_dir))
alembic_ini = backend_dir / "alembic.ini"
revision_one = "df8fdffb2aa6"
revision_two = "56551cfe2ef9"


def migrate(database: Path, revision: str) -> None:
    os.environ["DATABASE_URL"] = f"sqlite:///{database.as_posix()}"
    command.upgrade(Config(str(alembic_ini)), revision)


def insert_user(connection, user_id: str) -> None:
    connection.execute(
        text("INSERT INTO users (id, phone, name, role, is_verified, is_active, created_at) VALUES (:id, :phone, '', 'shop_owner', 0, 1, :created)"),
        {"id": user_id, "phone": f"+1999{user_id[:8]}", "created": datetime.now(UTC).isoformat()},
    )


def test_refresh_token_migration_backfills_existing_sessions(tmp_path):
    database = tmp_path / "legacy-refresh.db"
    migrate(database, revision_one)
    user_id = str(uuid4())
    token_id = str(uuid4())
    now = datetime.now(UTC)
    engine = create_engine(f"sqlite:///{database.as_posix()}")
    with engine.begin() as connection:
        insert_user(connection, user_id)
        connection.execute(
            text("INSERT INTO refresh_tokens (id, user_id, family_id, token_hash, csrf_hash, expires_at, revoked_at, replaced_by, created_at) VALUES (:id, :user, :family, :hash, :csrf, :expires, NULL, NULL, :created)"),
            {"id": token_id, "user": user_id, "family": str(uuid4()), "hash": uuid4().hex, "csrf": uuid4().hex, "expires": (now + timedelta(days=7)).isoformat(), "created": now.isoformat()},
        )
    migrate(database, revision_two)
    with engine.connect() as connection:
        access_token_id = connection.scalar(text("SELECT access_token_id FROM refresh_tokens WHERE id = :id"), {"id": token_id})
    assert access_token_id


def test_inventory_migration_backfills_received_quantity(tmp_path):
    database = tmp_path / "legacy-stock.db"
    migrate(database, revision_two)
    user_id = str(uuid4())
    product_id = str(uuid4())
    batch_id = str(uuid4())
    now = datetime.now(UTC)
    engine = create_engine(f"sqlite:///{database.as_posix()}")
    with engine.begin() as connection:
        insert_user(connection, user_id)
        connection.execute(
            text("INSERT INTO products (id, owner_id, name, category, unit, reorder_level, is_food) VALUES (:id, :owner, 'Rice', 'Staples', 'kg', 2, 0)"),
            {"id": product_id, "owner": user_id},
        )
        connection.execute(
            text("INSERT INTO stock_batches (id, product_id, qty_remaining, expiry_date, received_at) VALUES (:id, :product, 6.5, NULL, :received)"),
            {"id": batch_id, "product": product_id, "received": now.isoformat()},
        )
    migrate(database, "head")
    with engine.connect() as connection:
        received_quantity = connection.scalar(text("SELECT qty_received FROM stock_batches WHERE id = :id"), {"id": batch_id})
    assert received_quantity == 6.5

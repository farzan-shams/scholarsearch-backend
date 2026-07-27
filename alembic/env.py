"""
Alembic environment script.

This file runs every time you execute `alembic revision --autogenerate`
or `alembic upgrade`. It's been modified from Alembic's default
generated version in two ways:

1. It imports DATABASE_URL from app/database.py instead of reading a
   hardcoded URL from alembic.ini — so the connection string (and its
   password) lives in exactly one place: your .env file.

2. It imports Base (and your model classes) so Alembic's
   "autogenerate" feature can compare your Python model definitions
   against the live database and generate the correct CREATE TABLE /
   ALTER TABLE statements automatically, rather than you writing raw
   SQL migrations by hand.
"""
from logging.config import fileConfig

from alembic import context
from sqlalchemy import engine_from_config, pool

import sys
import os

sys.path.insert(0, os.getcwd())

from app.database import DATABASE_URL, Base  # noqa: E402
from app.models import paper, author, venue, citation, external_id, oa_location, paper_author  # noqa: E402, F401

config = context.config

# Override the sqlalchemy.url from alembic.ini with our real one,
# built from .env via app/database.py
config.set_main_option("sqlalchemy.url", DATABASE_URL)

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# This is the metadata object Alembic compares against the live
# database when autogenerating migrations.
target_metadata = Base.metadata


def run_migrations_offline() -> None:
    """Run migrations in 'offline' mode (generates SQL without a live DB connection)."""
    url = config.get_main_option("sqlalchemy.url")
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Run migrations in 'online' mode (connects directly to the database)."""
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )

    with connectable.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata)

        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
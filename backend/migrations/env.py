"""Alembic environment. The database URL comes from DATABASE_URL (or .env), never from alembic.ini."""

from logging.config import fileConfig

from alembic import context

from backend.app import models  # noqa: F401  (registers the tables)
from backend.app.db import Base, configure

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def run_migrations_offline():
    from backend.app.config import get_config

    context.configure(
        url=get_config().db_url,
        target_metadata=target_metadata,
        literal_binds=True,
        render_as_batch=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online():
    engine = config.attributes.get("connection") or configure()
    with engine.connect() as connection:
        # batch mode lets ALTER TABLE migrations run on SQLite as well as PostgreSQL
        context.configure(connection=connection, target_metadata=target_metadata, render_as_batch=True)
        with context.begin_transaction():
            context.run_migrations()
        connection.commit()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()

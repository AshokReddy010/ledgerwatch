"""Alembic environment: the database URL comes from the app's settings (DATABASE_URL)."""

from alembic import context
from sqlalchemy import pool

from app.ops.database import make_engine
from app.ops.models import Base
from app.settings import Settings

url = context.config.attributes.get("url") or Settings().database_url


def run() -> None:
    if context.is_offline_mode():
        context.configure(url=url, target_metadata=Base.metadata, literal_binds=True)
        with context.begin_transaction():
            context.run_migrations()
        return
    engine = make_engine(url) if url.startswith("sqlite") else make_engine(url).execution_options()
    with engine.connect() as connection:
        context.configure(
            connection=connection, target_metadata=Base.metadata, render_as_batch=url.startswith("sqlite")
        )
        with context.begin_transaction():
            context.run_migrations()
    engine.dispose()


_ = pool
run()

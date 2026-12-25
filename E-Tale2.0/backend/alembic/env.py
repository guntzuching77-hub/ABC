from alembic import context

from app import config, main, models  # noqa: F401  (mendaftarkan tabel)
from app.db import Base, engine

if context.is_offline_mode():
    context.configure(url=config.DATABASE_URL, target_metadata=Base.metadata, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()
else:
    with engine.connect() as connection:
        context.configure(connection=connection, target_metadata=Base.metadata)
        with context.begin_transaction():
            context.run_migrations()

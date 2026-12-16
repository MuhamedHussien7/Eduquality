from logging.config import fileConfig

from alembic import context
from sqlalchemy import create_engine

from app.core.config import get_settings
from app.models import Base

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata

# Indexes that use SQL expressions (lower(email), COALESCE(...), DESC). The model generator
# cannot represent them, so autogenerate must leave them alone instead of trying to drop them.
EXPRESSION_INDEXES = {"uq_users_email", "uq_roles_code", "uq_user_roles_scope", "idx_audit_logs_created"}


def include_object(obj, name, type_, reflected, compare_to):
    if type_ == "index" and name in EXPRESSION_INDEXES:
        return False
    return True
DATABASE_URL = get_settings().database_url


def run_migrations_offline() -> None:
    context.configure(url=DATABASE_URL, target_metadata=target_metadata, literal_binds=True,
                      include_object=include_object)
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    engine = create_engine(DATABASE_URL)
    with engine.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata,
                          include_object=include_object)
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()

import os

from alembic import context
from sqlalchemy import create_engine
from sqlalchemy.pool import NullPool

from hiristai_database.config import database_url
from hiristai_database.models import Base


def include_name(name, type_, parent_names):
    return (
        type_ != "table"
        or parent_names["schema_qualified_table_name"] in Base.metadata.tables
    )


config = context.config
url = config.attributes.get("url") or database_url(os.environ, direct=True)
engine = create_engine(
    url, poolclass=NullPool, hide_parameters=True, connect_args={"connect_timeout": 5}
)
try:
    with engine.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=Base.metadata,
            include_name=include_name,
        )
        with context.begin_transaction():
            context.run_migrations()
finally:
    engine.dispose()

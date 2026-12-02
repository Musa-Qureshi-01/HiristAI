from sqlalchemy import create_engine, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.pool import NullPool

from .migration import expected_revisions


class DatabaseProbe:
    def __init__(self, url):
        self.revisions = expected_revisions()
        self.engine = create_engine(
            url,
            poolclass=NullPool,
            connect_args={"connect_timeout": 2},
            hide_parameters=True,
        )

    def check(self):
        try:
            with self.engine.begin() as connection:
                connection.execute(text("SET LOCAL statement_timeout = '1s'"))
                revisions = set(
                    connection.scalars(text("SELECT version_num FROM alembic_version"))
                )
            return revisions == self.revisions
        except SQLAlchemyError:
            return False

    def close(self):
        self.engine.dispose()

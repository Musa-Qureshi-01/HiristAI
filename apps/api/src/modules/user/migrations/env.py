from alembic import context
from dotenv import load_dotenv
from sqlalchemy import create_engine
from src.modules.user.config import database_url
from src.modules.user.models import Base

load_dotenv()
with create_engine(database_url()).connect() as connection:
    context.configure(connection=connection, target_metadata=Base.metadata)
    with context.begin_transaction():
        context.run_migrations()

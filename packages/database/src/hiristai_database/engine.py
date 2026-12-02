from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

POOL_OPTIONS = {
    "pool_pre_ping": True,
    "pool_size": 3,
    "max_overflow": 0,
    "pool_timeout": 10,
    "connect_args": {"connect_timeout": 5},
    "hide_parameters": True,
}


def application_engine(url):
    return create_engine(url, **POOL_OPTIONS)


def make_sessions(engine):
    return sessionmaker(engine, expire_on_commit=False)

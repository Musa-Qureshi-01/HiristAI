import os

from hiristai_database import config


def required(name: str) -> str:
    return config.required(os.environ, name)


def service_url(name: str) -> str:
    return config.service_url(os.environ, name)


def database_url():
    return config.database_url(os.environ)

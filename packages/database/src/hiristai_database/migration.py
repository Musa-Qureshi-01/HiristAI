from alembic.config import Config
from alembic.script import ScriptDirectory


def migration_config():
    config = Config()
    config.set_main_option("script_location", "hiristai_database:migrations")
    return config


def expected_revisions():
    return set(ScriptDirectory.from_config(migration_config()).get_heads())

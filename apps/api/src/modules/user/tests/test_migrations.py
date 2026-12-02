from uuid import uuid4

from alembic import command
from hiristai_database.migration import migration_config
from sqlalchemy import create_engine, inspect, text


def test_packaged_history_preserves_existing_revision(database):
    url = database.replace("postgresql://", "postgresql+psycopg://", 1)
    config = migration_config()
    config.attributes["url"] = url
    engine = create_engine(url)
    identity = uuid4()
    try:
        with engine.begin() as connection:
            connection.execute(text("CREATE TABLE external_table (id int PRIMARY KEY)"))
            connection.execute(
                text("""
                    INSERT INTO candidate_profiles (id, clerk_id, event_time, event_id, deleted)
                    VALUES (:id, 'user_migration', 0, '', false)
                """),
                {"id": identity},
            )
        command.upgrade(config, "head")
        command.check(config)
        with engine.connect() as connection:
            assert (
                connection.scalar(text("SELECT version_num FROM alembic_version"))
                == "0001_profiles"
            )
            assert (
                connection.scalar(
                    text(
                        "SELECT id FROM candidate_profiles WHERE clerk_id = 'user_migration'"
                    )
                )
                == identity
            )
            schema = inspect(connection)
            assert {
                fk["name"] for fk in schema.get_foreign_keys("candidate_profiles")
            } == {"fk_current_resume"}
            assert {
                index["name"] for index in schema.get_indexes("candidate_uploads")
            } == {"ix_candidate_uploads_created_at", "ix_candidate_uploads_profile_id"}
            assert schema.has_table("external_table")
    finally:
        engine.dispose()

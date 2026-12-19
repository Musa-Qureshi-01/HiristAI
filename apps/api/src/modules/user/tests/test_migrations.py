from uuid import uuid4

from alembic import command
from hiristai_database.migration import expected_revisions, migration_config
from sqlalchemy import create_engine, inspect, make_url, text


def test_packaged_history_preserves_existing_revision(database):
    url = make_url(database).set(drivername="postgresql+psycopg")
    schema_name = "resume_migration_" + uuid4().hex
    url = url.update_query_dict({"options": f"-csearch_path={schema_name},public"})
    config = migration_config()
    config.attributes["url"] = url
    engine = create_engine(url)
    identity = uuid4()
    upload_id = uuid4()
    try:
        with engine.begin() as connection:
            connection.execute(text(f"CREATE SCHEMA {schema_name}"))
        command.upgrade(config, "0001_profiles")
        with engine.begin() as connection:
            connection.execute(text("CREATE TABLE external_table (id int PRIMARY KEY)"))
            connection.execute(
                text("""
                    INSERT INTO candidate_profiles (id, clerk_id, event_time, event_id, deleted)
                    VALUES (:id, 'user_migration', 0, '', false)
                """),
                {"id": identity},
            )
            connection.execute(
                text("""
                    INSERT INTO candidate_uploads (id, profile_id, filename, digest)
                    VALUES (:upload, :owner, 'old.pdf', 'digest')
                """),
                {"upload": upload_id, "owner": identity},
            )
            connection.execute(
                text(
                    "UPDATE candidate_profiles SET resume_id = :upload WHERE id = :owner"
                ),
                {"upload": upload_id, "owner": identity},
            )
        command.upgrade(config, "head")
        command.check(config)
        with engine.connect() as connection:
            assert set(connection.scalars(text("SELECT version_num FROM alembic_version"))) == (
                expected_revisions()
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
            assert {"write_token", "write_expires_at"} <= {
                column["name"] for column in schema.get_columns("candidate_uploads")
            }
            assert (
                connection.scalar(
                    text("SELECT resume_id FROM candidate_profiles WHERE id = :owner"),
                    {"owner": identity},
                )
                == upload_id
            )
            assert (
                connection.scalar(
                    text("SELECT status FROM resume_parses WHERE upload_id = :id"),
                    {"id": upload_id},
                )
                is None
            )
    finally:
        with engine.begin() as connection:
            connection.execute(text(f"DROP SCHEMA IF EXISTS {schema_name} CASCADE"))
        engine.dispose()

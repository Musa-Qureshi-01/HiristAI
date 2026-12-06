"""Enable pgvector extension and convert embedding columns to vector(3072) with HNSW halfvec index."""

from alembic import op

revision = "0006_pgvector_embeddings"
down_revision = "0005_candidate_matching"


def upgrade():
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    op.execute(
        "ALTER TABLE candidate_embeddings "
        "ALTER COLUMN embedding TYPE vector(3072) "
        "USING (embedding::text)::vector(3072)"
    )
    op.execute(
        "ALTER TABLE job_embeddings "
        "ALTER COLUMN embedding TYPE vector(3072) "
        "USING (embedding::text)::vector(3072)"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_job_embeddings_hnsw "
        "ON job_embeddings USING hnsw ((embedding::halfvec(3072)) halfvec_cosine_ops)"
    )


def downgrade():
    op.execute("DROP INDEX IF EXISTS ix_job_embeddings_hnsw")
    op.execute(
        "ALTER TABLE job_embeddings "
        "ALTER COLUMN embedding TYPE jsonb "
        "USING to_jsonb(embedding::real[])"
    )
    op.execute(
        "ALTER TABLE candidate_embeddings "
        "ALTER COLUMN embedding TYPE jsonb "
        "USING to_jsonb(embedding::real[])"
    )

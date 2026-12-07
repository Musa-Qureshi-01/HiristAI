"""Add the curated company career-search directory."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0012_company_directory"
down_revision = "0011_notifications_alerts"


COMPANIES = [
    ("TCS", ["IT Services", "Consulting"]),
    ("Infosys", ["IT Services", "Consulting"]),
    ("Wipro", ["IT Services", "Consulting"]),
    ("HCLTech", ["IT Services", "Consulting"]),
    ("Tech Mahindra", ["IT Services", "Telecommunications"]),
    ("Zoho", ["SaaS", "Product"]),
    ("Freshworks", ["SaaS", "Product"]),
    ("PhonePe", ["Fintech", "Product"]),
    ("Razorpay", ["Fintech", "Product"]),
    ("Flipkart", ["E-commerce", "Product"]),
    ("Swiggy", ["E-commerce", "Consumer Tech"]),
    ("Meesho", ["E-commerce", "Consumer Tech"]),
    ("BrowserStack", ["SaaS", "Developer Tools"]),
    ("Google", ["Cloud", "Consumer Tech"]),
    ("Microsoft", ["Cloud", "Enterprise Software"]),
    ("Amazon", ["Cloud", "E-commerce"]),
    ("Adobe", ["SaaS", "Creative Software"]),
    ("Oracle", ["Cloud", "Enterprise Software"]),
    ("IBM", ["Cloud", "Consulting"]),
    ("Cisco", ["Networking", "Cloud"]),
    ("Atlassian", ["SaaS", "Developer Tools"]),
    ("Salesforce", ["SaaS", "Enterprise Software"]),
    ("NVIDIA", ["Semiconductors", "AI"]),
    ("Walmart Global Tech", ["E-commerce", "Retail Tech"]),
]


def upgrade():
    jsonb = postgresql.JSONB(astext_type=sa.Text()).with_variant(sa.JSON(), "sqlite")
    op.add_column("companies", sa.Column("sectors", jsonb, nullable=False, server_default="[]"))
    op.add_column("companies", sa.Column("accepts_india_applicants", sa.Boolean(), nullable=False, server_default=sa.true()))
    op.add_column("companies", sa.Column("relocation_available", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.add_column("companies", sa.Column("career_source_status", sa.String(24), nullable=False, server_default="pending_adapter"))
    op.add_column("companies", sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.true()))
    op.add_column("companies", sa.Column("notes", sa.Text(), nullable=True))

    bind = op.get_bind()
    companies = sa.table(
        "companies",
        sa.column("id", sa.Uuid()),
        sa.column("name", sa.String(255)),
        sa.column("normalized_name", sa.String(255)),
        sa.column("region", sa.String(64)),
        sa.column("sectors", jsonb),
        sa.column("accepts_india_applicants", sa.Boolean()),
        sa.column("relocation_available", sa.Boolean()),
        sa.column("career_source_status", sa.String(24)),
        sa.column("enabled", sa.Boolean()),
    )
    from uuid import uuid4
    from sqlalchemy import text

    for name, sectors in COMPANIES:
        normalized = " ".join("".join(ch.lower() if ch.isalnum() else " " for ch in name).split())
        exists = bind.execute(
            text("SELECT id FROM companies WHERE normalized_name = :key"), {"key": normalized}
        ).first()
        if exists:
            # Companies may already exist because earlier job ingestion auto-created them.
            bind.execute(companies.update().where(companies.c.id == exists.id).values(sectors=sectors))
            continue
        bind.execute(companies.insert().values(
            id=uuid4(), name=name, normalized_name=normalized, region="global", sectors=sectors,
            accepts_india_applicants=True, relocation_available=False,
            career_source_status="pending_adapter", enabled=True,
        ))


def downgrade():
    op.drop_column("companies", "notes")
    op.drop_column("companies", "enabled")
    op.drop_column("companies", "career_source_status")
    op.drop_column("companies", "relocation_available")
    op.drop_column("companies", "accepts_india_applicants")
    op.drop_column("companies", "sectors")

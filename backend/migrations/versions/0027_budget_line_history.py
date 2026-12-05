"""budget_line_history

Revision ID: 0027
Revises: 0026
Create Date: 2026-12-04 19:00:00

Who changed each line of the budget, when, how and what. The files already loaded are added to
it from what each import remembers; what was typed before was only in the audit log, which did
not keep the previous value.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

from gobernar360.core.db import enable_tenant_rls

# revision identifiers, used by Alembic.
revision: str = "0027"
down_revision: str | Sequence[str] | None = "0026"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Every value a file changed in a line that still exists. An import that was undone left
# everything as it was.
LOADED_FILES = """
WITH change AS (
    SELECT c.*
    FROM data_import_changes c JOIN data_imports i ON i.id = c.import_id
    WHERE i.status = 'applied' AND i.dashboard_key = 'budget'
),
value AS (
    SELECT c.import_id, c.entity_id AS line_id, 1 AS kind, f.position AS position,
        c.action = 'created' AS created, f.name AS field, '' AS detail,
        c.before ->> f.name AS before, c.after ->> f.name AS after
    FROM change c, (VALUES (1, 'code'), (2, 'name'), (3, 'approved')) AS f (position, name)
    WHERE c.entity_type = 'budget_lines' AND c.after ? f.name
        AND (c.before ->> f.name) IS DISTINCT FROM (c.after ->> f.name)
    UNION ALL
    SELECT c.import_id, link.line_id, 2, classification.position, false, 'category',
        classification.name, trim(old.code || ' ' || old.name), trim(new.code || ' ' || new.name)
    FROM change c
    JOIN budget_line_categories link ON link.id = c.entity_id
    JOIN budget_classifications classification ON classification.id = link.classification_id
    LEFT JOIN budget_categories old ON old.id = (c.before ->> 'category_id')::uuid
    LEFT JOIN budget_categories new ON new.id = (c.after ->> 'category_id')::uuid
    WHERE c.entity_type = 'budget_line_categories'
    UNION ALL
    SELECT c.import_id, coalesce((c.after ->> 'line_id')::uuid, amount.line_id), 3,
        coalesce((c.after ->> 'month')::integer, amount.month), false,
        coalesce(c.after ->> 'phase', amount.phase),
        coalesce(c.after ->> 'month', amount.month::text), c.before ->> 'amount',
        c.after ->> 'amount'
    FROM change c LEFT JOIN budget_amounts amount ON amount.id = c.entity_id
    WHERE c.entity_type = 'budget_amounts'
)
INSERT INTO budget_line_events
    (municipality_id, line_id, happened_at, user_id, author, source, file_name, created, changes)
SELECT line.municipality_id, line.id, i.applied_at, u.id, coalesce(u.full_name, ''), 'import',
    i.file_name, bool_or(value.created),
    jsonb_agg(
        jsonb_build_object(
            'field', value.field, 'detail', value.detail,
            'before', value.before, 'after', value.after
        ) ORDER BY value.kind, value.position, value.field
    )
FROM value
JOIN budget_lines line ON line.id = value.line_id
JOIN data_imports i ON i.id = value.import_id
LEFT JOIN users u ON u.id = coalesce(i.updated_by, i.created_by)
GROUP BY line.municipality_id, line.id, i.id, u.id, u.full_name
"""


def upgrade() -> None:
    op.create_table(
        "budget_line_events",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("line_id", sa.Uuid(), nullable=False),
        sa.Column(
            "happened_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("user_id", sa.Uuid(), nullable=True),
        sa.Column("author", sa.String(length=200), nullable=False),
        sa.Column("source", sa.String(length=10), nullable=False),
        sa.Column("file_name", sa.String(length=200), server_default="", nullable=False),
        sa.Column("created", sa.Boolean(), nullable=False),
        sa.Column("changes", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("municipality_id", sa.Uuid(), nullable=False),
        sa.CheckConstraint("source IN ('manual', 'import', 'undo')", name="source_valid"),
        sa.CheckConstraint("(source = 'manual') = (file_name = '')", name="file_unless_manual"),
        sa.ForeignKeyConstraint(["line_id"], ["budget_lines.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["municipality_id"], ["municipalities.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_budget_line_events_municipality_id"),
        "budget_line_events",
        ["municipality_id"],
        unique=False,
    )
    op.create_index(
        "ix_budget_line_events_line",
        "budget_line_events",
        ["line_id", "happened_at"],
        unique=False,
    )
    enable_tenant_rls("budget_line_events")
    op.execute(LOADED_FILES)


def downgrade() -> None:
    op.drop_index("ix_budget_line_events_line", table_name="budget_line_events")
    op.drop_index(op.f("ix_budget_line_events_municipality_id"), table_name="budget_line_events")
    op.drop_table("budget_line_events")

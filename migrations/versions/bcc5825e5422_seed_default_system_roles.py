"""Seed default system roles."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import insert

revision = "bcc5825e5422"
down_revision = "5a1ed0e37083"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Insert default system roles."""

    roles = sa.table(
        "roles",
        sa.column("name", sa.String),
        sa.column("description", sa.String),
    )

    statement = (
        insert(roles)
        .values(
            [
                {
                    "name": "admin",
                    "description": "Manages users and system configuration.",
                },
                {
                    "name": "employee",
                    "description": "Accesses authorized documents and conversations.",
                },
                {
                    "name": "document_manager",
                    "description": "Manages document uploads and permissions.",
                },
            ]
        )
        .on_conflict_do_nothing(index_elements=["name"])
    )

    op.get_bind().execute(statement)


def downgrade() -> None:
    """Remove seeded roles that are not assigned to users."""

    op.execute(
        sa.text(
            """
            DELETE FROM roles
            WHERE name IN ('admin', 'employee', 'document_manager')
            AND NOT EXISTS (
                SELECT 1
                FROM user_roles
                WHERE user_roles.role_id = roles.id
            )
            """
        )
    )

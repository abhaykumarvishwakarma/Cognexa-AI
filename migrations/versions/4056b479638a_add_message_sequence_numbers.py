
"""add message sequence numbers

Revision ID: 4056b479638a
Revises: 459928ba062e
Create Date: 2026-12-06 20:31:44.951367

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "4056b479638a"
down_revision: Union[str, Sequence[str], None] = "459928ba062e"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Add and backfill message sequence numbers."""

    # 1. Add the column as nullable so existing rows remain valid.
    op.add_column(
        "messages",
        sa.Column("sequence_number", sa.Integer(), nullable=True),
    )

    # 2. Assign sequential numbers independently within each conversation.
    # Existing ordering is reconstructed using created_at and id.
    op.execute(
        sa.text(
            """
            WITH numbered_messages AS (
                SELECT
                    id,
                    ROW_NUMBER() OVER (
                        PARTITION BY conversation_id
                        ORDER BY created_at ASC, id ASC
                    ) AS sequence_number
                FROM messages
            )
            UPDATE messages
            SET sequence_number = numbered_messages.sequence_number
            FROM numbered_messages
            WHERE messages.id = numbered_messages.id
            """
        )
    )

    # 3. Enforce NOT NULL after every existing row has been backfilled.
    op.alter_column(
        "messages",
        "sequence_number",
        existing_type=sa.Integer(),
        nullable=False,
    )

    # 4. Guarantee unique ordering within each conversation.
    op.create_unique_constraint(
        "uq_messages_conversation_sequence",
        "messages",
        ["conversation_id", "sequence_number"],
    )


def downgrade() -> None:
    """Remove message sequence numbers."""

    op.drop_constraint(
        "uq_messages_conversation_sequence",
        "messages",
        type_="unique",
    )

    op.drop_column("messages", "sequence_number")

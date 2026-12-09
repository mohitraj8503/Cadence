"""Add theme and notification preferences to profiles

Revision ID: b6e2d9114f3a
Revises: 8d21c4f1a6b0
Create Date: 2026-12-09 00:00:00.000000

"""

from alembic import op
import sqlalchemy as sa


revision = "b6e2d9114f3a"
down_revision = "8d21c4f1a6b0"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "profile",
        sa.Column("theme", sa.String(length=16), nullable=False, server_default="blue"),
    )
    op.add_column(
        "profile",
        sa.Column(
            "notification_preferences",
            sa.JSON(),
            nullable=False,
            server_default=sa.text(
                "'{\"morningBriefing\": true, \"timerAlerts\": true, \"quietHours\": false}'"
            ),
        ),
    )


def downgrade() -> None:
    op.drop_column("profile", "notification_preferences")
    op.drop_column("profile", "theme")
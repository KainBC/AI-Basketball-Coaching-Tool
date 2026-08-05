"""add game thumbnail_key

Revision ID: c3d4e5f6a7b8
Revises: b2f1a9c3d7e0
Create Date: 2026-08-05 00:00:00.000000
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa

revision: str = 'c3d4e5f6a7b8'
down_revision: Union[str, Sequence[str], None] = 'b2f1a9c3d7e0'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('games', sa.Column('thumbnail_key', sa.String(), nullable=True))


def downgrade() -> None:
    op.drop_column('games', 'thumbnail_key')

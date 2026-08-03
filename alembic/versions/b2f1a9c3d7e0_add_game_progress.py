"""add game progress

Revision ID: b2f1a9c3d7e0
Revises: 9175c6319ad8
Create Date: 2026-08-03 00:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = 'b2f1a9c3d7e0'
down_revision: Union[str, Sequence[str], None] = '9175c6319ad8'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('games', sa.Column('progress', sa.Float(), nullable=True))


def downgrade() -> None:
    op.drop_column('games', 'progress')

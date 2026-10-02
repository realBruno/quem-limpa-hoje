"""tarefas em dupla

Revision ID: c3f8a2d5e719
Revises: b9e1d4f6a352
Create Date: 2026-10-02 20:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'c3f8a2d5e719'
down_revision: Union[str, Sequence[str], None] = 'b9e1d4f6a352'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Tarefas existentes: uma pessoa por vez
    op.add_column('schedule_rules', sa.Column('team_size', sa.Integer(), server_default='1', nullable=False))


def downgrade() -> None:
    op.drop_column('schedule_rules', 'team_size')

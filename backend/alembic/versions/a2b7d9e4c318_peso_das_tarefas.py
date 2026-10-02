"""peso das tarefas

Revision ID: a2b7d9e4c318
Revises: f1a4c8e2b507
Create Date: 2026-10-02 15:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'a2b7d9e4c318'
down_revision: Union[str, Sequence[str], None] = 'f1a4c8e2b507'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Tarefas existentes valem 1
    op.add_column('schedule_rules', sa.Column('weight', sa.Integer(), server_default='1', nullable=False))


def downgrade() -> None:
    op.drop_column('schedule_rules', 'weight')

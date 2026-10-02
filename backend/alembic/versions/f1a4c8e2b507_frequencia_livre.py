"""frequência livre: a cada N semanas e mensal

Revision ID: f1a4c8e2b507
Revises: e5c3a7b9d061
Create Date: 2026-10-02 14:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'f1a4c8e2b507'
down_revision: Union[str, Sequence[str], None] = 'e5c3a7b9d061'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Tarefas que já existem continuam semanais, toda semana
    op.add_column('schedule_rules', sa.Column(
        'recurrence',
        sa.Enum('weekly', 'monthly_day', 'monthly_weekday', name='recurrence', native_enum=False, length=20),
        server_default='weekly', nullable=False,
    ))
    op.add_column('schedule_rules', sa.Column('every', sa.Integer(), server_default='1', nullable=False))
    op.add_column('schedule_rules', sa.Column('month_day', sa.Integer(), nullable=True))
    op.add_column('schedule_rules', sa.Column('month_week', sa.Integer(), nullable=True))


def downgrade() -> None:
    op.drop_column('schedule_rules', 'month_week')
    op.drop_column('schedule_rules', 'month_day')
    op.drop_column('schedule_rules', 'every')
    op.drop_column('schedule_rules', 'recurrence')

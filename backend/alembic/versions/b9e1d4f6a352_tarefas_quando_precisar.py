"""tarefas quando precisar

Revision ID: b9e1d4f6a352
Revises: a2b7d9e4c318
Create Date: 2026-10-02 18:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'b9e1d4f6a352'
down_revision: Union[str, Sequence[str], None] = 'a2b7d9e4c318'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # O modo "on_demand" cabe no enum (native_enum=False, VARCHAR(20)); só falta o registro de "eu fiz"
    op.create_table('task_logs',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('rule_id', sa.Integer(), nullable=False),
    sa.Column('membership_id', sa.Integer(), nullable=False),
    sa.Column('done_at', sa.DateTime(), nullable=False),
    sa.ForeignKeyConstraint(['membership_id'], ['memberships.id'], ),
    sa.ForeignKeyConstraint(['rule_id'], ['schedule_rules.id'], ),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_task_logs_rule_id'), 'task_logs', ['rule_id'], unique=False)


def downgrade() -> None:
    op.drop_index(op.f('ix_task_logs_rule_id'), table_name='task_logs')
    op.drop_table('task_logs')

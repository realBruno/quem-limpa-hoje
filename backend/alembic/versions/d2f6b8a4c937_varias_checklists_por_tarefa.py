"""várias checklists por tarefa

Revision ID: d2f6b8a4c937
Revises: c7a1f3e9d248
Create Date: 2026-10-01 05:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'd2f6b8a4c937'
down_revision: Union[str, Sequence[str], None] = 'c7a1f3e9d248'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

rules = sa.table(
    'schedule_rules',
    sa.column('id', sa.Integer),
    sa.column('template_id', sa.Integer),
    sa.column('template_ids', sa.JSON),
)


def upgrade() -> None:
    op.add_column('schedule_rules', sa.Column('template_ids', sa.JSON(), nullable=True))
    conn = op.get_bind()
    # Cada tarefa existente fica com a checklist que já tinha
    for rule_id, template_id in conn.execute(sa.select(rules.c.id, rules.c.template_id)).all():
        conn.execute(rules.update().where(rules.c.id == rule_id).values(template_ids=[template_id]))
    op.alter_column('schedule_rules', 'template_ids', nullable=False)
    op.drop_column('schedule_rules', 'template_id')  # a FK sai junto


def downgrade() -> None:
    op.add_column('schedule_rules', sa.Column('template_id', sa.Integer(), nullable=True))
    conn = op.get_bind()
    for rule_id, template_ids in conn.execute(sa.select(rules.c.id, rules.c.template_ids)).all():
        conn.execute(rules.update().where(rules.c.id == rule_id).values(template_id=(template_ids or [None])[0]))
    op.alter_column('schedule_rules', 'template_id', nullable=False)
    op.create_foreign_key(None, 'schedule_rules', 'checklist_templates', ['template_id'], ['id'])
    op.drop_column('schedule_rules', 'template_ids')

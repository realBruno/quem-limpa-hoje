"""mudar dia da semana

Revision ID: f7c2a9d4b816
Revises: e3b6f1a8c205
Create Date: 2026-10-01 01:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'f7c2a9d4b816'
down_revision: Union[str, Sequence[str], None] = 'e3b6f1a8c205'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('duty_overrides', sa.Column('moved_to', sa.Date(), nullable=True))
    op.create_index(op.f('ix_duty_overrides_moved_to'), 'duty_overrides', ['moved_to'], unique=False)


def downgrade() -> None:
    op.drop_index(op.f('ix_duty_overrides_moved_to'), table_name='duty_overrides')
    op.drop_column('duty_overrides', 'moved_to')

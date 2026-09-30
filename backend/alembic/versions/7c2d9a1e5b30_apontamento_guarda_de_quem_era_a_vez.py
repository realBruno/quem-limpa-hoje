"""apontamento guarda de quem era a vez

Revision ID: 7c2d9a1e5b30
Revises: 4f50e884214f
Create Date: 2026-09-30 20:30:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '7c2d9a1e5b30'
down_revision: Union[str, Sequence[str], None] = '4f50e884214f'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Apontamentos antigos ficam com NULL e continuam calculados pela escala
    op.add_column('feedback', sa.Column('about_id', sa.Integer(), nullable=True))
    op.create_foreign_key('fk_feedback_about_id', 'feedback', 'memberships', ['about_id'], ['id'])


def downgrade() -> None:
    op.drop_constraint('fk_feedback_about_id', 'feedback', type_='foreignkey')
    op.drop_column('feedback', 'about_id')

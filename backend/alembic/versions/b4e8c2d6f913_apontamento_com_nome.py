"""apontamentos anônimos ou com nome

Revision ID: b4e8c2d6f913
Revises: a9d3e5f7c1b2
Create Date: 2026-10-01 03:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'b4e8c2d6f913'
down_revision: Union[str, Sequence[str], None] = 'a9d3e5f7c1b2'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Apartamentos que já existem continuam com apontamentos anônimos
    op.add_column('apartments', sa.Column('feedback_anonymous', sa.Boolean(), server_default=sa.true(), nullable=False))
    # Apontamentos que já existem são anônimos: autor nulo
    op.add_column('feedback', sa.Column('author_id', sa.Integer(), nullable=True))
    op.create_foreign_key('fk_feedback_author_id', 'feedback', 'memberships', ['author_id'], ['id'])


def downgrade() -> None:
    op.drop_constraint('fk_feedback_author_id', 'feedback', type_='foreignkey')
    op.drop_column('feedback', 'author_id')
    op.drop_column('apartments', 'feedback_anonymous')

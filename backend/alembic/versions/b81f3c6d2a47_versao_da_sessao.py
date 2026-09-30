"""versão da sessão do usuário

Revision ID: b81f3c6d2a47
Revises: 7c2d9a1e5b30
Create Date: 2026-09-30 21:30:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'b81f3c6d2a47'
down_revision: Union[str, Sequence[str], None] = '7c2d9a1e5b30'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('users', sa.Column('session_version', sa.Integer(), server_default='0', nullable=False))


def downgrade() -> None:
    op.drop_column('users', 'session_version')

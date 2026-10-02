"""e-mail confirmado

Revision ID: d5a7e2c9f184
Revises: b81f3c6d2a47
Create Date: 2026-09-30 23:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'd5a7e2c9f184'
down_revision: Union[str, Sequence[str], None] = 'b81f3c6d2a47'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Contas que já existiam ficam sem confirmação: o app pede para confirmarem
    op.add_column('users', sa.Column('email_verified_at', sa.DateTime(), nullable=True))


def downgrade() -> None:
    op.drop_column('users', 'email_verified_at')

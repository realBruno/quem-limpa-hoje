"""id público do apartamento

Revision ID: e3b6f1a8c205
Revises: d5a7e2c9f184
Create Date: 2026-10-01 00:30:00.000000

"""
import secrets
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'e3b6f1a8c205'
down_revision: Union[str, Sequence[str], None] = 'd5a7e2c9f184'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('apartments', sa.Column('public_id', sa.String(length=16), nullable=True))
    # Apartamentos que já existem ganham um id aleatório (links antigos /a/1 deixam de valer)
    conn = op.get_bind()
    for (apartment_id,) in conn.execute(sa.text("SELECT id FROM apartments")).all():
        conn.execute(
            sa.text("UPDATE apartments SET public_id = :p WHERE id = :i"),
            {"p": secrets.token_urlsafe(9), "i": apartment_id},
        )
    op.alter_column('apartments', 'public_id', nullable=False)
    op.create_index(op.f('ix_apartments_public_id'), 'apartments', ['public_id'], unique=True)


def downgrade() -> None:
    op.drop_index(op.f('ix_apartments_public_id'), table_name='apartments')
    op.drop_column('apartments', 'public_id')

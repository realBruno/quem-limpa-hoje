"""ausências (suspender dias de limpeza)

Revision ID: a9d3e5f7c1b2
Revises: f7c2a9d4b816
Create Date: 2026-10-01 02:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'a9d3e5f7c1b2'
down_revision: Union[str, Sequence[str], None] = 'f7c2a9d4b816'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'absences',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('membership_id', sa.Integer(), nullable=False),
        sa.Column('start_date', sa.Date(), nullable=False),
        sa.Column('end_date', sa.Date(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(['membership_id'], ['memberships.id']),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index(op.f('ix_absences_membership_id'), 'absences', ['membership_id'], unique=False)


def downgrade() -> None:
    op.drop_index(op.f('ix_absences_membership_id'), table_name='absences')
    op.drop_table('absences')

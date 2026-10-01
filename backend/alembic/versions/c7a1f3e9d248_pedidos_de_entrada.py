"""pedidos de entrada e trancar apartamento

Revision ID: c7a1f3e9d248
Revises: b4e8c2d6f913
Create Date: 2026-10-01 04:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'c7a1f3e9d248'
down_revision: Union[str, Sequence[str], None] = 'b4e8c2d6f913'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('apartments', sa.Column('join_approval', sa.Boolean(), server_default=sa.false(), nullable=False))
    op.add_column('apartments', sa.Column('locked', sa.Boolean(), server_default=sa.false(), nullable=False))
    op.create_table(
        'join_requests',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('apartment_id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('status', sa.Enum('pending', 'approved', 'declined', 'cancelled', name='joinstatus', native_enum=False, length=20), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('resolved_at', sa.DateTime(), nullable=True),
        sa.Column('resolved_by_id', sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(['apartment_id'], ['apartments.id']),
        sa.ForeignKeyConstraint(['resolved_by_id'], ['memberships.id']),
        sa.ForeignKeyConstraint(['user_id'], ['users.id']),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index(op.f('ix_join_requests_apartment_id'), 'join_requests', ['apartment_id'], unique=False)
    op.create_index(op.f('ix_join_requests_user_id'), 'join_requests', ['user_id'], unique=False)


def downgrade() -> None:
    op.drop_index(op.f('ix_join_requests_user_id'), table_name='join_requests')
    op.drop_index(op.f('ix_join_requests_apartment_id'), table_name='join_requests')
    op.drop_table('join_requests')
    op.drop_column('apartments', 'locked')
    op.drop_column('apartments', 'join_approval')

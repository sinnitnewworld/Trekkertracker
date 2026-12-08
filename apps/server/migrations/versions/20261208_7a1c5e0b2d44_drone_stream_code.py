"""drone stream code: a short, fixed stream name per drone

Revision ID: 7a1c5e0b2d44
Revises: 6c648f042dc9
"""
from alembic import op
import sqlalchemy as sa


revision = '7a1c5e0b2d44'
down_revision = '6c648f042dc9'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('drone', sa.Column('stream_code', sa.String(length=16), nullable=True), schema='aerial')
    op.create_unique_constraint(op.f('uq_drone_stream_code'), 'drone', ['stream_code'], schema='aerial')


def downgrade() -> None:
    op.drop_constraint(op.f('uq_drone_stream_code'), 'drone', schema='aerial', type_='unique')
    op.drop_column('drone', 'stream_code', schema='aerial')

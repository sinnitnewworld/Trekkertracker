"""search instructions: a widening search when a scan counts fewer people than expected

Revision ID: 8b2d6f1c3e55
Revises: 7a1c5e0b2d44
"""
from alembic import op
import sqlalchemy as sa


revision = '8b2d6f1c3e55'
down_revision = '7a1c5e0b2d44'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('planner_instruction', sa.Column('kind', sa.String(length=8), nullable=False, server_default='scan'),
                  schema='aerial')
    op.add_column('planner_instruction', sa.Column('search_ring', sa.Integer(), nullable=True), schema='aerial')
    op.add_column('planner_instruction', sa.Column('missing', sa.Integer(), nullable=True), schema='aerial')
    op.add_column('planner_instruction', sa.Column('people_seen', sa.Integer(), nullable=True), schema='aerial')


def downgrade() -> None:
    for c in ('people_seen', 'missing', 'search_ring', 'kind'):
        op.drop_column('planner_instruction', c, schema='aerial')

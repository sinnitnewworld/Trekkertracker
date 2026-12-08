"""second look: slower re-analysis of recorded footage after each scan (D80)

Revision ID: 9c3e7a2d4f66
Revises: 8b2d6f1c3e55
"""
from alembic import op
import sqlalchemy as sa


revision = '9c3e7a2d4f66'
down_revision = '8b2d6f1c3e55'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        'second_look',
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('site_id', sa.Uuid(), nullable=False),
        sa.Column('patrol_id', sa.Uuid(), nullable=False),
        sa.Column('instruction_id', sa.Uuid(), nullable=True),
        sa.Column('window_start', sa.DateTime(timezone=True), nullable=False),
        sa.Column('window_end', sa.DateTime(timezone=True), nullable=False),
        sa.Column('reason', sa.String(length=12), nullable=False),
        sa.Column('status', sa.String(length=12), nullable=False),
        sa.Column('video_source_id', sa.Uuid(), nullable=True),
        sa.Column('result', sa.JSON(), nullable=False),
        sa.Column('error', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('finished_at', sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(['site_id'], ['platform.site.id'], name=op.f('fk_second_look_site_id_site')),
        sa.ForeignKeyConstraint(['patrol_id'], ['aerial.patrol.id'], name=op.f('fk_second_look_patrol_id_patrol')),
        sa.ForeignKeyConstraint(['instruction_id'], ['aerial.planner_instruction.id'],
                                name=op.f('fk_second_look_instruction_id_planner_instruction')),
        sa.ForeignKeyConstraint(['video_source_id'], ['perception.video_source.id'],
                                name=op.f('fk_second_look_video_source_id_video_source')),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_second_look')),
        schema='perception')
    for c in ('site_id', 'patrol_id', 'instruction_id', 'video_source_id'):
        op.create_index(op.f(f'ix_perception_second_look_{c}'), 'second_look', [c], unique=False, schema='perception')


def downgrade() -> None:
    op.drop_table('second_look', schema='perception')

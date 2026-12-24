"""alasan penolakan pindah yayasan"""
from alembic import op
import sqlalchemy as sa


revision = '0008'
down_revision = '0007'


def upgrade():
    op.add_column('foundation_transfers', sa.Column('reject_reason', sa.String(255), nullable=True))


def downgrade():
    op.drop_column('foundation_transfers', 'reject_reason')

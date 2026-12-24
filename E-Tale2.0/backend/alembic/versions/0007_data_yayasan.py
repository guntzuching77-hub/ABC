"""data yayasan: nama lengkap pengurus, kontak, alamat, foto, dan logo yayasan"""
from alembic import op
import sqlalchemy as sa


revision = '0007'
down_revision = '0006'

COLUMNS = (
    ('full_name', sa.String(120)),
    ('phone', sa.String(20)),
    ('email', sa.String(254)),
    ('address', sa.String(255)),
    ('photo', sa.LargeBinary()),
    ('photo_type', sa.String(20)),
    ('logo', sa.LargeBinary()),
    ('logo_type', sa.String(20)),
)


def upgrade():
    for name, kind in COLUMNS:
        op.add_column('foundations', sa.Column(name, kind, nullable=True))


def downgrade():
    for name, _ in reversed(COLUMNS):
        op.drop_column('foundations', name)

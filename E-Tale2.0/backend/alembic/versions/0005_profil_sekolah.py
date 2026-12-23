"""profil sekolah dan logo"""
from alembic import op
import sqlalchemy as sa


revision = '0005'
down_revision = '0004'

COLUMNS = (
    ('npsn', sa.String(8)),
    ('level', sa.String(10)),
    ('ownership', sa.String(10)),
    ('accreditation', sa.String(10)),
    ('permit_number', sa.String(100)),
    ('permit_date', sa.Date()),
    ('address', sa.String(255)),
    ('village', sa.String(80)),
    ('district', sa.String(80)),
    ('city', sa.String(80)),
    ('province', sa.String(80)),
    ('postal_code', sa.String(5)),
    ('phone', sa.String(20)),
    ('email', sa.String(254)),
    ('website', sa.String(200)),
    ('principal_name', sa.String(120)),
    ('contact_name', sa.String(120)),
    ('contact_phone', sa.String(20)),
    ('logo', sa.LargeBinary()),
    ('logo_type', sa.String(20)),
)


def upgrade():
    for name, kind in COLUMNS:
        op.add_column('schools', sa.Column(name, kind, nullable=True))


def downgrade():
    for name, _ in reversed(COLUMNS):
        op.drop_column('schools', name)

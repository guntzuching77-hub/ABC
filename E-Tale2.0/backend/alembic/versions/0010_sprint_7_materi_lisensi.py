"""sprint 7: kompetensi, Pembuat Materi, materi, produk, lisensi, rating"""
import uuid

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = '0010'
down_revision = '0009'

# Daftar awal PRD 7.5. Semuanya draf sampai disahkan ahli bahasa Inggris (PRD 7.13).
SUBCOMPETENCIES = (
    ('grammar', 'GRA', ('Noun', 'Pronoun', 'Verb', 'Tenses', 'Sentence Structure')),
    ('speaking', 'SPE', ('Pronunciation', 'Conversation', 'Fluency')),
    ('listening', 'LIS', ('Basic Listening', 'Conversation', 'Advanced Listening')),
    ('vocabulary', 'VOC', ('Words', 'Expressions', 'Vocabulary Recognition')),
    ('reading', 'REA', ('Reading Comprehension',)),
    ('writing', 'WRI', ('Sentence Construction', 'Paragraph Writing')),
)


def draft_table(name, extra):
    return sa.table(name, sa.column('id', sa.Uuid()), sa.column('code'), sa.column('name'),
                    sa.column('is_draft', sa.Boolean()), sa.column('status'), extra)


def upgrade():
    op.execute('CREATE SEQUENCE material_code_seq')
    op.execute('CREATE SEQUENCE license_code_seq')
    op.create_table('subcompetencies',
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('code', sa.String(length=20), nullable=False),
        sa.Column('skill', sa.String(length=12), nullable=False),
        sa.Column('name', sa.String(length=120), nullable=False),
        sa.Column('is_draft', sa.Boolean(), nullable=False),
        sa.Column('status', sa.String(length=10), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by', sa.Uuid(), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by', sa.Uuid(), nullable=True),
        sa.CheckConstraint("skill IN ('grammar','vocabulary','reading','listening','speaking','writing')", name='subcompetency_skill'),
        sa.ForeignKeyConstraint(['created_by'], ['users.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['updated_by'], ['users.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('code'),
        sa.UniqueConstraint('skill', 'name')
    )
    op.create_table('objectives',
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('code', sa.String(length=20), nullable=False),
        sa.Column('subcompetency_id', sa.Uuid(), nullable=False),
        sa.Column('name', sa.String(length=255), nullable=False),
        sa.Column('is_draft', sa.Boolean(), nullable=False),
        sa.Column('status', sa.String(length=10), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by', sa.Uuid(), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by', sa.Uuid(), nullable=True),
        sa.ForeignKeyConstraint(['created_by'], ['users.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['subcompetency_id'], ['subcompetencies.id'], ),
        sa.ForeignKeyConstraint(['updated_by'], ['users.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('code')
    )
    op.create_table('creator_profiles',
        sa.Column('user_id', sa.Uuid(), nullable=False),
        sa.Column('display_name', sa.String(length=120), nullable=False),
        sa.Column('kind', sa.String(length=20), nullable=False),
        sa.Column('bank_name', sa.String(length=80), nullable=True),
        sa.Column('bank_account', sa.String(length=40), nullable=True),
        sa.Column('bank_holder', sa.String(length=120), nullable=True),
        sa.Column('status', sa.String(length=10), nullable=False),
        sa.Column('reject_reason', sa.String(length=255), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by', sa.Uuid(), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by', sa.Uuid(), nullable=True),
        sa.CheckConstraint("status IN ('pending','approved','rejected')", name='creator_status'),
        sa.ForeignKeyConstraint(['created_by'], ['users.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['updated_by'], ['users.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('user_id')
    )
    op.create_table('materials',
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('code', sa.String(length=20), server_default=sa.text("'MTR-' || lpad(nextval('material_code_seq')::text, 5, '0')"), nullable=False),
        sa.Column('owner', sa.String(length=10), nullable=False),
        sa.Column('school_id', sa.Uuid(), nullable=True),
        sa.Column('creator_id', sa.Uuid(), nullable=True),
        sa.Column('author_id', sa.Uuid(), nullable=True),
        sa.Column('status', sa.String(length=10), nullable=False),
        sa.Column('is_standard', sa.Boolean(), nullable=False),
        sa.Column('is_promoted', sa.Boolean(), nullable=False),
        sa.Column('live_id', sa.Uuid(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by', sa.Uuid(), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by', sa.Uuid(), nullable=True),
        sa.CheckConstraint("(owner = 'platform' AND school_id IS NULL AND creator_id IS NULL) OR (owner = 'school' AND school_id IS NOT NULL AND creator_id IS NULL) OR (owner = 'creator' AND creator_id IS NOT NULL AND school_id IS NULL)", name='material_owner'),
        sa.CheckConstraint("owner = 'platform' OR NOT is_standard", name='material_standard'),
        sa.ForeignKeyConstraint(['author_id'], ['users.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['created_by'], ['users.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['creator_id'], ['users.id'], ),
        sa.ForeignKeyConstraint(['school_id'], ['schools.id'], ),
        sa.ForeignKeyConstraint(['updated_by'], ['users.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('code')
    )
    op.create_table('material_versions',
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('material_id', sa.Uuid(), nullable=False),
        sa.Column('number', sa.Integer(), nullable=False),
        sa.Column('status', sa.String(length=10), nullable=False),
        sa.Column('title', sa.String(length=160), nullable=False),
        sa.Column('summary', sa.String(length=500), nullable=True),
        sa.Column('objective_id', sa.Uuid(), nullable=False),
        sa.Column('difficulty', sa.Integer(), nullable=False),
        sa.Column('content', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column('price', sa.BigInteger(), nullable=False),
        sa.Column('submitted_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('reviewed_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('reviewed_by', sa.Uuid(), nullable=True),
        sa.Column('reject_reason', sa.String(length=500), nullable=True),
        sa.Column('published_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('archived_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by', sa.Uuid(), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by', sa.Uuid(), nullable=True),
        sa.CheckConstraint("status IN ('draft','submitted','approved','published','rejected','archived')", name='version_status'),
        sa.CheckConstraint('price >= 0 AND difficulty BETWEEN 1 AND 10', name='version_values'),
        sa.ForeignKeyConstraint(['created_by'], ['users.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['material_id'], ['materials.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['objective_id'], ['objectives.id'], ),
        sa.ForeignKeyConstraint(['reviewed_by'], ['users.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['updated_by'], ['users.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('material_id', 'number')
    )
    op.create_table('products',
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('code', sa.String(length=30), nullable=False),
        sa.Column('name', sa.String(length=120), nullable=False),
        sa.Column('description', sa.String(length=500), nullable=True),
        sa.Column('model', sa.String(length=10), nullable=False),
        sa.Column('level_id', sa.Uuid(), nullable=True),
        sa.Column('price', sa.BigInteger(), nullable=False),
        sa.Column('per_user', sa.Boolean(), nullable=False),
        sa.Column('is_promoted', sa.Boolean(), nullable=False),
        sa.Column('status', sa.String(length=10), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by', sa.Uuid(), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by', sa.Uuid(), nullable=True),
        sa.CheckConstraint("(model = 'level') = (level_id IS NOT NULL)", name='product_level'),
        sa.CheckConstraint("model IN ('monthly','package','level','school')", name='product_model'),
        sa.CheckConstraint("price >= 0 AND (NOT per_user OR model = 'monthly')", name='product_price'),
        sa.ForeignKeyConstraint(['created_by'], ['users.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['level_id'], ['education_levels.id'], ),
        sa.ForeignKeyConstraint(['updated_by'], ['users.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('code')
    )
    op.create_table('product_materials',
        sa.Column('product_id', sa.Uuid(), nullable=False),
        sa.Column('material_id', sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(['material_id'], ['materials.id'], ),
        sa.ForeignKeyConstraint(['product_id'], ['products.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('product_id', 'material_id')
    )
    op.create_table('licenses',
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('code', sa.String(length=20), server_default=sa.text("'LIS-' || lpad(nextval('license_code_seq')::text, 5, '0')"), nullable=False),
        sa.Column('school_id', sa.Uuid(), nullable=False),
        sa.Column('product_id', sa.Uuid(), nullable=True),
        sa.Column('material_id', sa.Uuid(), nullable=True),
        sa.Column('price', sa.BigInteger(), nullable=False),
        sa.Column('status', sa.String(length=10), nullable=False),
        sa.Column('note', sa.String(length=255), nullable=True),
        sa.Column('reject_reason', sa.String(length=255), nullable=True),
        sa.Column('decided_by', sa.Uuid(), nullable=True),
        sa.Column('started_on', sa.Date(), nullable=True),
        sa.Column('ended_on', sa.Date(), nullable=True),
        sa.Column('contract_until', sa.Date(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by', sa.Uuid(), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by', sa.Uuid(), nullable=True),
        sa.CheckConstraint("status IN ('pending','active','rejected','ended')", name='license_status'),
        sa.CheckConstraint('(product_id IS NULL) <> (material_id IS NULL)', name='license_what'),
        sa.ForeignKeyConstraint(['created_by'], ['users.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['decided_by'], ['users.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['material_id'], ['materials.id'], ),
        sa.ForeignKeyConstraint(['product_id'], ['products.id'], ),
        sa.ForeignKeyConstraint(['school_id'], ['schools.id'], ),
        sa.ForeignKeyConstraint(['updated_by'], ['users.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('code')
    )
    op.create_table('license_classes',
        sa.Column('license_id', sa.Uuid(), nullable=False),
        sa.Column('class_id', sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(['class_id'], ['classes.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['license_id'], ['licenses.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('license_id', 'class_id')
    )
    op.create_table('material_views',
        sa.Column('material_id', sa.Uuid(), nullable=False),
        sa.Column('user_id', sa.Uuid(), nullable=False),
        sa.Column('first_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('last_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['material_id'], ['materials.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('material_id', 'user_id')
    )
    op.create_table('material_ratings',
        sa.Column('material_id', sa.Uuid(), nullable=False),
        sa.Column('user_id', sa.Uuid(), nullable=False),
        sa.Column('stars', sa.Integer(), nullable=False),
        sa.Column('at', sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint('stars BETWEEN 1 AND 5', name='rating_stars'),
        sa.ForeignKeyConstraint(['material_id'], ['materials.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('material_id', 'user_id')
    )
    op.create_index(op.f('ix_objectives_subcompetency_id'), 'objectives', ['subcompetency_id'], unique=False)
    op.create_index(op.f('ix_materials_creator_id'), 'materials', ['creator_id'], unique=False)
    op.create_index(op.f('ix_materials_school_id'), 'materials', ['school_id'], unique=False)
    op.create_index(op.f('ix_licenses_school_id'), 'licenses', ['school_id'], unique=False)
    op.create_index('uq_live_license', 'licenses', ['school_id', 'product_id', 'material_id'], unique=True, postgresql_where=sa.text("status IN ('pending','active')"), postgresql_nulls_not_distinct=True)
    op.create_index(op.f('ix_material_versions_material_id'), 'material_versions', ['material_id'], unique=False)
    op.create_index(op.f('ix_material_versions_objective_id'), 'material_versions', ['objective_id'], unique=False)
    op.create_index('uq_open_version', 'material_versions', ['material_id'], unique=True, postgresql_where=sa.text("status IN ('draft','submitted','approved','rejected')"))
    op.create_foreign_key('fk_material_live', 'materials', 'material_versions', ['live_id'], ['id'])
    parents, children = [], []
    for skill, prefix, names in SUBCOMPETENCIES:
        for n, name in enumerate(names, start=1):
            parents.append({'id': uuid.uuid4(), 'code': f'{prefix}-{n:02}', 'skill': skill, 'name': name})
            children.append({'id': uuid.uuid4(), 'code': f'{prefix}-{n:02}-01', 'subcompetency_id': parents[-1]['id'],
                             'name': f'Contoh: memahami dan memakai {name}'})
    fixed = {'is_draft': True, 'status': 'active'}
    op.bulk_insert(draft_table('subcompetencies', sa.column('skill')), [{**r, **fixed} for r in parents])
    op.bulk_insert(draft_table('objectives', sa.column('subcompetency_id', sa.Uuid())), [{**r, **fixed} for r in children])


def downgrade():
    raise NotImplementedError('Pulihkan dari backup untuk kembali ke versi 0009')

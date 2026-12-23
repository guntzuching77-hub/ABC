"""sprint 2: role, hak akses, yayasan, dan sekolah aktif"""
import uuid

from alembic import op
import sqlalchemy as sa


revision = '0002'
down_revision = '0001'

SCHOOL_ROLES = "'student','teacher','parent','school_admin','principal'"


def upgrade():
    op.create_table('foundations',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('code', sa.String(length=30), nullable=False),
    sa.Column('name', sa.String(length=120), nullable=False),
    sa.Column('status', sa.String(length=10), nullable=False),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('code'))
    op.add_column('schools', sa.Column('foundation_id', sa.Uuid(), nullable=True))
    op.create_foreign_key(None, 'schools', 'foundations', ['foundation_id'], ['id'])
    op.create_index(op.f('ix_schools_foundation_id'), 'schools', ['foundation_id'])
    op.add_column('user_roles', sa.Column('foundation_id', sa.Uuid(), nullable=True))
    op.create_foreign_key(None, 'user_roles', 'foundations', ['foundation_id'], ['id'])
    op.add_column('login_sessions', sa.Column('active_school_id', sa.Uuid(), nullable=True))
    op.create_foreign_key(None, 'login_sessions', 'schools', ['active_school_id'], ['id'])

    # Data trial Sprint 1: akun yayasan belum terhubung ke yayasan mana pun.
    db = op.get_bind()
    if db.scalar(sa.text("SELECT 1 FROM user_roles WHERE role='foundation' LIMIT 1")):
        fid = uuid.uuid4()
        db.execute(sa.text("INSERT INTO foundations (id, code, name, status) "
                           "VALUES (:i, 'CONTOH', 'Yayasan Contoh', 'active')"), {"i": fid})
        db.execute(sa.text("UPDATE user_roles SET foundation_id=:i, school_id=NULL WHERE role='foundation'"),
                   {"i": fid})
        db.execute(sa.text("UPDATE schools SET foundation_id=:i WHERE code='CONTOH'"), {"i": fid})

    old = sa.inspect(db).get_unique_constraints('user_roles')[0]['name']
    op.drop_constraint(old, 'user_roles', type_='unique')
    op.create_unique_constraint(None, 'user_roles', ['user_id', 'role', 'school_id', 'foundation_id'],
                                postgresql_nulls_not_distinct=True)
    op.drop_constraint('role_name', 'user_roles', type_='check')
    op.create_check_constraint('role_name', 'user_roles',
                               f"role IN ({SCHOOL_ROLES},'foundation','super_admin','material_creator')")
    op.create_check_constraint('role_school_scope', 'user_roles',
                               f"(role IN ({SCHOOL_ROLES})) = (school_id IS NOT NULL)")
    op.create_check_constraint('role_foundation_scope', 'user_roles',
                               "(role = 'foundation') = (foundation_id IS NOT NULL)")


def downgrade():
    raise NotImplementedError("Pulihkan dari backup untuk kembali ke versi 0001")

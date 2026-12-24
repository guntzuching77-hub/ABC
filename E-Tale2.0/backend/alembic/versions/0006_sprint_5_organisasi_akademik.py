"""sprint 5: jenjang, pengaturan dan identitas sekolah, pindah yayasan, profil siswa"""
import uuid

from alembic import op
import sqlalchemy as sa


revision = '0006'
down_revision = '0005'

LEVELS = (('TK', 'Taman Kanak-kanak', None, None), ('SD', 'Sekolah Dasar', 1, 6), ('SMP', 'Sekolah Menengah Pertama', 7, 9),
          ('SMA', 'Sekolah Menengah Atas', 10, 12), ('SMK', 'Sekolah Menengah Kejuruan', 10, 12))


def stamps():
    return [
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by', sa.Uuid(), sa.ForeignKey('users.id', ondelete='SET NULL'), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by', sa.Uuid(), sa.ForeignKey('users.id', ondelete='SET NULL'), nullable=True),
    ]


def upgrade():
    levels = op.create_table(
        'education_levels',
        sa.Column('id', sa.Uuid(), primary_key=True),
        sa.Column('code', sa.String(10), nullable=False, unique=True),
        sa.Column('name', sa.String(60), nullable=False),
        sa.Column('grade_from', sa.Integer(), nullable=True),
        sa.Column('grade_to', sa.Integer(), nullable=True),
        sa.Column('status', sa.String(10), nullable=False, server_default='active'),
        *stamps(),
        sa.CheckConstraint('(grade_from IS NULL AND grade_to IS NULL) OR '
                           '(grade_from >= 1 AND grade_to <= 12 AND grade_from <= grade_to)', name='level_grades'))
    rows = [{'id': uuid.uuid4(), 'code': c, 'name': n, 'grade_from': a, 'grade_to': b} for c, n, a, b in LEVELS]
    op.bulk_insert(levels, rows)

    op.add_column('classes', sa.Column('level_id', sa.Uuid(), sa.ForeignKey('education_levels.id'), nullable=True))
    op.alter_column('classes', 'grade', nullable=True)
    op.create_index('ix_classes_level_id', 'classes', ['level_id'])
    # Jenjang kelas lama: ikut jenjang sekolah bila grade-nya cocok, selain itu dari grade.
    op.execute("""UPDATE classes c SET level_id = l.id FROM schools s, education_levels l
                  WHERE s.id = c.school_id AND l.code = s.level AND c.grade BETWEEN l.grade_from AND l.grade_to""")
    op.execute("""UPDATE classes c SET level_id = l.id FROM education_levels l WHERE c.level_id IS NULL
                  AND l.code IN ('SD', 'SMP', 'SMA') AND c.grade BETWEEN l.grade_from AND l.grade_to""")
    op.alter_column('classes', 'level_id', nullable=False)

    op.add_column('schools', sa.Column('color', sa.String(7), nullable=True))
    op.add_column('schools', sa.Column('subdomain', sa.String(40), nullable=True))
    op.create_unique_constraint('schools_subdomain_key', 'schools', ['subdomain'])

    op.create_table(
        'school_settings',
        sa.Column('school_id', sa.Uuid(), sa.ForeignKey('schools.id', ondelete='CASCADE'), primary_key=True),
        sa.Column('teacher_materials', sa.Boolean(), nullable=False, server_default=sa.text('false')),
        sa.Column('assessment_repeats', sa.Integer(), nullable=False, server_default='1'),
        sa.Column('selling', sa.String(10), nullable=False, server_default='package'),
        sa.Column('shared_teacher', sa.String(10), nullable=False, server_default='each'),
        *stamps(),
        sa.CheckConstraint('assessment_repeats BETWEEN 1 AND 10', name='settings_repeats'),
        sa.CheckConstraint("selling IN ('package','skill')", name='settings_selling'),
        sa.CheckConstraint("shared_teacher IN ('each','once')", name='settings_shared_teacher'))

    op.create_table(
        'foundation_transfers',
        sa.Column('id', sa.Uuid(), primary_key=True),
        sa.Column('school_id', sa.Uuid(), sa.ForeignKey('schools.id'), nullable=False),
        sa.Column('from_foundation_id', sa.Uuid(), sa.ForeignKey('foundations.id'), nullable=True),
        sa.Column('to_foundation_id', sa.Uuid(), sa.ForeignKey('foundations.id'), nullable=False),
        sa.Column('status', sa.String(10), nullable=False, server_default='pending'),
        sa.Column('requested_as', sa.String(10), nullable=False),
        sa.Column('note', sa.String(255), nullable=True),
        sa.Column('from_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('from_by', sa.Uuid(), sa.ForeignKey('users.id', ondelete='SET NULL'), nullable=True),
        sa.Column('to_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('to_by', sa.Uuid(), sa.ForeignKey('users.id', ondelete='SET NULL'), nullable=True),
        sa.Column('closed_at', sa.DateTime(timezone=True), nullable=True),
        *stamps(),
        sa.CheckConstraint("status IN ('pending','approved','rejected','cancelled')", name='transfer_status'),
        sa.CheckConstraint("status <> 'approved' OR (from_at IS NOT NULL AND to_at IS NOT NULL)",
                           name='transfer_both_approved'),
        sa.CheckConstraint('from_foundation_id IS DISTINCT FROM to_foundation_id', name='transfer_moves'))
    op.create_index('ix_foundation_transfers_school_id', 'foundation_transfers', ['school_id'])
    op.create_index('uq_one_pending_transfer', 'foundation_transfers', ['school_id'], unique=True,
                    postgresql_where=sa.text("status = 'pending'"))

    op.create_table(
        'student_profiles',
        sa.Column('user_id', sa.Uuid(), sa.ForeignKey('users.id', ondelete='CASCADE'), primary_key=True),
        sa.Column('nisn', sa.String(10), nullable=True, unique=True),
        sa.Column('gender', sa.String(1), nullable=True),
        sa.Column('birth_date', sa.Date(), nullable=True),
        sa.Column('toefl_type', sa.String(10), nullable=True),
        sa.Column('toefl_score', sa.Numeric(4, 1), nullable=True),
        sa.Column('toefl_date', sa.Date(), nullable=True),
        sa.Column('certificate', sa.LargeBinary(), nullable=True),
        sa.Column('certificate_type', sa.String(20), nullable=True),
        *stamps())

    # ST-01: siswa yang hanya punya nomor HP juga mendapat email fiktif. Login lewat HP tetap berlaku.
    op.execute("""UPDATE users SET email = 'siswa-' || substr(replace(gen_random_uuid()::text, '-', ''), 1, 10)
                  || '@siswa.etale.invalid' WHERE email IS NULL
                  AND id IN (SELECT user_id FROM user_roles WHERE role = 'student')""")


def downgrade():
    raise NotImplementedError("Pulihkan dari backup untuk kembali ke versi 0005")

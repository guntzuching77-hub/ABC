"""sprint 3-4: user, kelas, orang tua, persetujuan, detail log"""
import uuid

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = '0003'
down_revision = '0002'


def upgrade():
    op.add_column('users', sa.Column('must_change_password', sa.Boolean(), server_default=sa.text('false'), nullable=False))
    op.add_column('users', sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False))
    op.add_column('user_roles', sa.Column('limits', sa.String(length=120), nullable=True))
    op.create_index('uq_one_school_per_student', 'user_roles', ['user_id'], unique=True,
                    postgresql_where=sa.text("role = 'student'"))
    op.add_column('audit_logs', sa.Column('actor_role', sa.String(length=80), nullable=True))
    op.add_column('audit_logs', sa.Column('detail', postgresql.JSONB(), nullable=True))
    op.create_table('classes',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('school_id', sa.Uuid(), nullable=False),
    sa.Column('name', sa.String(length=60), nullable=False),
    sa.Column('grade', sa.Integer(), nullable=False),
    sa.CheckConstraint('grade BETWEEN 1 AND 12', name='class_grade'),
    sa.ForeignKeyConstraint(['school_id'], ['schools.id']),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('school_id', 'name'))
    for table in ('class_students', 'class_teachers'):
        op.create_table(table,
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('class_id', sa.Uuid(), nullable=False),
        sa.Column('user_id', sa.Uuid(), nullable=False),
        sa.Column('started_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('ended_at', sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(['class_id'], ['classes.id']),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'))
        op.create_index(op.f(f'ix_{table}_class_id'), table, ['class_id'])
        op.create_index(op.f(f'ix_{table}_user_id'), table, ['user_id'])
    op.create_table('parent_children',
    sa.Column('parent_id', sa.Uuid(), nullable=False),
    sa.Column('student_id', sa.Uuid(), nullable=False),
    sa.ForeignKeyConstraint(['parent_id'], ['users.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['student_id'], ['users.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('parent_id', 'student_id'))
    op.create_table('consents',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('student_id', sa.Uuid(), nullable=False),
    sa.Column('granted', sa.Boolean(), nullable=False),
    sa.Column('by_id', sa.Uuid(), nullable=True),
    sa.Column('at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['student_id'], ['users.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['by_id'], ['users.id'], ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('id'))
    op.create_index(op.f('ix_consents_student_id'), 'consents', ['student_id'])

    # Penugasan lama (guru-siswa) dipindah menjadi satu kelas per guru, supaya hak akses tidak meluas.
    db = op.get_bind()
    pairs = db.execute(sa.text("SELECT DISTINCT teacher_id, school_id FROM teacher_students")).all()
    enrolled = set()
    for number, (teacher, school) in enumerate(pairs, start=1):
        room = uuid.uuid4()
        db.execute(sa.text("INSERT INTO classes VALUES (:i, :s, :n, 7)"), {"i": room, "s": school, "n": f"Kelas awal {number}"})
        db.execute(sa.text("INSERT INTO class_teachers VALUES (:i, :c, :u, now(), NULL)"),
                   {"i": uuid.uuid4(), "c": room, "u": teacher})
        students = db.scalars(sa.text("SELECT student_id FROM teacher_students WHERE teacher_id=:t AND school_id=:s"),
                              {"t": teacher, "s": school}).all()
        for student in students:
            db.execute(sa.text("INSERT INTO class_students VALUES (:i, :c, :u, now(), NULL)"),
                       {"i": uuid.uuid4(), "c": room, "u": student})
            enrolled.add(student)
    op.drop_table('teacher_students')


def downgrade():
    raise NotImplementedError("Pulihkan dari backup untuk kembali ke versi 0002")

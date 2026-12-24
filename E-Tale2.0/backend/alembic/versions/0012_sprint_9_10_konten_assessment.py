"""sprint 9 dan 10: berbagi materi, media, bank soal, assessment"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = '0012'
down_revision = '0011'


def upgrade():
    op.execute('CREATE SEQUENCE question_code_seq')
    op.execute('CREATE SEQUENCE assessment_code_seq')
    op.create_table('material_shares',
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('material_id', sa.Uuid(), nullable=False),
        sa.Column('to_school_id', sa.Uuid(), nullable=False),
        sa.Column('status', sa.String(length=10), nullable=False),
        sa.Column('reject_reason', sa.String(length=255), nullable=True),
        sa.Column('from_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('from_by', sa.Uuid(), nullable=True),
        sa.Column('to_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('to_by', sa.Uuid(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by', sa.Uuid(), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by', sa.Uuid(), nullable=True),
        sa.CheckConstraint("status <> 'active' OR (from_at IS NOT NULL AND to_at IS NOT NULL)", name='share_both'),
        sa.CheckConstraint("status IN ('pending','active','rejected','ended')", name='share_status'),
        sa.ForeignKeyConstraint(['created_by'], ['users.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['from_by'], ['users.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['material_id'], ['materials.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['to_by'], ['users.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['to_school_id'], ['schools.id'], ),
        sa.ForeignKeyConstraint(['updated_by'], ['users.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_table('questions',
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('code', sa.String(length=20), server_default=sa.text("'SOAL-' || lpad(nextval('question_code_seq')::text, 6, '0')"), nullable=False),
        sa.Column('school_id', sa.Uuid(), nullable=True),
        sa.Column('author_id', sa.Uuid(), nullable=True),
        sa.Column('kind', sa.String(length=20), nullable=False),
        sa.Column('objective_id', sa.Uuid(), nullable=False),
        sa.Column('difficulty', sa.Integer(), nullable=False),
        sa.Column('points', sa.Integer(), nullable=False),
        sa.Column('prompt', sa.Text(), nullable=False),
        sa.Column('data', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column('media_id', sa.Uuid(), nullable=True),
        sa.Column('status', sa.String(length=10), nullable=False),
        sa.Column('reject_reason', sa.String(length=500), nullable=True),
        sa.Column('reviewed_by', sa.Uuid(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by', sa.Uuid(), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by', sa.Uuid(), nullable=True),
        sa.CheckConstraint("kind IN ('multiple_choice','true_false','fill','match','order','essay','recording')", name='question_kind'),
        sa.CheckConstraint("status IN ('draft','submitted','published','rejected','inactive')", name='question_status'),
        sa.CheckConstraint('difficulty BETWEEN 1 AND 10 AND points BETWEEN 1 AND 100', name='question_values'),
        sa.ForeignKeyConstraint(['author_id'], ['users.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['created_by'], ['users.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['objective_id'], ['objectives.id'], ),
        sa.ForeignKeyConstraint(['reviewed_by'], ['users.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['school_id'], ['schools.id'], ),
        sa.ForeignKeyConstraint(['updated_by'], ['users.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('code')
    )
    op.create_table('assessments',
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('code', sa.String(length=20), server_default=sa.text("'ASM-' || lpad(nextval('assessment_code_seq')::text, 5, '0')"), nullable=False),
        sa.Column('school_id', sa.Uuid(), nullable=False),
        sa.Column('author_id', sa.Uuid(), nullable=True),
        sa.Column('title', sa.String(length=160), nullable=False),
        sa.Column('note', sa.String(length=500), nullable=True),
        sa.Column('sections', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column('status', sa.String(length=10), nullable=False),
        sa.Column('opens_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('closes_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by', sa.Uuid(), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by', sa.Uuid(), nullable=True),
        sa.CheckConstraint("status IN ('draft','open','closed')", name='assessment_status'),
        sa.ForeignKeyConstraint(['author_id'], ['users.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['created_by'], ['users.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['school_id'], ['schools.id'], ),
        sa.ForeignKeyConstraint(['updated_by'], ['users.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('code')
    )
    op.create_table('assessment_classes',
        sa.Column('assessment_id', sa.Uuid(), nullable=False),
        sa.Column('class_id', sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(['assessment_id'], ['assessments.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['class_id'], ['classes.id'], ),
        sa.PrimaryKeyConstraint('assessment_id', 'class_id')
    )
    op.create_table('attempts',
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('assessment_id', sa.Uuid(), nullable=False),
        sa.Column('student_id', sa.Uuid(), nullable=False),
        sa.Column('school_id', sa.Uuid(), nullable=False),
        sa.Column('number', sa.Integer(), nullable=False),
        sa.Column('status', sa.String(length=12), nullable=False),
        sa.Column('sections', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column('started_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('submitted_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('scores', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.CheckConstraint("status IN ('in_progress','submitted')", name='attempt_status'),
        sa.ForeignKeyConstraint(['assessment_id'], ['assessments.id'], ),
        sa.ForeignKeyConstraint(['school_id'], ['schools.id'], ),
        sa.ForeignKeyConstraint(['student_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('assessment_id', 'student_id', 'number')
    )
    op.create_table('answers',
        sa.Column('attempt_id', sa.Uuid(), nullable=False),
        sa.Column('position', sa.Integer(), nullable=False),
        sa.Column('section', sa.Integer(), nullable=False),
        sa.Column('question_id', sa.Uuid(), nullable=False),
        sa.Column('snapshot', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column('reason', sa.String(length=200), nullable=False),
        sa.Column('response', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column('seq', sa.BigInteger(), nullable=False),
        sa.Column('saved_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('score', sa.Numeric(precision=5, scale=4, asdecimal=False), nullable=True),
        sa.ForeignKeyConstraint(['attempt_id'], ['attempts.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['question_id'], ['questions.id'], ),
        sa.PrimaryKeyConstraint('attempt_id', 'position')
    )
    op.create_table('media',
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('kind', sa.String(length=10), nullable=False),
        sa.Column('material_id', sa.Uuid(), nullable=True),
        sa.Column('question_id', sa.Uuid(), nullable=True),
        sa.Column('attempt_id', sa.Uuid(), nullable=True),
        sa.Column('uploaded_by', sa.Uuid(), nullable=True),
        sa.Column('status', sa.String(length=10), nullable=False),
        sa.Column('mime', sa.String(length=40), nullable=True),
        sa.Column('size', sa.BigInteger(), nullable=True),
        sa.Column('low_size', sa.BigInteger(), nullable=True),
        sa.Column('seconds', sa.Numeric(precision=8, scale=2, asdecimal=False), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("kind IN ('image','audio','video','animation','recording')", name='media_kind'),
        sa.CheckConstraint("status IN ('processing','ready','failed')", name='media_status'),
        sa.CheckConstraint('num_nonnulls(material_id, question_id, attempt_id) = 1', name='media_owner'),
        sa.ForeignKeyConstraint(['attempt_id'], ['attempts.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['material_id'], ['materials.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['question_id'], ['questions.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['uploaded_by'], ['users.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_assessments_school_id'), 'assessments', ['school_id'], unique=False)
    op.create_index('ix_question_pool', 'questions', ['status', 'objective_id', 'difficulty'], unique=False)
    op.create_index(op.f('ix_questions_school_id'), 'questions', ['school_id'], unique=False)
    op.create_index(op.f('ix_attempts_assessment_id'), 'attempts', ['assessment_id'], unique=False)
    op.create_index(op.f('ix_attempts_school_id'), 'attempts', ['school_id'], unique=False)
    op.create_index(op.f('ix_attempts_student_id'), 'attempts', ['student_id'], unique=False)
    op.create_index('uq_running_attempt', 'attempts', ['assessment_id', 'student_id'], unique=True, postgresql_where=sa.text("status = 'in_progress'"))
    op.create_index(op.f('ix_material_shares_material_id'), 'material_shares', ['material_id'], unique=False)
    op.create_index(op.f('ix_material_shares_to_school_id'), 'material_shares', ['to_school_id'], unique=False)
    op.create_index('uq_live_share', 'material_shares', ['material_id', 'to_school_id'], unique=True, postgresql_where=sa.text("status IN ('pending','active')"))
    op.create_index(op.f('ix_answers_question_id'), 'answers', ['question_id'], unique=False)
    op.create_index(op.f('ix_media_attempt_id'), 'media', ['attempt_id'], unique=False)
    op.create_index(op.f('ix_media_material_id'), 'media', ['material_id'], unique=False)
    op.create_index(op.f('ix_media_question_id'), 'media', ['question_id'], unique=False)
    op.create_foreign_key('fk_question_media', 'questions', 'media', ['media_id'], ['id'], ondelete='SET NULL')

def downgrade():
    raise NotImplementedError('Pulihkan dari backup untuk kembali ke versi 0011')

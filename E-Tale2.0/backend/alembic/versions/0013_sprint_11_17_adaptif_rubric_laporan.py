"""Sprint 11 sampai 17: tugas, pesan, rubric, mesin adaptif, notifikasi, dan arsip."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = '0013'
down_revision = '0012'


def upgrade():
    op.execute('CREATE SEQUENCE task_code_seq')
    op.create_table('log_archives',
        sa.Column('month', sa.Date(), nullable=False),
        sa.Column('rows', sa.Integer(), nullable=False),
        sa.Column('sha256', sa.String(length=64), nullable=False),
        sa.Column('file', sa.String(length=160), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint('month')
    )
    op.create_table('badges',
        sa.Column('student_id', sa.Uuid(), nullable=False),
        sa.Column('code', sa.String(length=30), nullable=False),
        sa.Column('earned_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['student_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('student_id', 'code')
    )
    op.create_table('config_versions',
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('kind', sa.String(length=10), nullable=False),
        sa.Column('number', sa.Integer(), nullable=False),
        sa.Column('values', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column('effective_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('reason', sa.String(length=500), nullable=False),
        sa.Column('approved_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('approved_by', sa.String(length=120), nullable=True),
        sa.Column('approved_note', sa.String(length=500), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by', sa.Uuid(), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by', sa.Uuid(), nullable=True),
        sa.CheckConstraint("kind IN ('engine','speaking','writing')", name='config_kind'),
        sa.ForeignKeyConstraint(['created_by'], ['users.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['updated_by'], ['users.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('kind', 'number')
    )
    op.create_table('learner_profiles',
        sa.Column('student_id', sa.Uuid(), nullable=False),
        sa.Column('goals', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column('focus', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column('confidence', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column('answered_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['student_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('student_id')
    )
    op.create_table('notification_preferences',
        sa.Column('user_id', sa.Uuid(), nullable=False),
        sa.Column('email', sa.Boolean(), nullable=False),
        sa.Column('whatsapp', sa.Boolean(), nullable=False),
        sa.Column('whatsapp_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('language', sa.String(length=2), nullable=False),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('user_id')
    )
    op.create_table('notifications',
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('user_id', sa.Uuid(), nullable=False),
        sa.Column('kind', sa.String(length=20), nullable=False),
        sa.Column('data', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column('link', sa.String(length=120), nullable=True),
        sa.Column('key', sa.String(length=160), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('read_at', sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('user_id', 'key')
    )
    op.create_index('ix_notification_user', 'notifications', ['user_id', 'created_at'], unique=False)
    op.create_table('student_exits',
        sa.Column('student_id', sa.Uuid(), nullable=False),
        sa.Column('left_on', sa.Date(), nullable=False),
        sa.Column('archived_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('file', sa.String(length=160), nullable=True),
        sa.ForeignKeyConstraint(['student_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('student_id')
    )
    op.create_table('deliveries',
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('notification_id', sa.Uuid(), nullable=False),
        sa.Column('channel', sa.String(length=10), nullable=False),
        sa.Column('status', sa.String(length=10), nullable=False),
        sa.Column('tries', sa.Integer(), nullable=False),
        sa.Column('next_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('sent_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('error', sa.String(length=120), nullable=True),
        sa.CheckConstraint("channel IN ('email','whatsapp')", name='delivery_channel'),
        sa.CheckConstraint("status IN ('queued','sent','failed')", name='delivery_status'),
        sa.ForeignKeyConstraint(['notification_id'], ['notifications.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('notification_id', 'channel')
    )
    op.create_index('ix_delivery_queue', 'deliveries', ['next_at'], unique=False, postgresql_where=sa.text("status = 'queued'"))
    op.create_table('learner_states',
        sa.Column('student_id', sa.Uuid(), nullable=False),
        sa.Column('subcompetency_id', sa.Uuid(), nullable=False),
        sa.Column('state', sa.String(length=20), nullable=False),
        sa.Column('level', sa.Integer(), nullable=True),
        sa.Column('level_since', sa.DateTime(timezone=True), nullable=True),
        sa.Column('evidence', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column('failures', sa.Integer(), nullable=False),
        sa.Column('reason', sa.String(length=40), nullable=True),
        sa.Column('mastered_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('due_on', sa.Date(), nullable=True),
        sa.Column('first_due_on', sa.Date(), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("state IN ('NOT_STARTED','INITIAL_ASSESSMENT','PROFILE_UPDATE','EVIDENCE_PENDING','LEARNING','PRACTICE','ASSESSMENT','FEEDBACK','REINFORCEMENT','MASTERED','REVIEW')", name='learner_state'),
        sa.CheckConstraint('level BETWEEN 1 AND 10', name='learner_level'),
        sa.ForeignKeyConstraint(['student_id'], ['users.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['subcompetency_id'], ['subcompetencies.id'], ),
        sa.PrimaryKeyConstraint('student_id', 'subcompetency_id')
    )
    op.create_index('ix_learner_mastered', 'learner_states', ['subcompetency_id', 'state'], unique=False)
    op.create_table('prerequisites',
        sa.Column('subcompetency_id', sa.Uuid(), nullable=False),
        sa.Column('requires_id', sa.Uuid(), nullable=False),
        sa.CheckConstraint('subcompetency_id <> requires_id', name='prerequisite_self'),
        sa.ForeignKeyConstraint(['requires_id'], ['subcompetencies.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['subcompetency_id'], ['subcompetencies.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('subcompetency_id', 'requires_id')
    )
    op.create_table('messages',
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('batch_id', sa.Uuid(), nullable=False),
        sa.Column('school_id', sa.Uuid(), nullable=False),
        sa.Column('sender_id', sa.Uuid(), nullable=False),
        sa.Column('recipient_id', sa.Uuid(), nullable=False),
        sa.Column('body', sa.Text(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('read_at', sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(['recipient_id'], ['users.id'], ),
        sa.ForeignKeyConstraint(['school_id'], ['schools.id'], ),
        sa.ForeignKeyConstraint(['sender_id'], ['users.id'], ),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_message_inbox', 'messages', ['recipient_id', 'created_at'], unique=False)
    op.create_index('ix_message_sent', 'messages', ['sender_id', 'created_at'], unique=False)
    op.create_index(op.f('ix_messages_school_id'), 'messages', ['school_id'], unique=False)
    op.create_table('learning_tasks',
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('code', sa.String(length=20), server_default=sa.text("'TGS-' || lpad(nextval('task_code_seq')::text, 6, '0')"), nullable=False),
        sa.Column('kind', sa.String(length=15), nullable=False),
        sa.Column('school_id', sa.Uuid(), nullable=False),
        sa.Column('teacher_id', sa.Uuid(), nullable=False),
        sa.Column('material_id', sa.Uuid(), nullable=False),
        sa.Column('class_id', sa.Uuid(), nullable=True),
        sa.Column('note', sa.String(length=500), nullable=True),
        sa.Column('due_on', sa.Date(), nullable=False),
        sa.Column('status', sa.String(length=10), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by', sa.Uuid(), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by', sa.Uuid(), nullable=True),
        sa.CheckConstraint("kind IN ('task','recommendation')", name='task_kind'),
        sa.CheckConstraint("status IN ('active','cancelled')", name='task_status'),
        sa.ForeignKeyConstraint(['class_id'], ['classes.id'], ),
        sa.ForeignKeyConstraint(['created_by'], ['users.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['material_id'], ['materials.id'], ),
        sa.ForeignKeyConstraint(['school_id'], ['schools.id'], ),
        sa.ForeignKeyConstraint(['teacher_id'], ['users.id'], ),
        sa.ForeignKeyConstraint(['updated_by'], ['users.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('code')
    )
    op.create_index(op.f('ix_learning_tasks_material_id'), 'learning_tasks', ['material_id'], unique=False)
    op.create_index(op.f('ix_learning_tasks_school_id'), 'learning_tasks', ['school_id'], unique=False)
    op.create_index(op.f('ix_learning_tasks_teacher_id'), 'learning_tasks', ['teacher_id'], unique=False)
    op.create_index('ix_task_class', 'learning_tasks', ['class_id', 'status'], unique=False)
    op.create_table('decisions',
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('student_id', sa.Uuid(), nullable=False),
        sa.Column('school_id', sa.Uuid(), nullable=False),
        sa.Column('subcompetency_id', sa.Uuid(), nullable=True),
        sa.Column('attempt_id', sa.Uuid(), nullable=True),
        sa.Column('config_id', sa.Uuid(), nullable=False),
        sa.Column('rule', sa.String(length=30), nullable=False),
        sa.Column('reason', sa.String(length=40), nullable=False),
        sa.Column('evidence', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column('output', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.ForeignKeyConstraint(['attempt_id'], ['attempts.id'], ),
        sa.ForeignKeyConstraint(['config_id'], ['config_versions.id'], ),
        sa.ForeignKeyConstraint(['school_id'], ['schools.id'], ),
        sa.ForeignKeyConstraint(['student_id'], ['users.id'], ),
        sa.ForeignKeyConstraint(['subcompetency_id'], ['subcompetencies.id'], ),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_decision_student', 'decisions', ['student_id', 'at'], unique=False)
    op.create_index(op.f('ix_decisions_attempt_id'), 'decisions', ['attempt_id'], unique=False)
    op.create_index(op.f('ix_decisions_school_id'), 'decisions', ['school_id'], unique=False)
    op.create_table('rubric_scores',
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('attempt_id', sa.Uuid(), nullable=False),
        sa.Column('position', sa.Integer(), nullable=False),
        sa.Column('config_id', sa.Uuid(), nullable=False),
        sa.Column('method', sa.String(length=10), nullable=False),
        sa.Column('provider', sa.String(length=80), nullable=True),
        sa.Column('scored_by', sa.Uuid(), nullable=True),
        sa.Column('dimensions', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column('total', sa.Numeric(precision=5, scale=2, asdecimal=False), nullable=True),
        sa.Column('feedback', sa.Text(), nullable=True),
        sa.Column('status', sa.String(length=10), nullable=False),
        sa.Column('tries', sa.Integer(), nullable=False),
        sa.Column('error', sa.String(length=60), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('finished_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('opened_at', sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("method IN ('auto','teacher')", name='rubric_method'),
        sa.CheckConstraint("status IN ('queued','proposed','final','replaced','failed')", name='rubric_status'),
        sa.CheckConstraint("status NOT IN ('proposed','final') OR total IS NOT NULL", name='rubric_total'),
        sa.ForeignKeyConstraint(['attempt_id'], ['attempts.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['config_id'], ['config_versions.id'], ),
        sa.ForeignKeyConstraint(['scored_by'], ['users.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_rubric_answer', 'rubric_scores', ['attempt_id', 'position'], unique=False)
    op.create_index('ix_rubric_queue', 'rubric_scores', ['created_at'], unique=False, postgresql_where=sa.text("status = 'queued'"))
    op.create_index('uq_rubric_final', 'rubric_scores', ['attempt_id', 'position'], unique=True, postgresql_where=sa.text("status = 'final'"))
    op.create_table('study_items',
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('student_id', sa.Uuid(), nullable=False),
        sa.Column('school_id', sa.Uuid(), nullable=False),
        sa.Column('material_id', sa.Uuid(), nullable=False),
        sa.Column('subcompetency_id', sa.Uuid(), nullable=False),
        sa.Column('task_id', sa.Uuid(), nullable=True),
        sa.Column('status', sa.String(length=10), nullable=False),
        sa.Column('due_on', sa.Date(), nullable=False),
        sa.Column('first_due_on', sa.Date(), nullable=True),
        sa.Column('late', sa.Boolean(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('opened_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('completed_at', sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("status IN ('open','done','cancelled')", name='study_status'),
        sa.ForeignKeyConstraint(['material_id'], ['materials.id'], ),
        sa.ForeignKeyConstraint(['school_id'], ['schools.id'], ),
        sa.ForeignKeyConstraint(['student_id'], ['users.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['subcompetency_id'], ['subcompetencies.id'], ),
        sa.ForeignKeyConstraint(['task_id'], ['learning_tasks.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('task_id', 'student_id')
    )
    op.create_index('ix_study_due', 'study_items', ['due_on'], unique=False, postgresql_where=sa.text("status = 'open'"))
    op.create_index(op.f('ix_study_items_material_id'), 'study_items', ['material_id'], unique=False)
    op.create_index(op.f('ix_study_items_school_id'), 'study_items', ['school_id'], unique=False)
    op.create_index('ix_study_student', 'study_items', ['student_id', 'status'], unique=False)
    op.create_index('uq_engine_item', 'study_items', ['student_id', 'material_id'], unique=True, postgresql_where=sa.text("status = 'open' AND task_id IS NULL"))
    op.add_column('answers', sa.Column('subcompetency_id', sa.Uuid(), nullable=True))
    # Jawaban lama mengikuti subkompetensi dari tujuan belajar soalnya.
    op.execute('UPDATE answers a SET subcompetency_id = o.subcompetency_id FROM questions q '
               'JOIN objectives o ON o.id = q.objective_id WHERE q.id = a.question_id')
    op.alter_column('answers', 'subcompetency_id', nullable=False)
    op.add_column('answers', sa.Column('helped', sa.Boolean(), server_default=sa.text('false'), nullable=False))
    op.create_index(op.f('ix_answers_subcompetency_id'), 'answers', ['subcompetency_id'], unique=False)
    op.create_foreign_key(None, 'answers', 'subcompetencies', ['subcompetency_id'], ['id'])
    op.add_column('attempts', sa.Column('mode', sa.String(length=10), server_default='class', nullable=False))
    op.add_column('attempts', sa.Column('skill', sa.String(length=12), nullable=True))
    op.add_column('attempts', sa.Column('subcompetency_id', sa.Uuid(), nullable=True))
    op.add_column('attempts', sa.Column('state', postgresql.JSONB(astext_type=sa.Text()), nullable=True))
    op.add_column('attempts', sa.Column('late', sa.Boolean(), server_default=sa.text('false'), nullable=False))
    op.add_column('attempts', sa.Column('processed_at', sa.DateTime(timezone=True), nullable=True))
    op.alter_column('attempts', 'assessment_id',
               existing_type=sa.UUID(),
               nullable=True)
    op.create_index('ix_attempt_submitted', 'attempts', ['school_id', 'submitted_at'], unique=False)
    op.create_index('uq_running_adaptive', 'attempts', ['student_id', 'mode', 'skill'], unique=True, postgresql_where=sa.text("status = 'in_progress' AND mode <> 'class'"))
    op.create_foreign_key(None, 'attempts', 'subcompetencies', ['subcompetency_id'], ['id'])
    op.add_column('consents', sa.Column('version', sa.Integer(), server_default=sa.text('1'), nullable=False))
    op.create_check_constraint('attempt_mode', 'attempts', "mode IN ('class','placement','practice','check')")
    op.create_check_constraint('attempt_assessment', 'attempts', "(mode = 'class') = (assessment_id IS NOT NULL)")
    # Log keputusan mesin tidak bisa diubah. Log aktivitas hanya boleh dihapus oleh arsip dan hanya bila lebih tua dari 5 tahun.
    op.execute("""
        CREATE FUNCTION decisions_append_only() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN RAISE EXCEPTION 'decisions hanya bisa ditambah'; END $$;
        CREATE TRIGGER decisions_no_change BEFORE UPDATE OR DELETE ON decisions
        FOR EACH ROW EXECUTE FUNCTION decisions_append_only();
        DROP TRIGGER audit_logs_no_change ON audit_logs;
        CREATE TRIGGER audit_logs_no_change BEFORE UPDATE OR TRUNCATE ON audit_logs
        FOR EACH STATEMENT EXECUTE FUNCTION audit_logs_append_only();
        CREATE FUNCTION audit_logs_keep() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            IF current_setting('etale.archive', true) = 'on' AND OLD.time < now() - interval '5 years' THEN RETURN OLD; END IF;
            RAISE EXCEPTION 'audit_logs hanya bisa ditambah';
        END $$;
        CREATE TRIGGER audit_logs_no_delete BEFORE DELETE ON audit_logs
        FOR EACH ROW EXECUTE FUNCTION audit_logs_keep();
    """)


def downgrade():
    raise NotImplementedError('Pulihkan dari backup untuk kembali ke versi 0012')

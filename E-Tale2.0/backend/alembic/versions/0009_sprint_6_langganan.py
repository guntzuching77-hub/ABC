"""sprint 6: paket, tarif, promo, langganan, tagihan, pembayaran"""
from alembic import op
import sqlalchemy as sa


revision = '0009'
down_revision = '0008'

# Mencatat kapan setiap akun berlisensi aktif. Super Admin dan Pembuat Materi tidak ditagih (PRD 3.2, 3.3).
SPANS = """
CREATE FUNCTION sync_license_spans(uid uuid) RETURNS void LANGUAGE plpgsql AS $$
BEGIN
  UPDATE license_spans s SET ended_at = now() WHERE s.user_id = uid AND s.ended_at IS NULL AND NOT EXISTS (
    SELECT 1 FROM user_roles r JOIN users u ON u.id = r.user_id
    WHERE r.user_id = uid AND u.status = 'active' AND r.role = s.role
      AND r.school_id IS NOT DISTINCT FROM s.school_id AND r.foundation_id IS NOT DISTINCT FROM s.foundation_id);
  INSERT INTO license_spans (user_id, role, school_id, foundation_id, started_at)
    SELECT r.user_id, r.role, r.school_id, r.foundation_id, now() FROM user_roles r JOIN users u ON u.id = r.user_id
    WHERE r.user_id = uid AND u.status = 'active' AND r.role NOT IN ('super_admin', 'material_creator')
    ON CONFLICT DO NOTHING;
END $$;
CREATE FUNCTION license_spans_from_role() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  PERFORM sync_license_spans(CASE WHEN TG_OP = 'DELETE' THEN OLD.user_id ELSE NEW.user_id END);
  RETURN NULL;
END $$;
CREATE FUNCTION license_spans_from_user() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN PERFORM sync_license_spans(NEW.id); RETURN NULL; END $$;
CREATE TRIGGER license_spans_role AFTER INSERT OR UPDATE OR DELETE ON user_roles
  FOR EACH ROW EXECUTE FUNCTION license_spans_from_role();
CREATE TRIGGER license_spans_user AFTER UPDATE OF status ON users
  FOR EACH ROW WHEN (OLD.status IS DISTINCT FROM NEW.status) EXECUTE FUNCTION license_spans_from_user();
"""



def upgrade():
    op.execute('CREATE SEQUENCE subscription_code_seq')
    op.execute('CREATE SEQUENCE invoice_code_seq')
    op.execute('CREATE SEQUENCE payment_code_seq')
    op.create_table('plans',
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('code', sa.String(length=30), nullable=False),
        sa.Column('name', sa.String(length=120), nullable=False),
        sa.Column('description', sa.String(length=500), nullable=True),
        sa.Column('quota', sa.Integer(), nullable=True),
        sa.Column('status', sa.String(length=10), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by', sa.Uuid(), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by', sa.Uuid(), nullable=True),
        sa.ForeignKeyConstraint(['created_by'], ['users.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['updated_by'], ['users.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('code')
    )
    op.create_table('price_rates',
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('kind', sa.String(length=12), nullable=False),
        sa.Column('plan_id', sa.Uuid(), nullable=True),
        sa.Column('item', sa.String(length=20), nullable=True),
        sa.Column('cycle', sa.String(length=10), nullable=False),
        sa.Column('area', sa.String(length=80), nullable=True),
        sa.Column('level', sa.String(length=10), nullable=True),
        sa.Column('min_count', sa.Integer(), nullable=False),
        sa.Column('price', sa.BigInteger(), nullable=False),
        sa.Column('valid_from', sa.Date(), nullable=False),
        sa.Column('valid_to', sa.Date(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by', sa.Uuid(), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by', sa.Uuid(), nullable=True),
        sa.CheckConstraint("(kind = 'subscription' AND plan_id IS NOT NULL AND item IS NULL) OR (kind = 'learning' AND plan_id IS NULL AND item IS NOT NULL)", name='rate_kind'),
        sa.CheckConstraint("cycle IN ('monthly','yearly')", name='rate_cycle'),
        sa.CheckConstraint('price >= 0 AND min_count >= 1 AND (valid_to IS NULL OR valid_to >= valid_from)', name='rate_values'),
        sa.ForeignKeyConstraint(['created_by'], ['users.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['plan_id'], ['plans.id'], ),
        sa.ForeignKeyConstraint(['updated_by'], ['users.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_table('promos',
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('code', sa.String(length=30), nullable=False),
        sa.Column('name', sa.String(length=120), nullable=False),
        sa.Column('applies_to', sa.String(length=12), nullable=False),
        sa.Column('kind', sa.String(length=10), nullable=False),
        sa.Column('value', sa.BigInteger(), nullable=False),
        sa.Column('cycle', sa.String(length=10), nullable=True),
        sa.Column('area', sa.String(length=80), nullable=True),
        sa.Column('level', sa.String(length=10), nullable=True),
        sa.Column('valid_from', sa.Date(), nullable=False),
        sa.Column('valid_to', sa.Date(), nullable=False),
        sa.Column('status', sa.String(length=10), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by', sa.Uuid(), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by', sa.Uuid(), nullable=True),
        sa.CheckConstraint("applies_to IN ('subscription','learning')", name='promo_target'),
        sa.CheckConstraint("kind IN ('percent','amount','months')", name='promo_kind'),
        sa.CheckConstraint("value > 0 AND (kind <> 'percent' OR value <= 100) AND (kind <> 'months' OR cycle = 'yearly')", name='promo_value'),
        sa.CheckConstraint('valid_to >= valid_from', name='promo_dates'),
        sa.ForeignKeyConstraint(['created_by'], ['users.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['updated_by'], ['users.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('code')
    )
    op.create_table('billing_settings',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('bank_name', sa.String(length=80), nullable=True),
        sa.Column('bank_account', sa.String(length=40), nullable=True),
        sa.Column('bank_holder', sa.String(length=120), nullable=True),
        sa.Column('due_days', sa.Integer(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by', sa.Uuid(), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by', sa.Uuid(), nullable=True),
        sa.ForeignKeyConstraint(['created_by'], ['users.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['updated_by'], ['users.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_table('license_spans',
        sa.Column('id', sa.Uuid(), server_default=sa.text('gen_random_uuid()'), nullable=False),
        sa.Column('user_id', sa.Uuid(), nullable=False),
        sa.Column('role', sa.String(length=20), nullable=False),
        sa.Column('school_id', sa.Uuid(), nullable=True),
        sa.Column('foundation_id', sa.Uuid(), nullable=True),
        sa.Column('started_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('ended_at', sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(['foundation_id'], ['foundations.id'], ),
        sa.ForeignKeyConstraint(['school_id'], ['schools.id'], ),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_table('subscriptions',
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('code', sa.String(length=20), server_default=sa.text("'SUB-' || lpad(nextval('subscription_code_seq')::text, 4, '0')"), nullable=False),
        sa.Column('school_id', sa.Uuid(), nullable=True),
        sa.Column('foundation_id', sa.Uuid(), nullable=True),
        sa.Column('plan_id', sa.Uuid(), nullable=False),
        sa.Column('cycle', sa.String(length=10), nullable=False),
        sa.Column('quota', sa.Integer(), nullable=True),
        sa.Column('students_paid_by', sa.String(length=10), nullable=False),
        sa.Column('started_on', sa.Date(), nullable=False),
        sa.Column('ended_on', sa.Date(), nullable=True),
        sa.Column('status', sa.String(length=10), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by', sa.Uuid(), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by', sa.Uuid(), nullable=True),
        sa.CheckConstraint("cycle IN ('monthly','yearly')", name='subscription_cycle'),
        sa.CheckConstraint("students_paid_by IN ('holder','parent')", name='subscription_students'),
        sa.CheckConstraint('(school_id IS NULL) <> (foundation_id IS NULL)', name='subscription_holder'),
        sa.ForeignKeyConstraint(['created_by'], ['users.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['foundation_id'], ['foundations.id'], ),
        sa.ForeignKeyConstraint(['plan_id'], ['plans.id'], ),
        sa.ForeignKeyConstraint(['school_id'], ['schools.id'], ),
        sa.ForeignKeyConstraint(['updated_by'], ['users.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('code')
    )
    op.create_table('invoices',
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('code', sa.String(length=20), server_default=sa.text("'INV-' || lpad(nextval('invoice_code_seq')::text, 6, '0')"), nullable=False),
        sa.Column('kind', sa.String(length=12), nullable=False),
        sa.Column('subscription_id', sa.Uuid(), nullable=True),
        sa.Column('school_id', sa.Uuid(), nullable=True),
        sa.Column('foundation_id', sa.Uuid(), nullable=True),
        sa.Column('student_id', sa.Uuid(), nullable=True),
        sa.Column('period_start', sa.Date(), nullable=False),
        sa.Column('period_end', sa.Date(), nullable=False),
        sa.Column('issued_on', sa.Date(), nullable=False),
        sa.Column('due_on', sa.Date(), nullable=False),
        sa.Column('subtotal', sa.BigInteger(), nullable=False),
        sa.Column('discount', sa.BigInteger(), nullable=False),
        sa.Column('total', sa.BigInteger(), nullable=False),
        sa.Column('promo_id', sa.Uuid(), nullable=True),
        sa.Column('status', sa.String(length=10), nullable=False),
        sa.Column('paid_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('void_reason', sa.String(length=255), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by', sa.Uuid(), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by', sa.Uuid(), nullable=True),
        sa.CheckConstraint("(kind = 'student') = (student_id IS NOT NULL)", name='invoice_student'),
        sa.CheckConstraint("(kind = 'subscription') = (subscription_id IS NOT NULL)", name='invoice_subscription'),
        sa.CheckConstraint("kind IN ('subscription','license','student')", name='invoice_kind'),
        sa.CheckConstraint("status IN ('open','paid','void')", name='invoice_status'),
        sa.CheckConstraint('total >= 0 AND discount >= 0', name='invoice_total'),
        sa.ForeignKeyConstraint(['created_by'], ['users.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['foundation_id'], ['foundations.id'], ),
        sa.ForeignKeyConstraint(['promo_id'], ['promos.id'], ),
        sa.ForeignKeyConstraint(['school_id'], ['schools.id'], ),
        sa.ForeignKeyConstraint(['student_id'], ['users.id'], ),
        sa.ForeignKeyConstraint(['subscription_id'], ['subscriptions.id'], ),
        sa.ForeignKeyConstraint(['updated_by'], ['users.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('code')
    )
    op.create_table('invoice_items',
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('invoice_id', sa.Uuid(), nullable=False),
        sa.Column('position', sa.Integer(), nullable=False),
        sa.Column('kind', sa.String(length=20), nullable=False),
        sa.Column('school_id', sa.Uuid(), nullable=True),
        sa.Column('ref_id', sa.Uuid(), nullable=True),
        sa.Column('label', sa.String(length=200), nullable=False),
        sa.Column('quantity', sa.Integer(), nullable=False),
        sa.Column('days', sa.Integer(), nullable=True),
        sa.Column('period_days', sa.Integer(), nullable=True),
        sa.Column('unit_price', sa.BigInteger(), nullable=False),
        sa.Column('amount', sa.BigInteger(), nullable=False),
        sa.ForeignKeyConstraint(['invoice_id'], ['invoices.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['school_id'], ['schools.id'], ),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_table('payments',
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('code', sa.String(length=20), server_default=sa.text("'PAY-' || lpad(nextval('payment_code_seq')::text, 6, '0')"), nullable=False),
        sa.Column('invoice_id', sa.Uuid(), nullable=False),
        sa.Column('amount', sa.BigInteger(), nullable=False),
        sa.Column('paid_on', sa.Date(), nullable=False),
        sa.Column('reference', sa.String(length=120), nullable=True),
        sa.Column('status', sa.String(length=10), nullable=False),
        sa.Column('reject_reason', sa.String(length=255), nullable=True),
        sa.Column('checked_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('checked_by', sa.Uuid(), nullable=True),
        sa.Column('proof', sa.LargeBinary(), nullable=True),
        sa.Column('proof_type', sa.String(length=20), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by', sa.Uuid(), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by', sa.Uuid(), nullable=True),
        sa.CheckConstraint("status IN ('pending','verified','rejected')", name='payment_status'),
        sa.CheckConstraint('amount > 0', name='payment_amount'),
        sa.ForeignKeyConstraint(['checked_by'], ['users.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['created_by'], ['users.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['invoice_id'], ['invoices.id'], ),
        sa.ForeignKeyConstraint(['updated_by'], ['users.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('code')
    )
    op.create_index(op.f('ix_price_rates_plan_id'), 'price_rates', ['plan_id'], unique=False)
    op.create_index(op.f('ix_license_spans_foundation_id'), 'license_spans', ['foundation_id'], unique=False)
    op.create_index(op.f('ix_license_spans_school_id'), 'license_spans', ['school_id'], unique=False)
    op.create_index(op.f('ix_license_spans_user_id'), 'license_spans', ['user_id'], unique=False)
    op.create_index('uq_open_span', 'license_spans', ['user_id', 'role', 'school_id', 'foundation_id'], unique=True, postgresql_where=sa.text('ended_at IS NULL'), postgresql_nulls_not_distinct=True)
    op.create_index(op.f('ix_subscriptions_foundation_id'), 'subscriptions', ['foundation_id'], unique=False)
    op.create_index(op.f('ix_subscriptions_school_id'), 'subscriptions', ['school_id'], unique=False)
    op.create_index('uq_foundation_subscription', 'subscriptions', ['foundation_id'], unique=True, postgresql_where=sa.text("status = 'active'"))
    op.create_index('uq_school_subscription', 'subscriptions', ['school_id'], unique=True, postgresql_where=sa.text("status = 'active'"))
    op.create_index('ix_invoice_open', 'invoices', ['kind', 'due_on'], unique=False, postgresql_where=sa.text("status = 'open'"))
    op.create_index(op.f('ix_invoices_foundation_id'), 'invoices', ['foundation_id'], unique=False)
    op.create_index(op.f('ix_invoices_school_id'), 'invoices', ['school_id'], unique=False)
    op.create_index(op.f('ix_invoices_student_id'), 'invoices', ['student_id'], unique=False)
    op.create_index('uq_invoice_license', 'invoices', ['school_id', 'period_start'], unique=True, postgresql_where=sa.text("status <> 'void' AND kind = 'license'"))
    op.create_index('uq_invoice_student', 'invoices', ['student_id', 'school_id', 'period_start'], unique=True, postgresql_where=sa.text("status <> 'void' AND kind = 'student'"))
    op.create_index('uq_invoice_subscription', 'invoices', ['subscription_id', 'period_start'], unique=True, postgresql_where=sa.text("status <> 'void' AND kind = 'subscription'"))
    op.create_index(op.f('ix_invoice_items_invoice_id'), 'invoice_items', ['invoice_id'], unique=False)
    op.create_index(op.f('ix_invoice_items_ref_id'), 'invoice_items', ['ref_id'], unique=False)
    op.create_index(op.f('ix_invoice_items_school_id'), 'invoice_items', ['school_id'], unique=False)
    op.create_index(op.f('ix_payments_invoice_id'), 'payments', ['invoice_id'], unique=False)
    op.add_column('school_settings', sa.Column('fee_cycle', sa.String(10), nullable=False, server_default='monthly'))
    op.add_column('school_settings', sa.Column('fee_skills', sa.String(80), nullable=False, server_default=''))
    op.create_check_constraint('settings_fee_cycle', 'school_settings', "fee_cycle IN ('monthly','yearly')")
    op.execute(SPANS)
    # Akun yang sudah ada dihitung aktif sejak akunnya dibuat; riwayat nonaktif sebelum versi ini tidak tercatat.
    op.execute("""INSERT INTO license_spans (user_id, role, school_id, foundation_id, started_at)
                  SELECT u.id, r.role, r.school_id, r.foundation_id, u.created_at FROM users u
                  JOIN user_roles r ON r.user_id = u.id
                  WHERE u.status = 'active' AND r.role NOT IN ('super_admin', 'material_creator')""")

def downgrade():
    raise NotImplementedError('Pulihkan dari backup untuk kembali ke versi 0008')

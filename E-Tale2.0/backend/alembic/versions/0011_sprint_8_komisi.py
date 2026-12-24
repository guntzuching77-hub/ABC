"""sprint 8: komisi, payout, dan pendapatan"""
from alembic import op
import sqlalchemy as sa


revision = '0011'
down_revision = '0010'


def upgrade():
    op.execute('CREATE SEQUENCE payout_code_seq')
    op.create_table('commission_rules',
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('kind', sa.String(length=10), nullable=False),
        sa.Column('system_pct', sa.Integer(), nullable=False),
        sa.Column('school_pct', sa.Integer(), nullable=False),
        sa.Column('valid_from', sa.Date(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by', sa.Uuid(), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by', sa.Uuid(), nullable=True),
        sa.CheckConstraint("kind IN ('learning','material')", name='commission_kind'),
        sa.CheckConstraint("system_pct >= 0 AND school_pct >= 0 AND system_pct + school_pct <= 100 AND (kind = 'material' OR system_pct + school_pct = 100)", name='commission_pct'),
        sa.ForeignKeyConstraint(['created_by'], ['users.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['updated_by'], ['users.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('kind', 'valid_from')
    )
    op.create_table('payouts',
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('code', sa.String(length=20), server_default=sa.text("'OUT-' || lpad(nextval('payout_code_seq')::text, 5, '0')"), nullable=False),
        sa.Column('creator_id', sa.Uuid(), nullable=True),
        sa.Column('school_id', sa.Uuid(), nullable=True),
        sa.Column('amount', sa.BigInteger(), nullable=False),
        sa.Column('status', sa.String(length=10), nullable=False),
        sa.Column('paid_on', sa.Date(), nullable=True),
        sa.Column('reference', sa.String(length=120), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by', sa.Uuid(), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by', sa.Uuid(), nullable=True),
        sa.CheckConstraint("status IN ('pending','paid','cancelled')", name='payout_status'),
        sa.CheckConstraint('(creator_id IS NULL) <> (school_id IS NULL)', name='payout_party'),
        sa.ForeignKeyConstraint(['created_by'], ['users.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['creator_id'], ['users.id'], ),
        sa.ForeignKeyConstraint(['school_id'], ['schools.id'], ),
        sa.ForeignKeyConstraint(['updated_by'], ['users.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('code')
    )
    op.create_table('earnings',
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('item_id', sa.Uuid(), nullable=False),
        sa.Column('invoice_id', sa.Uuid(), nullable=False),
        sa.Column('period', sa.Date(), nullable=False),
        sa.Column('party', sa.String(length=10), nullable=False),
        sa.Column('school_id', sa.Uuid(), nullable=False),
        sa.Column('creator_id', sa.Uuid(), nullable=True),
        sa.Column('material_id', sa.Uuid(), nullable=True),
        sa.Column('pct', sa.Integer(), nullable=False),
        sa.Column('base', sa.BigInteger(), nullable=False),
        sa.Column('amount', sa.BigInteger(), nullable=False),
        sa.Column('payout_id', sa.Uuid(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("party IN ('system','school','creator')", name='earning_party'),
        sa.ForeignKeyConstraint(['creator_id'], ['users.id'], ),
        sa.ForeignKeyConstraint(['invoice_id'], ['invoices.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['item_id'], ['invoice_items.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['payout_id'], ['payouts.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['school_id'], ['schools.id'], ),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('item_id', 'party')
    )
    op.create_index(op.f('ix_payouts_creator_id'), 'payouts', ['creator_id'], unique=False)
    op.create_index(op.f('ix_payouts_school_id'), 'payouts', ['school_id'], unique=False)
    op.create_index(op.f('ix_earnings_creator_id'), 'earnings', ['creator_id'], unique=False)
    op.create_index(op.f('ix_earnings_invoice_id'), 'earnings', ['invoice_id'], unique=False)
    op.create_index(op.f('ix_earnings_material_id'), 'earnings', ['material_id'], unique=False)
    op.create_index(op.f('ix_earnings_payout_id'), 'earnings', ['payout_id'], unique=False)
    op.create_index(op.f('ix_earnings_school_id'), 'earnings', ['school_id'], unique=False)

def downgrade():
    raise NotImplementedError('Pulihkan dari backup untuk kembali ke versi 0010')

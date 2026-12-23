"""kode user dan kelas, serta dibuat/diubah oleh dan kapan"""
from alembic import op
import sqlalchemy as sa


revision = '0004'
down_revision = '0003'

CODES = (('users', 'user_code_seq', 'USR', 6), ('classes', 'class_code_seq', 'KLS', 4))


def upgrade():
    for table, sequence, prefix, width in CODES:
        op.execute(sa.schema.CreateSequence(sa.Sequence(sequence)))
        default = sa.text(f"'{prefix}-' || lpad(nextval('{sequence}')::text, {width}, '0')")
        op.add_column(table, sa.Column('code', sa.String(20), server_default=default, nullable=False))
        op.create_unique_constraint(f'{table}_code_key', table, ['code'])
    for table in ('users', 'foundations', 'schools', 'classes'):
        columns = ['updated_at'] if table == 'users' else ['created_at', 'updated_at']
        for column in columns:
            op.add_column(table, sa.Column(column, sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False))
        if table == 'users':
            op.execute('UPDATE users SET updated_at = created_at')
        for column in ('created_by', 'updated_by'):
            op.add_column(table, sa.Column(column, sa.Uuid(), nullable=True))
            op.create_foreign_key(f'{table}_{column}_fkey', table, 'users', [column], ['id'], ondelete='SET NULL')


def downgrade():
    for table in ('users', 'foundations', 'schools', 'classes'):
        for column in ('created_by', 'updated_by'):
            op.drop_column(table, column)
        op.drop_column(table, 'updated_at')
        if table != 'users':
            op.drop_column(table, 'created_at')
    for table, sequence, _, _ in CODES:
        op.drop_column(table, 'code')
        op.execute(sa.schema.DropSequence(sa.Sequence(sequence)))

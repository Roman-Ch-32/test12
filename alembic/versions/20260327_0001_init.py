from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = '20260327_0001'
down_revision = None
branch_labels = None
depends_on = None


currency_enum = postgresql.ENUM(
    'RUB',
    'USD',
    'EUR',
    name='currency_enum',
    create_type=False,
)
payment_status_enum = postgresql.ENUM(
    'pending',
    'succeeded',
    'failed',
    name='payment_status_enum',
    create_type=False,
)
outbox_status_enum = postgresql.ENUM(
    'pending',
    'published',
    'failed',
    name='outbox_status_enum',
    create_type=False,
)


def upgrade() -> None:
    currency_enum.create(op.get_bind(), checkfirst=True)
    payment_status_enum.create(op.get_bind(), checkfirst=True)
    outbox_status_enum.create(op.get_bind(), checkfirst=True)

    op.create_table(
        'payments',
        sa.Column('id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('amount', sa.Numeric(18, 2), nullable=False),
        sa.Column('currency', currency_enum, nullable=False),
        sa.Column('description', sa.Text(), nullable=False),
        sa.Column(
            'metadata',
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column(
            'status',
            payment_status_enum,
            nullable=False,
            server_default='pending',
        ),
        sa.Column('idempotency_key', sa.String(length=128), nullable=False),
        sa.Column('webhook_url', sa.Text(), nullable=False),
        sa.Column(
            'created_at',
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text('now()'),
        ),
        sa.Column('processed_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('webhook_delivered_at', sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('idempotency_key', name='uq_payments_idempotency_key'),
    )

    op.create_table(
        'outbox',
        sa.Column('id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('payment_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('event_type', sa.String(length=64), nullable=False),
        sa.Column('exchange', sa.String(length=128), nullable=False),
        sa.Column('routing_key', sa.String(length=128), nullable=False),
        sa.Column(
            'payload',
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
        ),
        sa.Column(
            'status',
            outbox_status_enum,
            nullable=False,
            server_default='pending',
        ),
        sa.Column('attempts', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('error_message', sa.Text(), nullable=True),
        sa.Column(
            'created_at',
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text('now()'),
        ),
        sa.Column('published_at', sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(['payment_id'], ['payments.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
    )

    op.create_index(
        'ix_outbox_status_created_at',
        'outbox',
        ['status', 'created_at'],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index('ix_outbox_status_created_at', table_name='outbox')
    op.drop_table('outbox')
    op.drop_table('payments')

    outbox_status_enum.drop(op.get_bind(), checkfirst=True)
    payment_status_enum.drop(op.get_bind(), checkfirst=True)
    currency_enum.drop(op.get_bind(), checkfirst=True)
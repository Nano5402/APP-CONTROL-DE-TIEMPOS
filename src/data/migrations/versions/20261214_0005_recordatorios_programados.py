"""recordatorios programados

Revisión: 0005
Anterior: 0004
Fecha: 2026-12-14 10:50:00.000000
"""
from __future__ import annotations

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa


revision: str = '0005'
down_revision: str | Sequence[str] | None = '0004'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        'recordatorios_programados',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('titulo', sa.String(length=200), nullable=False),
        sa.Column('descripcion', sa.Text(), nullable=True),
        sa.Column('fecha_hora', sa.DateTime(), nullable=False),
        sa.Column('prioridad', sa.String(length=20), nullable=False),
        sa.Column('completado', sa.Boolean(), nullable=False),
        sa.Column('notificado', sa.Boolean(), nullable=False),
        sa.Column('creado_en', sa.DateTime(), nullable=False),
        sa.CheckConstraint(
            "prioridad IS NULL OR prioridad IN ('alta', 'media', 'baja')",
            name=op.f('ck_recordatorios_programados_prioridad'),
        ),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_recordatorios_programados')),
    )
    with op.batch_alter_table('recordatorios_programados', schema=None) as batch_op:
        batch_op.create_index(
            batch_op.f('ix_recordatorios_programados_pendientes'),
            ['completado', 'notificado', 'fecha_hora'],
            unique=False,
        )


def downgrade() -> None:
    with op.batch_alter_table('recordatorios_programados', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_recordatorios_programados_pendientes'))

    op.drop_table('recordatorios_programados')

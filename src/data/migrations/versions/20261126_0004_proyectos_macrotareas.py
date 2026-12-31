"""proyectos macrotareas

Revisión: 0004
Anterior: 0003
Fecha: 2026-11-26 09:30:00.000000
"""
from __future__ import annotations

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa


revision: str = '0004'
down_revision: str | Sequence[str] | None = '0003'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        'macro_tareas',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('titulo', sa.String(length=200), nullable=False),
        sa.Column('descripcion', sa.Text(), nullable=True),
        sa.Column('responsable', sa.String(length=120), nullable=False),
        sa.Column('categoria_id', sa.Integer(), nullable=True),
        sa.Column('solicitante_id', sa.Integer(), nullable=True),
        sa.Column('prioridad', sa.String(length=20), nullable=False),
        sa.Column('estado', sa.String(length=20), nullable=False),
        sa.Column('fecha_inicio', sa.Date(), nullable=False),
        sa.Column('fecha_fin', sa.Date(), nullable=True),
        sa.Column('tiempo_dedicado_manual_min', sa.Integer(), nullable=False),
        sa.Column('unidad_tiempo', sa.String(length=20), nullable=False),
        sa.Column('valor_unidad', sa.Float(), nullable=False),
        sa.Column('motivo_espera', sa.Text(), nullable=True),
        sa.Column('creado_en', sa.DateTime(), nullable=False),
        sa.Column('actualizado_en', sa.DateTime(), nullable=False),
        sa.CheckConstraint(
            "prioridad IS NULL OR prioridad IN ('minima', 'normal', 'maxima')",
            name=op.f('ck_macro_tareas_prioridad'),
        ),
        sa.CheckConstraint(
            "estado IS NULL OR estado IN ('en_curso', 'en_pausa', 'completado', 'cancelado')",
            name=op.f('ck_macro_tareas_estado'),
        ),
        sa.CheckConstraint(
            "unidad_tiempo IS NULL OR unidad_tiempo IN ('semanas', 'dias', 'horas')",
            name=op.f('ck_macro_tareas_unidad_tiempo'),
        ),
        sa.ForeignKeyConstraint(
            ['categoria_id'],
            ['categorias.id'],
            name=op.f('fk_macro_tareas_categoria_id_categorias'),
            ondelete='SET NULL',
        ),
        sa.ForeignKeyConstraint(
            ['solicitante_id'],
            ['solicitantes.id'],
            name=op.f('fk_macro_tareas_solicitante_id_solicitantes'),
            ondelete='SET NULL',
        ),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_macro_tareas')),
    )
    with op.batch_alter_table('macro_tareas', schema=None) as batch_op:
        batch_op.create_index(
            batch_op.f('ix_macro_tareas_estado'),
            ['estado'],
            unique=False,
        )
        batch_op.create_index(
            batch_op.f('ix_macro_tareas_fechas'),
            ['fecha_inicio', 'fecha_fin'],
            unique=False,
        )

    with op.batch_alter_table('actividades', schema=None) as batch_op:
        batch_op.add_column(sa.Column('macro_tarea_id', sa.Integer(), nullable=True))
        batch_op.create_foreign_key(
            op.f('fk_actividades_macro_tarea_id_macro_tareas'),
            'macro_tareas',
            ['macro_tarea_id'],
            ['id'],
            ondelete='SET NULL',
        )
        batch_op.create_index(
            batch_op.f('ix_actividades_macro_tarea_id'),
            ['macro_tarea_id'],
            unique=False,
        )


def downgrade() -> None:
    with op.batch_alter_table('actividades', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_actividades_macro_tarea_id'))
        batch_op.drop_constraint(op.f('fk_actividades_macro_tarea_id_macro_tareas'), type_='foreignkey')
        batch_op.drop_column('macro_tarea_id')

    with op.batch_alter_table('macro_tareas', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_macro_tareas_fechas'))
        batch_op.drop_index(batch_op.f('ix_macro_tareas_estado'))

    op.drop_table('macro_tareas')

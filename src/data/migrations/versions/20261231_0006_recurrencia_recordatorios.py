"""recurrencia en recordatorios programados

Revisión: 0006
Anterior: 0005
Fecha: 2026-12-31 10:00:00.000000
"""
from __future__ import annotations

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa


revision: str = "0006"
down_revision: str | Sequence[str] | None = "0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("recordatorios_programados", schema=None) as batch_op:
        batch_op.add_column(
            sa.Column(
                "recurrencia",
                sa.String(length=20),
                nullable=False,
                server_default="ninguna",
            )
        )
        batch_op.add_column(
            sa.Column("dias_semana", sa.String(length=20), nullable=True)
        )
        batch_op.create_check_constraint(
            batch_op.f("ck_recordatorios_programados_recurrencia"),
            "recurrencia IS NULL OR recurrencia IN ('ninguna', 'diaria', 'laborales', 'semanal', 'mensual')",
        )


def downgrade() -> None:
    with op.batch_alter_table("recordatorios_programados", schema=None) as batch_op:
        batch_op.drop_constraint(
            batch_op.f("ck_recordatorios_programados_recurrencia"),
            type_="check",
        )
        batch_op.drop_column("dias_semana")
        batch_op.drop_column("recurrencia")

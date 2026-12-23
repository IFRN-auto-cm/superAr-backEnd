"""Cria tabelas de usuários, prédios, vínculos de supervisão/gerência e logs.

Revision ID: 7b1e4c2d9a10
Revises: 3ad671a8c219
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "7b1e4c2d9a10"
down_revision: Union[str, Sequence[str], None] = "3ad671a8c219"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "usuarios",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("matricula", sa.String(50), nullable=False),
        sa.Column("nome", sa.String(200), nullable=False),
        sa.Column("email", sa.String(200)),
        sa.Column("foto_url", sa.String(500)),
        sa.Column("vinculo", sa.String(50)),
        sa.Column("papel", sa.String(20), nullable=False, server_default="usuario"),
        sa.Column("origem", sa.String(10), nullable=False, server_default="suap"),
        sa.Column("senha_hash", sa.String(255)),
        sa.Column("ativo", sa.Boolean(), nullable=False, server_default="1"),
        sa.Column("criado_em", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.Column("ultimo_login", sa.DateTime()),
        sa.UniqueConstraint("matricula", name="uq_usuarios_matricula"),
    )

    op.create_table(
        "predios",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("nome", sa.String(100), nullable=False),
        sa.UniqueConstraint("nome", name="uq_predios_nome"),
    )

    op.create_table(
        "supervisor_salas",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("usuario_id", sa.Integer(), nullable=False),
        sa.Column("sala_id", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(["usuario_id"], ["usuarios.id"], ondelete="CASCADE",
                                name="fk_supervisor_salas_usuario"),
        sa.ForeignKeyConstraint(["sala_id"], ["salas.id"], ondelete="CASCADE",
                                name="fk_supervisor_salas_sala"),
        sa.UniqueConstraint("usuario_id", "sala_id", name="uq_supervisor_sala"),
    )

    op.create_table(
        "gerente_predios",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("usuario_id", sa.Integer(), nullable=False),
        sa.Column("predio_id", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(["usuario_id"], ["usuarios.id"], ondelete="CASCADE",
                                name="fk_gerente_predios_usuario"),
        sa.ForeignKeyConstraint(["predio_id"], ["predios.id"], ondelete="CASCADE",
                                name="fk_gerente_predios_predio"),
        sa.UniqueConstraint("usuario_id", "predio_id", name="uq_gerente_predio"),
    )

    op.create_table(
        "logs",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("usuario_id", sa.Integer()),
        sa.Column("tipo", sa.String(50), nullable=False),
        sa.Column("descricao", sa.Text(), nullable=False),
        sa.Column("detalhes", sa.JSON()),
        sa.Column("criado_em", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["usuario_id"], ["usuarios.id"], ondelete="SET NULL",
                                name="fk_logs_usuario"),
    )
    op.create_index("ix_logs_criado_em", "logs", ["criado_em"])
    op.create_index("ix_logs_tipo", "logs", ["tipo"])

    op.add_column("salas", sa.Column("predio_id", sa.Integer(), nullable=True))
    op.create_foreign_key(
        "fk_salas_predio", "salas", "predios", ["predio_id"], ["id"],
        ondelete="SET NULL",
    )

    # Aproveita o texto já existente em salas.predio para criar os prédios.
    op.execute(
        """
        INSERT INTO predios (nome)
        SELECT DISTINCT TRIM(predio) FROM salas
        WHERE predio IS NOT NULL AND TRIM(predio) <> ''
        """
    )
    op.execute(
        """
        UPDATE salas s JOIN predios p ON p.nome = TRIM(s.predio)
        SET s.predio_id = p.id
        """
    )


def downgrade() -> None:
    op.drop_constraint("fk_salas_predio", "salas", type_="foreignkey")
    op.drop_column("salas", "predio_id")
    op.drop_index("ix_logs_tipo", table_name="logs")
    op.drop_index("ix_logs_criado_em", table_name="logs")
    op.drop_table("logs")
    op.drop_table("gerente_predios")
    op.drop_table("supervisor_salas")
    op.drop_table("predios")
    op.drop_table("usuarios")

"""Modelos da administração: usuários, papéis, vínculos e logs."""
from datetime import datetime
from typing import Optional

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from database import Base

PAPEL_USUARIO = "usuario"
PAPEL_SUPERVISOR = "supervisor"
PAPEL_GERENTE = "gerente"
PAPEL_ADMINISTRADOR = "administrador"

# Ordem hierárquica: cada papel herda as permissões dos anteriores.
PAPEIS = (
    PAPEL_USUARIO,
    PAPEL_SUPERVISOR,
    PAPEL_GERENTE,
    PAPEL_ADMINISTRADOR,
)

ORIGEM_SUAP = "suap"
ORIGEM_LOCAL = "local"


class Usuario(Base):
    __tablename__ = "usuarios"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    matricula: Mapped[str] = mapped_column(String(50), nullable=False, unique=True)
    nome: Mapped[str] = mapped_column(String(200), nullable=False)
    email: Mapped[Optional[str]] = mapped_column(String(200))
    foto_url: Mapped[Optional[str]] = mapped_column(String(500))
    # Vínculo institucional vindo do SUAP: aluno, docente, tae...
    vinculo: Mapped[Optional[str]] = mapped_column(String(50))
    papel: Mapped[str] = mapped_column(
        String(20), nullable=False, default=PAPEL_USUARIO,
        server_default=PAPEL_USUARIO,
    )
    origem: Mapped[str] = mapped_column(
        String(10), nullable=False, default=ORIGEM_SUAP,
        server_default=ORIGEM_SUAP,
    )
    # Somente usuários locais de teste possuem senha armazenada (hash).
    senha_hash: Mapped[Optional[str]] = mapped_column(String(255))
    ativo: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default="1",
    )
    criado_em: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now(),
    )
    ultimo_login: Mapped[Optional[datetime]] = mapped_column(DateTime)


class Predio(Base):
    __tablename__ = "predios"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    nome: Mapped[str] = mapped_column(String(100), nullable=False, unique=True)


class SupervisorSala(Base):
    __tablename__ = "supervisor_salas"
    __table_args__ = (
        UniqueConstraint("usuario_id", "sala_id", name="uq_supervisor_sala"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    usuario_id: Mapped[int] = mapped_column(
        ForeignKey("usuarios.id", ondelete="CASCADE"), nullable=False,
    )
    sala_id: Mapped[int] = mapped_column(
        ForeignKey("salas.id", ondelete="CASCADE"), nullable=False,
    )


class GerentePredio(Base):
    __tablename__ = "gerente_predios"
    __table_args__ = (
        UniqueConstraint("usuario_id", "predio_id", name="uq_gerente_predio"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    usuario_id: Mapped[int] = mapped_column(
        ForeignKey("usuarios.id", ondelete="CASCADE"), nullable=False,
    )
    predio_id: Mapped[int] = mapped_column(
        ForeignKey("predios.id", ondelete="CASCADE"), nullable=False,
    )


class Log(Base):
    __tablename__ = "logs"
    __table_args__ = (
        Index("ix_logs_criado_em", "criado_em"),
        Index("ix_logs_tipo", "tipo"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    # Nulo quando a ação não foi feita por um usuário autenticado.
    usuario_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("usuarios.id", ondelete="SET NULL"),
    )
    tipo: Mapped[str] = mapped_column(String(50), nullable=False)
    descricao: Mapped[str] = mapped_column(Text, nullable=False)
    detalhes: Mapped[Optional[dict]] = mapped_column(JSON)
    criado_em: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now(),
    )

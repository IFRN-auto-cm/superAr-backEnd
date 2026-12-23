from database import Base

from typing import Optional
from sqlalchemy import DECIMAL, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship


class Salas(Base):
    __tablename__ = 'salas'

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    nome: Mapped[str] = mapped_column(String(100), nullable=False)
    predio: Mapped[Optional[str]] = mapped_column(String(100))
    codigo: Mapped[Optional[str]] = mapped_column(String(100))
    cod_dashboard_sala: Mapped[Optional[str]] = mapped_column(
        "codDashboardSala",
        String(100),
    )
    ref_mapa: Mapped[Optional[str]] = mapped_column(String(255))
    predio_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("predios.id", ondelete="SET NULL", name="fk_salas_predio"),
    )

    ar_cadastrados: Mapped[list['ArCadastrados']] = relationship('ArCadastrados', back_populates='salas')
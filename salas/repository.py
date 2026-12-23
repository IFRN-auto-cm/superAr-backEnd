"""Acesso a dados da funcionalidade de salas."""
from sqlalchemy import select, text

from database import SessionLocal
from ar_condicionado.models import ArCadastrados
from modelos_marcas.models import ModelosMarcas
from .models import Salas


def inserir_sala(nome, predio, codigo, cod_dashboard_sala, predio_id=None):
    consulta = text(
        """
        INSERT INTO salas
        (nome, predio, predio_id, codigo, codDashboardSala)
        VALUES (:nome, :predio, :predio_id, :codigo, :cod_dashboard_sala)
        """
    )
    with SessionLocal.begin() as session:
        resultado = session.execute(
            consulta,
            {
                "nome": nome,
                "predio": predio,
                "predio_id": predio_id,
                "codigo": codigo,
                "cod_dashboard_sala": cod_dashboard_sala,
            },
        )
        return resultado.lastrowid


def lista_salas():
    consulta = select(
        Salas.id,
        Salas.nome,
        Salas.codigo,
        Salas.predio,
        Salas.cod_dashboard_sala.label("codDashboardSala"),
    ).order_by(Salas.codigo, Salas.nome)
    with SessionLocal() as session:
        return [
            dict(row) for row in session.execute(consulta).mappings().all()
        ]


def lista_salas_dashboard():
    consulta = select(
        Salas.id,
        Salas.nome,
        Salas.codigo,
        Salas.predio,
        Salas.cod_dashboard_sala.label("codDashboardSala"),
        ArCadastrados.id.label("ar_id"),
        ArCadastrados.nome.label("nome_ar"),
        ArCadastrados.temperatura_referencia,
        ArCadastrados.atuador,
        ModelosMarcas.marca,
        ModelosMarcas.modelo,
    ).outerjoin(
        ArCadastrados,
        ArCadastrados.sala == Salas.id,
    ).outerjoin(
        ModelosMarcas,
        ArCadastrados.modelo_marca == ModelosMarcas.id,
    ).order_by(Salas.codigo, Salas.nome, ArCadastrados.nome)
    with SessionLocal() as session:
        salas = {}
        for row in session.execute(consulta).mappings():
            sala = salas.setdefault(
                row["id"],
                {
                    "id": row["id"],
                    "nome": row["nome"],
                    "codigo": row["codigo"],
                    "predio": row["predio"],
                    "codDashboardSala": row["codDashboardSala"],
                    "ar_condicionados": [],
                },
            )
            if row["ar_id"] is not None:
                sala["ar_condicionados"].append(
                    {
                        "id": row["ar_id"],
                        "nome_ar": row["nome_ar"],
                        "temperatura_referencia": row["temperatura_referencia"],
                        "atuador": row["atuador"],
                        "marca": row["marca"],
                        "modelo": row["modelo"],
                    }
                )
        return list(salas.values())


def obter_sala(sala_id=None, codigo=None, cod_dashboard_sala=None):
    consulta_sala = select(
        Salas.id,
        Salas.nome,
        Salas.codigo,
        Salas.predio,
        Salas.cod_dashboard_sala.label("codDashboardSala"),
    )
    if sala_id is not None:
        consulta_sala = consulta_sala.where(Salas.id == sala_id)
    elif codigo is not None:
        consulta_sala = consulta_sala.where(Salas.codigo == codigo)
    else:
        consulta_sala = consulta_sala.where(
            Salas.cod_dashboard_sala == cod_dashboard_sala
        )

    consulta_ares = (
        select(
            ArCadastrados.id,
            ArCadastrados.nome.label("nome_ar"),
            ArCadastrados.temperatura_medida,
            ArCadastrados.temperatura_referencia,
            ArCadastrados.status,
            ArCadastrados.atuador,
            ModelosMarcas.marca,
            ModelosMarcas.modelo,
        )
        .outerjoin(
            ModelosMarcas,
            ArCadastrados.modelo_marca == ModelosMarcas.id,
        )
        .order_by(ArCadastrados.nome)
    )

    with SessionLocal() as session:
        sala = session.execute(consulta_sala).mappings().first()
        if sala is None:
            return None

        dados_sala = dict(sala)
        consulta_ares = consulta_ares.where(
            ArCadastrados.sala == dados_sala["id"]
        )
        dados_sala["ar_condicionados"] = [
            dict(row)
            for row in session.execute(consulta_ares).mappings().all()
        ]
        return dados_sala

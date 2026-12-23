"""Acesso a dados de usuários, prédios, vínculos e logs."""
from datetime import datetime

from sqlalchemy import delete, func, or_, select, update

from database import SessionLocal
from salas.models import Salas

from .models import GerentePredio, Log, Predio, SupervisorSala, Usuario

COLUNAS_USUARIO = (
    Usuario.id,
    Usuario.matricula,
    Usuario.nome,
    Usuario.email,
    Usuario.foto_url,
    Usuario.vinculo,
    Usuario.papel,
    Usuario.origem,
    Usuario.ativo,
    Usuario.criado_em,
    Usuario.ultimo_login,
)


# ============================================================
# Usuários
# ============================================================

def buscar_usuario_por_id(usuario_id):
    consulta = select(*COLUNAS_USUARIO).where(Usuario.id == usuario_id)
    with SessionLocal() as session:
        linha = session.execute(consulta).mappings().first()
        return dict(linha) if linha else None


def buscar_usuario_por_matricula(matricula, incluir_senha=False):
    colunas = COLUNAS_USUARIO + ((Usuario.senha_hash,) if incluir_senha else ())
    consulta = select(*colunas).where(Usuario.matricula == matricula)
    with SessionLocal() as session:
        linha = session.execute(consulta).mappings().first()
        return dict(linha) if linha else None


def matriculas_cadastradas(matriculas):
    if not matriculas:
        return set()
    with SessionLocal() as session:
        return set(session.execute(
            select(Usuario.matricula).where(Usuario.matricula.in_(matriculas))
        ).scalars())


def listar_usuarios(busca=None, papel=None, vinculo=None):
    consulta = select(*COLUNAS_USUARIO).order_by(Usuario.nome)
    if busca:
        termo = f"%{busca}%"
        consulta = consulta.where(
            or_(Usuario.nome.like(termo), Usuario.matricula.like(termo))
        )
    if papel:
        consulta = consulta.where(Usuario.papel == papel)
    if vinculo:
        consulta = consulta.where(Usuario.vinculo == vinculo)
    with SessionLocal() as session:
        return [dict(linha) for linha in session.execute(consulta).mappings()]


def inserir_usuario(matricula, nome, papel, origem, email=None, foto_url=None,
                    vinculo=None, senha_hash=None):
    with SessionLocal.begin() as session:
        usuario = Usuario(
            matricula=matricula,
            nome=nome,
            papel=papel,
            origem=origem,
            email=email,
            foto_url=foto_url,
            vinculo=vinculo,
            senha_hash=senha_hash,
            ativo=True,
        )
        session.add(usuario)
        session.flush()
        return usuario.id


def atualizar_usuario(usuario_id, **valores):
    if not valores:
        return 0
    with SessionLocal.begin() as session:
        resultado = session.execute(
            update(Usuario).where(Usuario.id == usuario_id).values(**valores)
        )
        return resultado.rowcount


def registrar_login(usuario_id):
    return atualizar_usuario(usuario_id, ultimo_login=datetime.now())


# ============================================================
# Prédios e salas
# ============================================================

def listar_predios():
    consulta = select(Predio.id, Predio.nome).order_by(Predio.nome)
    with SessionLocal() as session:
        return [dict(linha) for linha in session.execute(consulta).mappings()]


def buscar_predio_id_por_nome(nome):
    with SessionLocal() as session:
        return session.execute(
            select(Predio.id).where(Predio.nome == nome)
        ).scalar()


def obter_ou_criar_predio(nome):
    with SessionLocal.begin() as session:
        predio_id = session.execute(
            select(Predio.id).where(Predio.nome == nome)
        ).scalar()
        if predio_id is not None:
            return predio_id
        predio = Predio(nome=nome)
        session.add(predio)
        session.flush()
        return predio.id


def listar_salas_resumo():
    consulta = (
        select(
            Salas.id,
            Salas.nome,
            Salas.codigo,
            Salas.predio_id,
            Predio.nome.label("predio"),
        )
        .outerjoin(Predio, Predio.id == Salas.predio_id)
        .order_by(Predio.nome, Salas.codigo, Salas.nome)
    )
    with SessionLocal() as session:
        return [dict(linha) for linha in session.execute(consulta).mappings()]


def buscar_predio_da_sala(sala_id):
    with SessionLocal() as session:
        return session.execute(
            select(Salas.predio_id).where(Salas.id == sala_id)
        ).scalar()


# ============================================================
# Vínculos de supervisão (salas) e gerência (prédios)
# ============================================================

def listar_salas_do_supervisor(usuario_id):
    with SessionLocal() as session:
        return list(session.execute(
            select(SupervisorSala.sala_id).where(SupervisorSala.usuario_id == usuario_id)
        ).scalars())


def listar_predios_do_gerente(usuario_id):
    with SessionLocal() as session:
        return list(session.execute(
            select(GerentePredio.predio_id).where(GerentePredio.usuario_id == usuario_id)
        ).scalars())


def listar_salas_dos_predios(predio_ids):
    if not predio_ids:
        return []
    with SessionLocal() as session:
        return list(session.execute(
            select(Salas.id).where(Salas.predio_id.in_(predio_ids))
        ).scalars())


def definir_salas_do_supervisor(usuario_id, sala_ids):
    with SessionLocal.begin() as session:
        session.execute(
            delete(SupervisorSala).where(SupervisorSala.usuario_id == usuario_id)
        )
        session.add_all(
            SupervisorSala(usuario_id=usuario_id, sala_id=sala_id)
            for sala_id in sala_ids
        )


def definir_predios_do_gerente(usuario_id, predio_ids):
    with SessionLocal.begin() as session:
        session.execute(
            delete(GerentePredio).where(GerentePredio.usuario_id == usuario_id)
        )
        session.add_all(
            GerentePredio(usuario_id=usuario_id, predio_id=predio_id)
            for predio_id in predio_ids
        )


def ids_existentes(modelo, ids):
    if not ids:
        return set()
    with SessionLocal() as session:
        return set(session.execute(
            select(modelo.id).where(modelo.id.in_(ids))
        ).scalars())


# ============================================================
# Logs
# ============================================================

def inserir_log(usuario_id, tipo, descricao, detalhes=None):
    with SessionLocal.begin() as session:
        log = Log(
            usuario_id=usuario_id,
            tipo=tipo,
            descricao=descricao,
            detalhes=detalhes,
        )
        session.add(log)
        session.flush()
        return log.id


def listar_logs(busca=None, tipo=None, inicio=None, fim=None, limite=200, deslocamento=0):
    filtros = []
    if busca:
        termo = f"%{busca}%"
        filtros.append(or_(Usuario.nome.like(termo), Usuario.matricula.like(termo)))
    if tipo:
        filtros.append(Log.tipo == tipo)
    if inicio:
        filtros.append(Log.criado_em >= inicio)
    if fim:
        filtros.append(Log.criado_em <= fim)

    consulta = (
        select(
            Log.id,
            Log.tipo,
            Log.descricao,
            Log.detalhes,
            Log.criado_em,
            Usuario.id.label("usuario_id"),
            Usuario.nome.label("usuario_nome"),
            Usuario.matricula.label("usuario_matricula"),
        )
        .outerjoin(Usuario, Usuario.id == Log.usuario_id)
        .where(*filtros)
        .order_by(Log.criado_em.desc(), Log.id.desc())
        .limit(limite)
        .offset(deslocamento)
    )
    total = (
        select(func.count(Log.id))
        .outerjoin(Usuario, Usuario.id == Log.usuario_id)
        .where(*filtros)
    )
    with SessionLocal() as session:
        linhas = [dict(linha) for linha in session.execute(consulta).mappings()]
        return linhas, session.execute(total).scalar()


def listar_tipos_log():
    with SessionLocal() as session:
        return list(session.execute(
            select(Log.tipo).distinct().order_by(Log.tipo)
        ).scalars())

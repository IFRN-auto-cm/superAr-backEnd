"""Fixtures: aplicação Flask com banco SQLite em memória e serviços externos simulados."""
import os
import sys

import pytest
from sqlalchemy import create_engine
from sqlalchemy.pool import StaticPool

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

os.environ.setdefault("JWT_SECRET_KEY", "segredo-de-teste-com-tamanho-suficiente-32b")

import database  # noqa: E402
from administracao import models as admin_models  # noqa: E402,F401
from ar_condicionado.models import ArCadastrados  # noqa: E402,F401
from comandos.models import Comandos  # noqa: E402,F401
from modelos_marcas.models import ModelosMarcas  # noqa: E402,F401
from salas.models import Salas  # noqa: E402,F401


@pytest.fixture
def engine():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    database.Base.metadata.create_all(engine)
    database.SessionLocal.configure(bind=engine)
    yield engine
    database.Base.metadata.drop_all(engine)


class RedisFalso:
    def __init__(self):
        self.dados = {}

    def set(self, chave, valor, ex=None):
        self.dados[chave] = valor

    def get(self, chave):
        return self.dados.get(chave)

    def delete(self, chave):
        self.dados.pop(chave, None)


@pytest.fixture
def redis_falso(monkeypatch):
    import redisAccess
    falso = RedisFalso()
    monkeypatch.setattr(redisAccess, "redis_client", falso)
    return falso


@pytest.fixture
def app(engine, redis_falso, monkeypatch):
    monkeypatch.setenv("AUTH_MODO_DESENVOLVIMENTO", "true")
    monkeypatch.setenv("AUTH_DEV_SUAP_SEM_SENHA", "false")
    monkeypatch.delenv("SUAP_SERVICO_USUARIO", raising=False)
    monkeypatch.delenv("SUAP_SERVICO_SENHA", raising=False)
    import redisAccess
    monkeypatch.setattr(redisAccess, "consultar_estado_dispositivo", lambda _id: None)
    from api import create_app
    app = create_app()
    app.config["TESTING"] = True
    return app


@pytest.fixture
def client(app):
    return app.test_client()


@pytest.fixture
def suap(monkeypatch):
    """Simula o SUAP: credenciais válidas são senha == 'senha-suap'."""
    from autenticacao import suap_client

    perfis = {}

    def autenticar(matricula, senha):
        if senha != "senha-suap" or matricula not in perfis:
            raise suap_client.SuapCredenciaisInvalidasError("Matrícula ou senha inválidas")
        return {"access": f"token-{matricula}", "refresh": f"refresh-{matricula}"}

    def obter_meus_dados(token, _matricula):
        return perfis[token.removeprefix("token-")]

    monkeypatch.setattr(suap_client, "autenticar", autenticar)
    monkeypatch.setattr(suap_client, "obter_meus_dados", obter_meus_dados)
    return perfis


def criar_usuario(matricula, papel, origem="local", senha="senha-teste"):
    from autenticacao import service
    from administracao import repository
    if origem == "local":
        return service.criar_usuario_local(matricula, f"Usuário {matricula}", senha, papel)
    return repository.inserir_usuario(
        matricula=matricula, nome=f"Usuário {matricula}", papel=papel, origem=origem,
    )


def login(client, matricula, senha="senha-teste"):
    resposta = client.post("/auth/login", json={"matricula": matricula, "senha": senha})
    assert resposta.status_code == 200, resposta.get_json()
    return {"Authorization": f"Bearer {resposta.get_json()['token']}"}

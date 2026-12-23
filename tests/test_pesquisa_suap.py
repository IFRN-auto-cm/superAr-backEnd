"""Pesquisa de pessoas no SUAP pelo administrador e cadastro a partir dela."""
import pytest

from administracao import repository
from autenticacao import suap_client, suap_sessao
from tests.conftest import criar_usuario, login

SERVIDOR = {
    "matricula": "1234567", "nome": "Maria da Silva", "email": None,
    "foto_url": "https://suap.ifrn.edu.br/media/m.jpg", "vinculo": "docente",
    "campus": "CM", "descricao": "Professor EBTT",
}
ALUNO = {
    "matricula": "20231014040001", "nome": "João", "email": "joao@escolar",
    "foto_url": None, "vinculo": "aluno", "campus": "CM", "descricao": "Informática",
}


@pytest.fixture
def admin_suap(client, suap, engine):
    """Administrador que entrou pelo SUAP (tokens guardados)."""
    criar_usuario("777", "administrador", origem="suap")
    suap["777"] = {"matricula": "777", "nome": "Admin", "email": None,
                   "foto_url": None, "vinculo": "tae"}
    return login(client, "777", senha="senha-suap")


@pytest.fixture
def pesquisa(monkeypatch):
    chamadas = []

    def servidores(token, nome=None, matricula=None):
        chamadas.append(("servidores", token, nome, matricula))
        return [SERVIDOR]

    def aluno(token, matricula):
        chamadas.append(("aluno", token, None, matricula))
        return [ALUNO]

    monkeypatch.setattr(suap_client, "pesquisar_servidores", servidores)
    monkeypatch.setattr(suap_client, "pesquisar_aluno", aluno)
    return chamadas


def test_login_suap_de_administrador_guarda_tokens_cifrados(admin_suap, redis_falso):
    usuario_id = repository.buscar_usuario_por_matricula("777")["id"]
    assert suap_sessao.obter(usuario_id) == {"access": "token-777", "refresh": "refresh-777"}
    bruto = redis_falso.get(f"{suap_sessao.PREFIXO}{usuario_id}")
    assert "token-777" not in bruto


def test_login_suap_de_usuario_comum_nao_guarda_tokens(client, suap, redis_falso):
    suap["888"] = {"matricula": "888", "nome": "X", "email": None,
                   "foto_url": None, "vinculo": "aluno"}
    login(client, "888", senha="senha-suap")
    assert redis_falso.dados == {}


def test_pesquisa_por_nome_consulta_servidores(client, admin_suap, pesquisa):
    resposta = client.get("/admin/suap/pessoas?termo=maria", headers=admin_suap)
    corpo = resposta.get_json()
    assert resposta.status_code == 200
    assert [p["matricula"] for p in corpo["dados"]] == ["1234567"]
    assert corpo["avisos"] == ["Alunos só podem ser pesquisados pela matrícula."]
    assert pesquisa == [("servidores", "token-777", "maria", None)]


def test_pesquisa_por_matricula_consulta_servidores_e_alunos(client, admin_suap, pesquisa):
    criar_usuario("20231014040001", "usuario", origem="suap")
    corpo = client.get("/admin/suap/pessoas?termo=20231014040001",
                       headers=admin_suap).get_json()
    por_matricula = {p["matricula"]: p for p in corpo["dados"]}
    assert por_matricula["20231014040001"]["ja_cadastrado"] is True
    assert por_matricula["1234567"]["ja_cadastrado"] is False
    assert {c[0] for c in pesquisa} == {"servidores", "aluno"}


def test_termo_curto(client, admin_suap, pesquisa):
    assert client.get("/admin/suap/pessoas?termo=ab", headers=admin_suap).status_code == 400


def test_somente_administrador_pesquisa(client, engine, pesquisa):
    criar_usuario("g", "gerente")
    assert client.get("/admin/suap/pessoas?termo=maria",
                      headers=login(client, "g")).status_code == 403


def test_admin_local_sem_conta_de_servico_recebe_orientacao(client, engine, pesquisa):
    criar_usuario("admin", "administrador")
    resposta = client.get("/admin/suap/pessoas?termo=maria", headers=login(client, "admin"))
    assert resposta.status_code == 409
    assert "SUAP" in resposta.get_json()["mensagem"]


def test_admin_local_usa_conta_de_servico(client, engine, pesquisa, suap, monkeypatch):
    monkeypatch.setenv("SUAP_SERVICO_USUARIO", "servico")
    monkeypatch.setenv("SUAP_SERVICO_SENHA", "senha-suap")
    suap["servico"] = {}
    criar_usuario("admin", "administrador")
    resposta = client.get("/admin/suap/pessoas?termo=maria", headers=login(client, "admin"))
    assert resposta.status_code == 200
    assert pesquisa[0][1] == "token-servico"


def test_token_expirado_e_renovado(client, admin_suap, monkeypatch):
    tokens_usados = []

    def servidores(token, nome=None, matricula=None):
        tokens_usados.append(token)
        if token == "token-777":
            raise suap_client.SuapTokenExpiradoError("expirado")
        return [SERVIDOR]

    monkeypatch.setattr(suap_client, "pesquisar_servidores", servidores)
    monkeypatch.setattr(suap_client, "renovar",
                        lambda refresh: {"access": "novo", "refresh": refresh})
    resposta = client.get("/admin/suap/pessoas?termo=maria", headers=admin_suap)
    assert resposta.status_code == 200
    assert tokens_usados == ["token-777", "novo"]


def test_refresh_expirado_pede_novo_login(client, admin_suap, monkeypatch):
    def expirado(*_args, **_kwargs):
        raise suap_client.SuapTokenExpiradoError("expirado")

    monkeypatch.setattr(suap_client, "pesquisar_servidores", expirado)
    monkeypatch.setattr(suap_client, "renovar", expirado)
    resposta = client.get("/admin/suap/pessoas?termo=maria", headers=admin_suap)
    assert resposta.status_code == 409


def test_sem_permissao_no_suap(client, admin_suap, monkeypatch):
    def negado(*_args, **_kwargs):
        raise suap_client.SuapSemPermissaoError("negado")

    monkeypatch.setattr(suap_client, "pesquisar_servidores", negado)
    assert client.get("/admin/suap/pessoas?termo=maria",
                      headers=admin_suap).status_code == 403


def test_cadastrar_pessoa_encontrada_no_suap(client, admin_suap):
    resposta = client.post("/admin/usuarios", headers=admin_suap, json={
        **{k: SERVIDOR[k] for k in ("matricula", "nome", "vinculo", "foto_url")},
        "email": "maria@ifrn.edu.br", "papel": "supervisor", "via_suap": True,
    })
    assert resposta.status_code == 201
    usuario = repository.buscar_usuario_por_matricula("1234567")
    assert usuario["foto_url"] == SERVIDOR["foto_url"]
    assert usuario["email"] == "maria@ifrn.edu.br"
    assert usuario["papel"] == "supervisor"
    logs, _ = repository.listar_logs(tipo="usuario_criado")
    assert "pesquisa no SUAP" in logs[0]["descricao"]


def test_foto_precisa_ser_https(client, admin_suap):
    resposta = client.post("/admin/usuarios", headers=admin_suap, json={
        "matricula": "1", "nome": "X", "foto_url": "javascript:alert(1)",
    })
    assert resposta.status_code == 400

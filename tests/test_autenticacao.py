from administracao import repository
from tests.conftest import criar_usuario, login


def test_primeiro_login_suap_cadastra_usuario_comum(client, suap, engine):
    suap["20231234"] = {
        "matricula": "20231234", "nome": "Ana", "email": "ana@exemplo.org",
        "foto_url": None, "vinculo": "aluno",
    }
    resposta = client.post("/auth/login", json={"matricula": "20231234", "senha": "senha-suap"})
    assert resposta.status_code == 200
    corpo = resposta.get_json()
    assert corpo["usuario"]["papel"] == "usuario"
    assert corpo["usuario"]["vinculo"] == "aluno"

    usuario = repository.buscar_usuario_por_matricula("20231234")
    assert usuario["origem"] == "suap"
    logs, _ = repository.listar_logs()
    assert {log["tipo"] for log in logs} == {"usuario_criado", "login"}


def test_login_suap_preserva_papel_atribuido(client, suap, engine):
    usuario_id = criar_usuario("999", "gerente", origem="suap")
    suap["999"] = {"matricula": "999", "nome": "Novo Nome", "email": None,
                   "foto_url": None, "vinculo": "docente"}
    resposta = client.post("/auth/login", json={"matricula": "999", "senha": "senha-suap"})
    assert resposta.get_json()["usuario"]["papel"] == "gerente"
    assert repository.buscar_usuario_por_id(usuario_id)["nome"] == "Novo Nome"


def test_senha_suap_invalida(client, suap, engine):
    suap["1"] = {"matricula": "1", "nome": "X", "email": None, "foto_url": None, "vinculo": None}
    resposta = client.post("/auth/login", json={"matricula": "1", "senha": "errada"})
    assert resposta.status_code == 401


def test_usuario_local_so_em_desenvolvimento(client, engine, monkeypatch):
    criar_usuario("admin", "administrador")
    assert client.post("/auth/login", json={"matricula": "admin", "senha": "x"}).status_code == 401
    login(client, "admin")

    monkeypatch.setenv("AUTH_MODO_DESENVOLVIMENTO", "false")
    resposta = client.post("/auth/login", json={"matricula": "admin", "senha": "senha-teste"})
    assert resposta.status_code == 401


def test_login_suap_sem_senha_quando_configurado(client, engine, monkeypatch):
    criar_usuario("555", "supervisor", origem="suap")
    assert client.post("/auth/login", json={"matricula": "555"}).status_code == 401

    monkeypatch.setenv("AUTH_DEV_SUAP_SEM_SENHA", "true")
    resposta = client.post("/auth/login", json={"matricula": "555"})
    assert resposta.status_code == 200
    assert resposta.get_json()["usuario"]["papel"] == "supervisor"


def test_usuario_desativado_nao_entra(client, engine):
    usuario_id = criar_usuario("inativo", "administrador")
    repository.atualizar_usuario(usuario_id, ativo=False)
    resposta = client.post("/auth/login", json={"matricula": "inativo", "senha": "senha-teste"})
    assert resposta.status_code == 403


def test_me_exige_token(client, engine):
    assert client.get("/auth/me").status_code == 401
    criar_usuario("admin", "administrador")
    cabecalho = login(client, "admin")
    corpo = client.get("/auth/me", headers=cabecalho).get_json()
    assert corpo["usuario"]["acesso_total"] is True

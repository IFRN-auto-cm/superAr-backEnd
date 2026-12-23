import pytest

from administracao import repository
from tests.conftest import criar_usuario, login


@pytest.fixture
def admin(client, engine):
    criar_usuario("admin", "administrador")
    return login(client, "admin")


def test_somente_administrador_acessa(client, engine):
    criar_usuario("g", "gerente")
    cabecalho = login(client, "g")
    assert client.get("/admin/usuarios", headers=cabecalho).status_code == 403
    assert client.get("/admin/logs", headers=cabecalho).status_code == 403


def test_criar_e_filtrar_usuarios(client, admin):
    resposta = client.post("/admin/usuarios", headers=admin, json={
        "matricula": "2024", "nome": "Beatriz", "papel": "supervisor", "vinculo": "docente",
    })
    assert resposta.status_code == 201
    duplicado = client.post("/admin/usuarios", headers=admin,
                            json={"matricula": "2024", "nome": "B"})
    assert duplicado.status_code == 409

    dados = client.get("/admin/usuarios?busca=Beat", headers=admin).get_json()["dados"]
    assert [u["matricula"] for u in dados] == ["2024"]
    dados = client.get("/admin/usuarios?papel=administrador", headers=admin).get_json()["dados"]
    assert [u["matricula"] for u in dados] == ["admin"]
    dados = client.get("/admin/usuarios?vinculo=docente", headers=admin).get_json()["dados"]
    assert [u["matricula"] for u in dados] == ["2024"]


def test_alterar_papel_gera_log(client, admin):
    alvo = criar_usuario("x", "usuario", origem="suap")
    resposta = client.put(f"/admin/usuarios/{alvo}", headers=admin, json={"papel": "gerente"})
    assert resposta.status_code == 200
    assert repository.buscar_usuario_por_id(alvo)["papel"] == "gerente"

    logs = client.get("/admin/logs?tipo=papel_alterado", headers=admin).get_json()
    assert logs["total"] == 1
    assert logs["dados"][0]["usuario_matricula"] == "admin"


def test_administrador_nao_altera_o_proprio_papel(client, admin):
    proprio = repository.buscar_usuario_por_matricula("admin")["id"]
    resposta = client.put(f"/admin/usuarios/{proprio}", headers=admin,
                          json={"papel": "usuario"})
    assert resposta.status_code == 409


def test_vincular_salas_e_predios(client, admin):
    predio = repository.obter_ou_criar_predio("Anexo")
    alvo = criar_usuario("s", "supervisor", origem="suap")
    assert client.put(f"/admin/usuarios/{alvo}/salas", headers=admin,
                      json={"sala_ids": [99]}).status_code == 400
    assert client.put(f"/admin/usuarios/{alvo}/predios", headers=admin,
                      json={"predio_ids": [predio]}).status_code == 200
    assert repository.listar_predios_do_gerente(alvo) == [predio]


def test_papel_alterado_vale_imediatamente(client, admin):
    """O papel vem do banco a cada requisição, não do token."""
    alvo = criar_usuario("y", "administrador")
    cabecalho = login(client, "y")
    assert client.get("/admin/usuarios", headers=cabecalho).status_code == 200
    client.put(f"/admin/usuarios/{alvo}", headers=admin, json={"papel": "usuario"})
    assert client.get("/admin/usuarios", headers=cabecalho).status_code == 403


def test_filtro_de_logs_por_periodo_invalido(client, admin):
    assert client.get("/admin/logs?inicio=ontem", headers=admin).status_code == 400
    assert client.get("/admin/logs?inicio=2020-01-01T00:00", headers=admin).status_code == 200

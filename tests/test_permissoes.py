import pytest

from administracao import repository
from database import SessionLocal
from ar_condicionado.models import ArCadastrados
from modelos_marcas.models import ModelosMarcas
from salas.models import Salas
from tests.conftest import criar_usuario, login


@pytest.fixture
def campus(engine):
    """Dois prédios, uma sala em cada, um ar-condicionado por sala."""
    principal = repository.obter_ou_criar_predio("Principal")
    anexo = repository.obter_ou_criar_predio("Anexo")
    with SessionLocal.begin() as session:
        session.add(ModelosMarcas(id=1, marca="M", modelo="X"))
        session.add(Salas(id=1, nome="Sala 1", codigo="101", predio="Principal",
                          predio_id=principal))
        session.add(Salas(id=2, nome="Sala 2", codigo="A1", predio="Anexo",
                          predio_id=anexo))
        session.flush()
        session.add(ArCadastrados(id=10, modelo_marca=1, sala=1, nome="Ar 1", atuador="a1"))
        session.add(ArCadastrados(id=20, modelo_marca=1, sala=2, nome="Ar 2", atuador="a2"))
    return {"principal": principal, "anexo": anexo}


@pytest.fixture
def comando_mock(monkeypatch):
    from ar_condicionado import service
    chamadas = []

    def enviar(ar_id, comando, _temperatura_referencia=None):
        chamadas.append((ar_id, comando))
        return {"status": "ok"}

    monkeypatch.setattr(service, "enviar_comando_ar", enviar)
    return chamadas


def test_endpoints_exigem_login(client, campus):
    assert client.get("/salas").status_code == 401
    assert client.post("/ar-cadastrados/10/enviar-comando", json={}).status_code == 401


def test_usuario_comum_ve_dashboard_sem_equipamentos(client, campus, comando_mock):
    criar_usuario("u", "usuario")
    cabecalho = login(client, "u")
    salas = client.get("/salas", headers=cabecalho).get_json()["dados"]
    assert len(salas) == 2
    assert all(sala["condicionadoresAr"] == [] for sala in salas)
    assert all(sala["pode_controlar"] is False for sala in salas)
    resposta = client.post("/ar-cadastrados/10/enviar-comando",
                           json={"comando_nome": "desligar"}, headers=cabecalho)
    assert resposta.status_code == 403
    assert comando_mock == []


def test_supervisor_controla_apenas_suas_salas(client, campus, comando_mock):
    supervisor = criar_usuario("s", "supervisor")
    repository.definir_salas_do_supervisor(supervisor, [1])
    cabecalho = login(client, "s")

    salas = {s["id"]: s for s in client.get("/salas", headers=cabecalho).get_json()["dados"]}
    assert len(salas[1]["condicionadoresAr"]) == 1
    assert salas[2]["condicionadoresAr"] == []

    ok = client.post("/ar-cadastrados/10/enviar-comando",
                     json={"comando_nome": "desligar"}, headers=cabecalho)
    assert ok.status_code == 200
    negado = client.post("/ar-cadastrados/20/enviar-comando",
                         json={"comando_nome": "desligar"}, headers=cabecalho)
    assert negado.status_code == 403
    assert comando_mock == [(10, "desligar")]

    logs, _ = repository.listar_logs(tipo="comando_enviado")
    assert len(logs) == 1 and logs[0]["usuario_id"] == supervisor


def test_gerente_controla_salas_do_predio(client, campus, comando_mock):
    gerente = criar_usuario("g", "gerente")
    repository.definir_predios_do_gerente(gerente, [campus["anexo"]])
    cabecalho = login(client, "g")
    assert client.post("/ar-cadastrados/20/enviar-comando",
                       json={"comando_nome": "desligar"}, headers=cabecalho).status_code == 200
    assert client.post("/ar-cadastrados/10/enviar-comando",
                       json={"comando_nome": "desligar"}, headers=cabecalho).status_code == 403
    ares = client.get("/ar-cadastrados", headers=cabecalho).get_json()["dados"]
    assert [ar["id"] for ar in ares] == [20]


def test_cadastros_restritos_ao_administrador(client, campus):
    criar_usuario("g", "gerente")
    criar_usuario("admin", "administrador")
    gerente = login(client, "g")
    admin = login(client, "admin")

    assert client.post("/comandos", json={"nome": "ligar 22"}, headers=gerente).status_code == 403
    assert client.post("/comandos", json={"nome": "ligar 22"}, headers=admin).status_code == 200
    novo_ar = {"marcaModeloId": 1, "sala": 1, "nome": "Ar 3"}
    assert client.post("/ar-cadastrados", json=novo_ar, headers=gerente).status_code == 403
    assert client.post("/ar-cadastrados", json=novo_ar, headers=admin).status_code == 200
    # Gerente pode cadastrar sinais de comandos (marcas/modelos).
    assert client.post("/modelos-marcas", json={"marca": "A", "modelo": "B"},
                       headers=gerente).status_code == 200


def test_gerente_nao_cria_sala_em_predio_alheio(client, campus):
    gerente = criar_usuario("g", "gerente")
    repository.definir_predios_do_gerente(gerente, [campus["anexo"]])
    cabecalho = login(client, "g")
    negado = client.post("/salas", json={"nome": "S", "predio": "Principal"}, headers=cabecalho)
    assert negado.status_code == 403
    novo = client.post("/salas", json={"nome": "S", "predio": "Novo"}, headers=cabecalho)
    assert novo.status_code == 403
    assert repository.buscar_predio_id_por_nome("Novo") is None
    ok = client.post("/salas", json={"nome": "S", "predio": "Anexo"}, headers=cabecalho)
    assert ok.status_code == 200

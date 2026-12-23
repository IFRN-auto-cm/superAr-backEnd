"""Atualização em tempo real via Socket.IO respeitando as permissões."""
import pytest

import redisAccess
from administracao import repository
from ar_condicionado.models import ArCadastrados
from database import SessionLocal
from modelos_marcas.models import ModelosMarcas
from mySocketio import NAMESPACE, socketio
from salas.models import Salas
from tests.conftest import criar_usuario, login


@pytest.fixture
def estado_redis(monkeypatch):
    """Substitui o Redis por um dicionário {ar_id: estado}."""
    estados = {}

    def atualizar_estado(ar_id, sala_id, dados):
        estados[ar_id] = {
            "ar_cadastrado_id": ar_id,
            "sala_id": sala_id,
            "temperatura_medida": dados["sensors"]["tempe"],
            "temperatura_setpoint": dados["state"]["refer"],
            "power": dados["state"]["power"],
            "online": True,
        }

    def atualizar_online(ar_id, _sala_id, _device_id, online):
        estados.setdefault(ar_id, {"power": None})["online"] = bool(online)

    monkeypatch.setattr(redisAccess, "atualizar_estado_dispositivo", atualizar_estado)
    monkeypatch.setattr(redisAccess, "atualizar_online_offline", atualizar_online)
    monkeypatch.setattr(redisAccess, "consultar_estado_dispositivo", lambda i: estados.get(i))
    return estados


@pytest.fixture
def campus(engine):
    principal = repository.obter_ou_criar_predio("Principal")
    anexo = repository.obter_ou_criar_predio("Anexo")
    with SessionLocal.begin() as session:
        session.add(ModelosMarcas(id=1, marca="M", modelo="X"))
        session.add(Salas(id=1, nome="Sala 1", codigo="101", predio_id=principal,
                          cod_dashboard_sala="sala01"))
        session.add(Salas(id=2, nome="Sala 2", codigo="A1", predio_id=anexo,
                          cod_dashboard_sala="sala02"))
        session.flush()
        session.add(ArCadastrados(id=10, modelo_marca=1, sala=1, nome="Ar 1",
                                  atuador="esp-10", temperatura_referencia=23))
        session.add(ArCadastrados(id=20, modelo_marca=1, sala=2, nome="Ar 2",
                                  atuador="esp-20", temperatura_referencia=23))
    return {"principal": principal, "anexo": anexo}


def conectar(app, client, matricula):
    token = login(client, matricula)["Authorization"].removeprefix("Bearer ")
    cliente = socketio.test_client(app, namespace=NAMESPACE, auth={"token": token})
    assert cliente.is_connected(NAMESPACE)
    cliente.get_received(NAMESPACE)
    return cliente


def eventos(cliente, nome):
    return [m["args"][0] for m in cliente.get_received(NAMESPACE) if m["name"] == nome]


def status_mqtt(client, atuador, power=True, temperatura=24.5):
    resposta = client.post("/internal/mqtt/status", json={
        "device": {"id": atuador},
        "state": {"power": power, "refer": 22, "modo": "cool", "fanSp": "auto"},
        "sensors": {"tempe": temperatura},
    })
    assert resposta.status_code == 201


def test_conexao_sem_token_e_recusada(app):
    assert not socketio.test_client(app, namespace=NAMESPACE).is_connected(NAMESPACE)
    cliente = socketio.test_client(app, namespace=NAMESPACE, auth={"token": "invalido"})
    assert not cliente.is_connected(NAMESPACE)


def test_status_chega_so_a_quem_alcanca_a_sala(app, client, campus, estado_redis):
    for matricula, papel in [("admin", "administrador"), ("sup1", "supervisor"),
                             ("sup2", "supervisor"), ("u", "usuario")]:
        criar_usuario(matricula, papel)
    repository.definir_salas_do_supervisor(
        repository.buscar_usuario_por_matricula("sup1")["id"], [1])
    repository.definir_salas_do_supervisor(
        repository.buscar_usuario_por_matricula("sup2")["id"], [2])
    admin, sup1, sup2, usuario = (conectar(app, client, m)
                                   for m in ("admin", "sup1", "sup2", "u"))

    status_mqtt(client, "esp-10", power=True, temperatura=24.5)

    recebidos = {nome: cli.get_received(NAMESPACE)
                 for nome, cli in (("admin", admin), ("sup1", sup1),
                                   ("sup2", sup2), ("u", usuario))}

    def por_evento(nome, evento):
        return [m["args"][0] for m in recebidos[nome] if m["name"] == evento]

    ar_admin = por_evento("admin", "ar_atualizado")
    assert len(ar_admin) == 1
    assert ar_admin[0]["id"] == 10 and ar_admin[0]["sala_id"] == 1
    assert ar_admin[0]["status"] == "online" and ar_admin[0]["estado"] == "ligado"
    assert ar_admin[0]["temperatura_medida"] == 24.5
    assert ar_admin[0]["codDashboardSala"] == "sala01"
    assert ar_admin[0]["origem"] == "status"

    assert len(por_evento("sup1", "ar_atualizado")) == 1
    assert por_evento("sup2", "ar_atualizado") == []
    assert por_evento("u", "ar_atualizado") == []
    # O payload MQTT bruto não é mais difundido para todos.
    assert por_evento("u", "status_ar_atualizado") == []

    # A temperatura agregada da sala vai para todos os autenticados.
    for nome in ("admin", "sup1", "sup2", "u"):
        assert por_evento(nome, "sala_atualizada") == [
            {"sala_id": 1, "codDashboardSala": "sala01", "temperatura": 24.5}
        ]


def test_gerente_recebe_salas_do_predio(app, client, campus, estado_redis):
    gerente = criar_usuario("g", "gerente")
    repository.definir_predios_do_gerente(gerente, [campus["anexo"]])
    cliente = conectar(app, client, "g")
    status_mqtt(client, "esp-10")
    assert eventos(cliente, "ar_atualizado") == []
    status_mqtt(client, "esp-20")
    assert [ar["id"] for ar in eventos(cliente, "ar_atualizado")] == [20]


def test_availability_atualiza_estado_online_offline(app, client, campus, estado_redis):
    criar_usuario("admin", "administrador")
    cliente = conectar(app, client, "admin")
    status_mqtt(client, "esp-10")
    cliente.get_received(NAMESPACE)

    resposta = client.post("/internal/mqtt/availability",
                           json={"atuador": "esp-10", "online": False})
    assert resposta.status_code == 200
    ar = eventos(cliente, "ar_atualizado")[0]
    assert ar["status"] == "offline" and ar["origem"] == "availability"

    client.post("/internal/mqtt/availability", json={"atuador": "esp-10", "online": True})
    assert eventos(cliente, "ar_atualizado")[0]["status"] == "online"


def test_inscricao_manual_respeita_permissao(app, client, campus, estado_redis):
    criar_usuario("u", "usuario")
    cliente = conectar(app, client, "u")
    cliente.emit("inscrever_sala", {"soketIO_sala_id": 1}, namespace=NAMESPACE)
    assert eventos(cliente, "erro_inscricao")
    status_mqtt(client, "esp-10")
    assert eventos(cliente, "ar_atualizado") == []


def test_banco_nao_e_alterado(app, client, campus, estado_redis):
    from sqlalchemy import select

    def cadastro():
        with SessionLocal() as session:
            return session.execute(select(
                ArCadastrados.id, ArCadastrados.temperatura_medida,
                ArCadastrados.temperatura_referencia, ArCadastrados.status,
            ).order_by(ArCadastrados.id)).all()

    antes = cadastro()
    status_mqtt(client, "esp-10", temperatura=30)
    client.post("/internal/mqtt/availability", json={"atuador": "esp-10", "online": False})
    assert cadastro() == antes


def test_lista_de_ares_informa_online(app, client, campus, estado_redis):
    criar_usuario("admin", "administrador")
    status_mqtt(client, "esp-10")
    ares = client.get("/ar-cadastrados", headers=login(client, "admin")).get_json()["dados"]
    por_id = {ar["id"]: ar for ar in ares}
    assert por_id[10]["online"] is True and por_id[10]["status"] == "ligado"
    assert por_id[20]["online"] is False

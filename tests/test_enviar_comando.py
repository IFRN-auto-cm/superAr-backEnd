"""Envio de comando: publica no MQTT e grava o setpoint no banco."""
import pytest

import mqtt_service_client
from ar_condicionado.models import ArCadastrados
from comandos.models import Comandos
from database import SessionLocal
from modelos_marcas.models import ModelosMarcas, ModelosMarcasComando
from salas.models import Salas
from tests.conftest import criar_usuario, login


@pytest.fixture
def cabecalho(client):
    with SessionLocal.begin() as session:
        session.add(ModelosMarcas(id=1, marca="M", modelo="X"))
        session.add(Salas(id=1, nome="Sala 1", codigo="101"))
        session.add(Comandos(id=1, nome="desligar"))
        session.add(Comandos(id=2, nome="ligar 20"))
        session.flush()
        for comando in (1, 2):
            session.add(ModelosMarcasComando(
                modelo_marcas=1, comando=comando, comando_valor="[1, 2]"))
        for ar_id in (10, 11):
            session.add(ArCadastrados(id=ar_id, modelo_marca=1, sala=1, nome="Ar",
                                      atuador=f"esp-{ar_id}", temperatura_referencia=25))
    criar_usuario("admin", "administrador")
    return login(client, "admin")


@pytest.fixture
def publicados(monkeypatch):
    chamadas = []
    monkeypatch.setattr(mqtt_service_client, "publicar_comando_ar",
                        lambda atuador, payload: chamadas.append((atuador, payload)))
    return chamadas


def enviar(client, cabecalho, **corpo):
    return client.post("/ar-cadastrados/10/enviar-comando", json=corpo, headers=cabecalho)


def setpoint(ar_id=10):
    with SessionLocal() as session:
        return float(session.get(ArCadastrados, ar_id).temperatura_referencia)


def test_ligar_grava_setpoint_so_do_aparelho(client, cabecalho, publicados):
    assert enviar(client, cabecalho, comando_nome="ligar 20").status_code == 200
    assert publicados[0][0] == "esp-10" and publicados[0][1]["ref"] == "20"
    assert setpoint() == 20
    assert setpoint(11) == 25
    sala = client.get("/salas", headers=cabecalho).get_json()["dados"][0]
    ajustes = {ar["id"]: ar["temperatura_ajuste"] for ar in sala["condicionadoresAr"]}
    assert ajustes == {10: 20, 11: 25}


def test_desligar_sem_temperatura_mantem_setpoint(client, cabecalho, publicados):
    assert enviar(client, cabecalho, comando_nome="desligar").status_code == 200
    assert setpoint() == 25


def test_desligar_com_temperatura_grava_setpoint(client, cabecalho, publicados):
    resposta = enviar(client, cabecalho, comando_nome="desligar", temperatura_referencia=18)
    assert resposta.status_code == 200
    assert publicados[0][1]["cmdType"] == "desligar"
    assert setpoint() == 18


@pytest.mark.parametrize("valor", ["abc", 15, 31, "nan", True, [20]])
def test_temperatura_invalida_nao_envia_nem_grava(client, cabecalho, publicados, valor):
    resposta = enviar(client, cabecalho, comando_nome="desligar", temperatura_referencia=valor)
    assert resposta.status_code == 400
    assert publicados == []
    assert setpoint() == 25


def test_falha_no_mqtt_nao_altera_setpoint(client, cabecalho, monkeypatch):
    def falhar(atuador, payload):
        raise mqtt_service_client.MQTTServiceError("Serviço MQTT indisponível")

    monkeypatch.setattr(mqtt_service_client, "publicar_comando_ar", falhar)
    assert enviar(client, cabecalho, comando_nome="ligar 20").status_code == 500
    assert setpoint() == 25

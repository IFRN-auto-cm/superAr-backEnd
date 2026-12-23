"""Regras e operações reutilizáveis da funcionalidade de monitoramento."""
import logging

import redisAccess as redis

from mySocketio import (
    emitir_atualizacao_ar,
    emitir_atualizacao_sala,
    emitir_status_all_ar,
)
from salas import service as salas_service

from . import repository

logger = logging.getLogger(__name__)


class DispositivoNaoEncontradoError(Exception):
    """Indica que o atuador recebido não está cadastrado."""


def _buscar_dispositivo(atuador):
    resultado = repository.buscar_dispositivo_por_atuador(atuador)
    if not resultado:
        raise DispositivoNaoEncontradoError("Dispositivo não cadastrado")
    return resultado[0]


def registrar_status_mqtt(dados):
    if not isinstance(dados, dict):
        raise ValueError("Corpo da requisição deve ser um JSON")

    device = dados.get("device")
    if not isinstance(device, dict) or not device.get("id"):
        raise ValueError("O campo atuador é obrigatório")

    sala_condicionador = _buscar_dispositivo(device["id"])
    ar_cadastrado_id = sala_condicionador["ar_cadastrado_id"]
    sala_id = sala_condicionador["sala_id"]

    redis.atualizar_estado_dispositivo(ar_cadastrado_id, sala_id, dados)
    notificar_frontend(ar_cadastrado_id, sala_id, origem="status")

    return sala_condicionador


def registrar_availability(dados):
    if not isinstance(dados, dict):
        raise ValueError("Corpo da requisição deve ser um JSON")

    device_id = dados.get("atuador")
    sala_condicionador = _buscar_dispositivo(device_id)
    ar_id = sala_condicionador["ar_cadastrado_id"]
    sala_id = sala_condicionador["sala_id"]

    redis.atualizar_online_offline(
        ar_id,
        sala_id,
        device_id,
        dados.get("online"),
    )
    notificar_frontend(ar_id, sala_id, origem="availability")

    return sala_condicionador


def montar_atualizacoes(ar_cadastrado_id, sala_id, origem):
    """Monta os eventos de tempo real a partir do estado atual (Redis + cadastro).

    Retorna (dados_do_ar, dados_da_sala); dados_do_ar usa o mesmo formato dos
    itens de condicionadoresAr em GET /salas. Só lê o banco, nunca grava.
    """
    sala = salas_service.obter_sala(sala_id=sala_id)
    if sala is None:
        return None, None
    ar = next(
        (item for item in sala["condicionadoresAr"] if item["id"] == ar_cadastrado_id),
        None,
    )
    dados_sala = {
        "sala_id": sala["id"],
        "codDashboardSala": sala.get("codDashboardSala"),
        "temperatura": sala.get("temperatura"),
    }
    if ar is not None:
        ar = {
            **ar,
            "sala_id": sala["id"],
            "codDashboardSala": sala.get("codDashboardSala"),
            "origem": origem,
        }
    return ar, dados_sala


def notificar_frontend(ar_cadastrado_id, sala_id, origem):
    """Avisa o frontend; uma falha aqui não invalida o registro do MQTT."""
    try:
        dados_ar, dados_sala = montar_atualizacoes(ar_cadastrado_id, sala_id, origem)
        if dados_ar is not None:
            emitir_atualizacao_ar(sala_id, dados_ar)
        if dados_sala is not None:
            emitir_atualizacao_sala(dados_sala)
    except Exception:
        logger.exception("Não foi possível emitir a atualização em tempo real")


def consultar_status_ar(ar_cadastrado_id):
    return redis.consultar_estado_dispositivo(ar_cadastrado_id)


def consultar_status_todos_ars():
    return redis.get_data_all_ars()


def emitir_status_teste():
    dados = {
        "device": {
            "id": "dispositivo-teste",
        },
        "state": {
            "power": True,
        },
        "sensors": {
            "temperature": 23.5,
        },
        "diagnostics": {
            "RSSI": -52,
        },
        "statistics": {
            "tempo_ligado": 120,
        },
        "atuador": "atuador-teste",
        "topico": "teste/socket",
    }

    emitir_status_all_ar(
        ar_cadastrado_id=1,
        sala_id=10,
        socketIO_sala="dashboard",
        dados=dados,
    )

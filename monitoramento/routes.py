from flask import Blueprint, current_app, jsonify, request

from administracao.models import PAPEL_ADMINISTRADOR
from autenticacao.permissoes import (
    pode_acessar_sala,
    requer_login,
    requer_papel,
    salas_permitidas,
    usuario_atual,
)

from . import service


bp = Blueprint("monitoramento", __name__)


@bp.post("/internal/mqtt/status")
def registrar_status_mqtt():
    dados = request.get_json(silent=True)

    try:
        sala_condicionador = service.registrar_status_mqtt(dados)
        return jsonify({
            "mensagem": "Status registrado",
            "resultado": sala_condicionador,
        }), 201
    except ValueError as erro:
        return jsonify({"erro": str(erro)}), 400
    except service.DispositivoNaoEncontradoError as erro:
        return jsonify({"erro": str(erro)}), 404
    except Exception:
        current_app.logger.exception("Erro ao registrar status MQTT")
        return jsonify({"erro": "Não foi possível registrar o status"}), 500


@bp.post("/internal/mqtt/availability")
def registrar_availability():
    dados = request.get_json(silent=True)

    try:
        service.registrar_availability(dados)
        return jsonify({"mensagem": "Status registrado"}), 200
    except ValueError as erro:
        return jsonify({"erro": str(erro)}), 400
    except service.DispositivoNaoEncontradoError as erro:
        return jsonify({"erro": str(erro)}), 404
    except Exception:
        current_app.logger.exception("Erro ao registrar disponibilidade MQTT")
        return jsonify({"erro": "Não foi possível registrar o status"}), 500


@bp.route("/status-ar/<int:ar_cadastrado_id>", methods=["GET"])
@requer_login
def enviar_status_ar(ar_cadastrado_id):
    resposta = service.consultar_status_ar(ar_cadastrado_id)
    if resposta and not pode_acessar_sala(usuario_atual(), resposta.get("sala_id")):
        return jsonify({
            "status": "erro",
            "mensagem": "Sem permissão sobre os equipamentos desta sala",
        }), 403

    return jsonify({
        "status": "ok",
        "resultado": resposta,
    }), 201


@bp.route("/status-all-ar", methods=["GET"])
@requer_login
def enviar_status_all_ar():
    dados = service.consultar_status_todos_ars()
    permitidas = salas_permitidas(usuario_atual())
    if permitidas is not None:
        dados = [
            ar for ar in dados
            if ar and str(ar.get("sala_id")) in {str(s) for s in permitidas}
        ]

    return jsonify({
        "status": "ok",
        "mensagem": "get ars",
        "data": dados,
    })


@bp.get("/teste-socket")
@requer_papel(PAPEL_ADMINISTRADOR)
def teste_socket():
    service.emitir_status_teste()

    return jsonify({
        "status": "ok",
        "mensagem": "Evento emitido",
    })

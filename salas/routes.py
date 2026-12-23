from flask import Blueprint, jsonify, request

from administracao import auditoria
from administracao.models import PAPEL_GERENTE
from autenticacao.permissoes import (
    pode_configurar_predio,
    requer_login,
    requer_papel,
    salas_permitidas,
    usuario_atual,
)

from . import service

bp = Blueprint("salas", __name__)


@bp.route("/salas", methods=["POST"])
@requer_papel(PAPEL_GERENTE)
def inserir_sala():
    usuario = usuario_atual()
    dados = request.get_json(silent=True)
    try:
        novo_id = service.inserir_sala(
            dados,
            pode_configurar_predio=lambda predio_id: pode_configurar_predio(
                usuario, predio_id
            ),
        )
        auditoria.registrar(
            auditoria.LOG_CADASTRO,
            f"Sala {dados.get('nome')} cadastrada",
            {"sala_id": novo_id, "dados": dados},
        )
        return jsonify({"status": "ok", "id": novo_id})
    except PermissionError as erro:
        return jsonify({"status": "erro", "mensagem": str(erro)}), 403
    except ValueError as erro:
        return jsonify({"status": "erro", "mensagem": str(erro)}), 400
    except Exception as erro:
        return jsonify({"status": "erro", "mensagem": str(erro)}), 500


@bp.route("/salas", methods=["GET"])
@requer_login
def api_lista_salas():
    salas = service.lista_salas(salas_permitidas(usuario_atual()))
    status_code = 200 if salas["status"] == "ok" else 500
    return jsonify(salas), status_code


@bp.route("/salas/<int:sala_id>", methods=["GET"])
@requer_login
def api_obter_sala(sala_id):
    return _api_obter_sala(sala_id=sala_id)


@bp.route("/salas/codigo/<string:codigo>", methods=["GET"])
@requer_login
def api_obter_sala_por_codigo(codigo):
    return _api_obter_sala(codigo=codigo)


@bp.route("/salas/dashboard/<string:codigo_dashboard>", methods=["GET"])
@requer_login
def api_obter_sala_por_codigo_dashboard(codigo_dashboard):
    return _api_obter_sala(cod_dashboard_sala=codigo_dashboard)


def _api_obter_sala(**filtros):
    try:
        sala = service.obter_sala(
            salas_permitidas=salas_permitidas(usuario_atual()), **filtros
        )
        if sala is None:
            return jsonify({
                "status": "erro",
                "mensagem": "Sala não encontrada",
            }), 404
        return jsonify({"status": "ok", "dados": sala})
    except Exception as erro:
        return jsonify({"status": "erro", "mensagem": str(erro)}), 500

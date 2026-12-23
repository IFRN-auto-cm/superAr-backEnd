from flask import Blueprint, jsonify, request

from administracao import auditoria
from administracao.models import PAPEL_ADMINISTRADOR, PAPEL_GERENTE
from autenticacao.permissoes import requer_papel

from . import service

bp = Blueprint("comandos", __name__)


@bp.route("/comandos/<int:comando_id>", methods=["DELETE"])
@requer_papel(PAPEL_ADMINISTRADOR)
def deletar_comando(comando_id):
    try:
        linhas_afetadas = service.deletar_comando(comando_id)

        if linhas_afetadas == 0:
            return jsonify({
                "status": "erro",
                "mensagem": "comando não encontrado"
            }), 404

        auditoria.registrar(
            auditoria.LOG_CADASTRO,
            f"Comando {comando_id} excluído",
            {"comando_id": comando_id},
        )
        return jsonify({
            "status": "ok",
            "mensagem": "comando deletado com sucesso"
        })

    except Exception as erro:
        return jsonify({
            "status": "erro",
            "mensagem": str(erro)
        }), 500


@bp.route("/comandos", methods=["POST"])
@requer_papel(PAPEL_ADMINISTRADOR)
def inserir_comando():
    try:
        dados = request.get_json(silent=True)
        novo_id = service.inserir_comando(dados)
        auditoria.registrar(
            auditoria.LOG_CADASTRO,
            f"Comando {dados.get('nome')} cadastrado",
            {"comando_id": novo_id},
        )
        return jsonify({"status": "ok", "id": novo_id})

    except ValueError as erro:
        return jsonify({"status": "erro", "mensagem": str(erro)}), 400
    except Exception as erro:
        return jsonify({"status": "erro", "mensagem": str(erro)}), 500


@bp.route("/comandos", methods=["GET"])
@requer_papel(PAPEL_GERENTE)
def listar_comandos():
    try:
        resultado = service.listar_comandos()

        return jsonify({"status": "ok", "dados": resultado})

    except Exception as erro:
        return jsonify({"status": "erro", "mensagem": str(erro)}), 500

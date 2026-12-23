from flask import Blueprint, jsonify, request

from administracao import auditoria
from administracao.models import PAPEL_GERENTE
from autenticacao.permissoes import requer_papel

from . import service


bp = Blueprint("modelos_marcas", __name__)


@bp.route("/modelos-marcas/<int:marcaModelo_id>", methods=["DELETE"])
@requer_papel(PAPEL_GERENTE)
def deletar_marcaModelo(marcaModelo_id):
    try:
        service.deletar_modelo_marca(marcaModelo_id)
        auditoria.registrar(
            auditoria.LOG_CADASTRO,
            f"Marca/modelo {marcaModelo_id} excluído",
            {"modelo_marca_id": marcaModelo_id},
        )
        return jsonify({
            "status": "ok",
            "mensagem": "comando deletado com sucesso",
        })
    except service.ModeloMarcaNaoEncontradoError as erro:
        return jsonify({
            "status": "erro",
            "mensagem": str(erro),
        }), 404
    except Exception as erro:
        return jsonify({
            "status": "erro",
            "mensagem": str(erro),
        }), 500


@bp.route("/modelos-marcas", methods=["POST"])
@requer_papel(PAPEL_GERENTE)
def inserir_modelo_marca():
    try:
        dados = request.get_json(silent=True)
        novo_id = service.inserir_modelo_marca(dados)
        auditoria.registrar(
            auditoria.LOG_CADASTRO,
            f"Marca/modelo {dados.get('marca')} {dados.get('modelo')} cadastrado",
            {"modelo_marca_id": novo_id},
        )
        return jsonify({"status": "ok", "id": novo_id})
    except ValueError as erro:
        return jsonify({"status": "erro", "mensagem": str(erro)}), 400
    except Exception as erro:
        return jsonify({"status": "erro", "mensagem": str(erro)}), 500


@bp.route("/modelos-marcas-comandos", methods=["POST"])
@requer_papel(PAPEL_GERENTE)
def associar_modelo_comando():
    try:
        dados = request.get_json(silent=True)
        service.associar_modelo_comandos(dados)
        auditoria.registrar(
            auditoria.LOG_CADASTRO,
            "Sinais de comandos associados ao modelo "
            f"{dados.get('modelo_marcas')}",
            {"modelo_marca_id": dados.get("modelo_marcas")},
        )
        return jsonify({"status": "ok"})
    except ValueError as erro:
        return jsonify({"status": "erro", "mensagem": str(erro)}), 400
    except Exception as erro:
        return jsonify({"status": "erro", "mensagem": str(erro)}), 500


@bp.route("/updateModelosComando", methods=["POST"])
@requer_papel(PAPEL_GERENTE)
def updateModelosComando():
    try:
        dados = request.get_json(silent=True)
        service.atualizar_modelo_marca_comandos(dados)
        auditoria.registrar(
            auditoria.LOG_CADASTRO,
            f"Marca/modelo {dados.get('mmId')} e sinais de comandos alterados",
            {"modelo_marca_id": dados.get("mmId")},
        )
        return jsonify({"status": "ok"})
    except Exception as erro:
        return jsonify({"status": "erro", "mensagem": str(erro)}), 500


@bp.route("/modelos-marcas", methods=["GET"])
@requer_papel(PAPEL_GERENTE)
def api_listar_modelos_marcas():
    resposta = service.listar_modelos_marcas()
    status_code = 200 if resposta["status"] == "ok" else 500
    return jsonify(resposta), status_code


@bp.route("/edite-modelos-marcas/<int:modelo_marca_id>", methods=["GET"])
@requer_papel(PAPEL_GERENTE)
def listar_modelos_marcas1(modelo_marca_id):
    try:
        resposta = service.obter_dados_edicao_modelo_marca(modelo_marca_id)
        return jsonify(resposta)
    except Exception as erro:
        return jsonify({"status": "erro", "mensagem": str(erro)}), 500


@bp.route("/modelos-marcas/<int:modelo_marca_id>/comandos", methods=["GET"])
@requer_papel(PAPEL_GERENTE)
def listar_comandos_por_modelo_marca(modelo_marca_id):
    try:
        dados = service.listar_comandos_por_modelo_marca(modelo_marca_id)
        return jsonify({"status": "ok", "dados": dados})
    except Exception as erro:
        return jsonify({"status": "erro", "mensagem": str(erro)}), 500

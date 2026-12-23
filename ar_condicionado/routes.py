from flask import Blueprint, jsonify, request

from administracao import auditoria
from administracao.models import (
    PAPEL_ADMINISTRADOR,
    PAPEL_GERENTE,
    PAPEL_SUPERVISOR,
)
from autenticacao.permissoes import (
    pode_acessar_sala,
    requer_papel,
    salas_permitidas,
    usuario_atual,
)

from . import service


bp = Blueprint("ar_condicionado", __name__)


def _erro(mensagem, status):
    return jsonify({"status": "erro", "mensagem": mensagem}), status


def _negar_se_fora_do_escopo(ar_cadastrado_id):
    """Retorna uma resposta de erro se o usuário não alcança a sala do aparelho."""
    try:
        sala_id = service.sala_do_ar(ar_cadastrado_id)
    except service.ArNaoEncontradoError as erro:
        return _erro(str(erro), 404)
    if not pode_acessar_sala(usuario_atual(), sala_id):
        return _erro("Sem permissão sobre os equipamentos desta sala", 403)
    return None


@bp.route("/ar-cadastrados", methods=["POST"])
@requer_papel(PAPEL_ADMINISTRADOR)
def inserir_ar_cadastrado():
    dados = request.get_json(silent=True)
    try:
        novo_id = service.inserir_ar_cadastrado(dados)
        auditoria.registrar(
            auditoria.LOG_EQUIPAMENTO,
            f"Ar-condicionado {dados.get('nome')} cadastrado",
            {"ar_cadastrado_id": novo_id, "dados": dados},
        )
        return jsonify({"status": "ok", "id": novo_id})
    except ValueError as erro:
        return _erro(str(erro), 400)
    except Exception as erro:
        return _erro(str(erro), 500)


@bp.route("/ar-cadastrados/<int:ar_cadastrado_id>", methods=["POST"])
@requer_papel(PAPEL_GERENTE)
def update_ar_cadastrado(ar_cadastrado_id):
    negado = _negar_se_fora_do_escopo(ar_cadastrado_id)
    if negado:
        return negado
    dados = request.get_json(silent=True)
    nova_sala = (dados or {}).get("sala") if isinstance(dados, dict) else None
    try:
        nova_sala = int(nova_sala) if nova_sala else None
    except (TypeError, ValueError):
        return _erro("sala inválida", 400)
    if nova_sala and not pode_acessar_sala(usuario_atual(), nova_sala):
        return _erro("Sem permissão para mover o equipamento para esta sala", 403)
    try:
        linhas_afetadas = service.atualizar_ar(ar_cadastrado_id, dados)
        auditoria.registrar(
            auditoria.LOG_EQUIPAMENTO,
            f"Ar-condicionado {ar_cadastrado_id} alterado",
            {"ar_cadastrado_id": ar_cadastrado_id, "dados": dados},
        )
        return jsonify({
            "status": "ok",
            "linhas_afetadas": linhas_afetadas,
        })
    except ValueError as erro:
        return _erro(str(erro), 400)
    except Exception as erro:
        return _erro(str(erro), 500)


@bp.route(
    "/ar-cadastrados/<int:ar_cadastrado_id>/enviar-comando",
    methods=["POST"],
)
@requer_papel(PAPEL_SUPERVISOR)
def enviar_comando_ar(ar_cadastrado_id):
    negado = _negar_se_fora_do_escopo(ar_cadastrado_id)
    if negado:
        return negado
    dados = request.get_json(silent=True) or {}
    comando_nome = dados.get("comando_nome")
    temperatura_referencia = dados.get("temperatura_referencia")
    try:
        resposta = service.enviar_comando_ar(
            ar_cadastrado_id, comando_nome, temperatura_referencia
        )
        auditoria.registrar(
            auditoria.LOG_COMANDO_ENVIADO,
            f"Comando '{comando_nome}' enviado ao ar-condicionado {ar_cadastrado_id}",
            {"ar_cadastrado_id": ar_cadastrado_id, "comando": comando_nome},
        )
        return jsonify(resposta)
    except ValueError as erro:
        return _erro(str(erro), 400)
    except service.ComandoNaoEncontradoError as erro:
        return _erro(str(erro), 404)
    except Exception as erro:
        return _erro(str(erro), 500)


@bp.route("/getAddFomrArData", methods=["GET"])
@requer_papel(PAPEL_ADMINISTRADOR)
def getDataToAddFormAr():
    resposta = service.obter_dados_formulario_novo()
    status_code = 200 if resposta["status"] == "ok" else 500
    return jsonify(resposta), status_code


@bp.route("/getEditFomrArData/<int:Ar_id>", methods=["GET"])
@requer_papel(PAPEL_GERENTE)
def getDataToEditFormAr(Ar_id):
    negado = _negar_se_fora_do_escopo(Ar_id)
    if negado:
        return negado
    try:
        resposta = service.obter_dados_formulario_edicao(Ar_id)
        status_code = 200 if resposta["status"] == "ok" else 500
        return jsonify(resposta), status_code
    except Exception as erro:
        return _erro(str(erro), 500)


@bp.route("/ar-cadastrados", methods=["GET"])
@requer_papel(PAPEL_SUPERVISOR)
def listar_ar_cadastrados():
    try:
        resultado = service.listar_ar_cadastrados(salas_permitidas(usuario_atual()))
        return jsonify({
            "status": "ok",
            "dados": resultado,
        })
    except Exception as erro:
        return _erro(str(erro), 500)


@bp.route("/enviar-comando/<int:ar_cadastrado_id>", methods=["GET"])
def acionar_comando(ar_cadastrado_id):
    return jsonify({
        "status": "erro",
        "mensagem": (
            "Endpoint incompleto no código original; utilize POST "
            "/ar-cadastrados/<id>/enviar-comando"
        ),
    }), 501

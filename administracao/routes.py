from flask import Blueprint, current_app, jsonify, request

from administracao.models import PAPEL_ADMINISTRADOR, PAPEL_GERENTE
from autenticacao import suap_client, suap_sessao
from autenticacao.permissoes import predios_permitidos, requer_papel, usuario_atual

from . import service

bp = Blueprint("administracao", __name__, url_prefix="/admin")


def _executar(funcao, *args, sucesso=200):
    try:
        resultado = funcao(*args)
        resposta = {"status": "ok"}
        if isinstance(resultado, dict) and "dados" in resultado:
            resposta.update(resultado)
        else:
            resposta["dados"] = resultado
        return jsonify(resposta), sucesso
    except ValueError as erro:
        return jsonify({"status": "erro", "mensagem": str(erro)}), 400
    except service.NaoEncontradoError as erro:
        return jsonify({"status": "erro", "mensagem": str(erro)}), 404
    except service.ConflitoError as erro:
        return jsonify({"status": "erro", "mensagem": str(erro)}), 409
    except suap_sessao.SemSessaoSuapError as erro:
        return jsonify({"status": "erro", "mensagem": str(erro)}), 409
    except PermissionError as erro:
        return jsonify({"status": "erro", "mensagem": str(erro)}), 403
    except (suap_client.SuapIndisponivelError, suap_client.SuapTokenExpiradoError) as erro:
        return jsonify({"status": "erro", "mensagem": str(erro)}), 502
    except Exception:
        current_app.logger.exception("Erro na administração")
        return jsonify({"status": "erro", "mensagem": "Erro interno"}), 500


@bp.get("/opcoes")
@requer_papel(PAPEL_ADMINISTRADOR)
def opcoes():
    return _executar(service.opcoes)


@bp.get("/usuarios")
@requer_papel(PAPEL_ADMINISTRADOR)
def listar_usuarios():
    return _executar(service.listar_usuarios, request.args)


@bp.post("/usuarios")
@requer_papel(PAPEL_ADMINISTRADOR)
def criar_usuario():
    return _executar(service.criar_usuario, request.get_json(silent=True), sucesso=201)


@bp.get("/suap/pessoas")
@requer_papel(PAPEL_ADMINISTRADOR)
def pesquisar_suap():
    return _executar(service.pesquisar_suap, request.args.get("termo"), usuario_atual())


@bp.put("/usuarios/<int:usuario_id>")
@requer_papel(PAPEL_ADMINISTRADOR)
def atualizar_usuario(usuario_id):
    return _executar(
        service.atualizar_usuario, usuario_id,
        request.get_json(silent=True), usuario_atual(),
    )


@bp.put("/usuarios/<int:usuario_id>/salas")
@requer_papel(PAPEL_ADMINISTRADOR)
def definir_salas(usuario_id):
    return _executar(
        service.definir_salas_supervisor, usuario_id, request.get_json(silent=True)
    )


@bp.put("/usuarios/<int:usuario_id>/predios")
@requer_papel(PAPEL_ADMINISTRADOR)
def definir_predios(usuario_id):
    return _executar(
        service.definir_predios_gerente, usuario_id, request.get_json(silent=True)
    )


@bp.get("/predios")
@requer_papel(PAPEL_GERENTE)
def listar_predios():
    return _executar(service.listar_predios, predios_permitidos(usuario_atual()))


@bp.post("/predios")
@requer_papel(PAPEL_ADMINISTRADOR)
def criar_predio():
    return _executar(service.criar_predio, request.get_json(silent=True), sucesso=201)


@bp.get("/salas")
@requer_papel(PAPEL_ADMINISTRADOR)
def listar_salas():
    return _executar(service.listar_salas)


@bp.get("/logs")
@requer_papel(PAPEL_ADMINISTRADOR)
def listar_logs():
    return _executar(service.listar_logs, request.args)

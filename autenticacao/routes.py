import click
from flask import Blueprint, current_app, jsonify, request

from . import service, suap_client
from .permissoes import requer_login, usuario_atual

bp = Blueprint("autenticacao", __name__, cli_group="usuarios")


@bp.post("/auth/login")
def login():
    try:
        return jsonify({"status": "ok", **service.login(request.get_json(silent=True))})
    except ValueError as erro:
        return jsonify({"status": "erro", "mensagem": str(erro)}), 400
    except service.CredenciaisInvalidasError as erro:
        return jsonify({"status": "erro", "mensagem": str(erro)}), 401
    except service.UsuarioDesativadoError as erro:
        return jsonify({"status": "erro", "mensagem": str(erro)}), 403
    except suap_client.SuapIndisponivelError as erro:
        return jsonify({"status": "erro", "mensagem": str(erro)}), 502
    except Exception:
        current_app.logger.exception("Erro no login")
        return jsonify({"status": "erro", "mensagem": "Erro ao realizar login"}), 500


@bp.get("/auth/me")
@requer_login
def me():
    return jsonify({"status": "ok", "usuario": service.perfil(usuario_atual())})


@bp.get("/auth/config")
def configuracao():
    return jsonify({"status": "ok", **service.configuracao_publica()})


# ============================================================
# Comandos de terminal: flask --app api usuarios criar-local ...
# ============================================================

@bp.cli.command("criar-local")
@click.argument("matricula")
@click.argument("nome")
@click.option("--papel", default="administrador", show_default=True)
@click.password_option("--senha")
def criar_local(matricula, nome, papel, senha):
    """Cria um usuário local de teste (só entra em modo desenvolvimento)."""
    usuario_id = service.criar_usuario_local(matricula, nome, senha, papel)
    click.echo(f"Usuário local criado com id {usuario_id}")


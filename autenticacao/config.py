"""Configuração da autenticação lida das variáveis de ambiente."""
import os
from datetime import timedelta

_VERDADEIRO = {"1", "true", "sim", "yes", "on"}


def _booleano(nome, padrao="false"):
    return os.getenv(nome, padrao).strip().lower() in _VERDADEIRO


def modo_desenvolvimento():
    """Habilita usuários locais de teste (com senha armazenada no banco)."""
    return _booleano("AUTH_MODO_DESENVOLVIMENTO")


def login_suap_sem_senha():
    """Em desenvolvimento, permite entrar como usuário do SUAP sem senha."""
    return modo_desenvolvimento() and _booleano("AUTH_DEV_SUAP_SEM_SENHA")


def configurar_jwt(app):
    segredo = os.getenv("JWT_SECRET_KEY")
    if not segredo:
        if not modo_desenvolvimento():
            raise RuntimeError("JWT_SECRET_KEY não configurada")
        segredo = "chave-insegura-somente-para-desenvolvimento"
    app.config["JWT_SECRET_KEY"] = segredo
    app.config["JWT_ACCESS_TOKEN_EXPIRES"] = timedelta(
        minutes=int(os.getenv("JWT_EXPIRACAO_MINUTOS", "480"))
    )
    app.config["JWT_TOKEN_LOCATION"] = ["headers"]

"""Registro de logs de auditoria (quem fez o quê e quando)."""
import logging

from flask import g, has_request_context

from . import repository

logger = logging.getLogger(__name__)

# Tipos de log utilizados pelo sistema.
LOG_LOGIN = "login"
LOG_USUARIO_CRIADO = "usuario_criado"
LOG_USUARIO_ALTERADO = "usuario_alterado"
LOG_PAPEL_ALTERADO = "papel_alterado"
LOG_VINCULO_ALTERADO = "vinculo_alterado"
LOG_COMANDO_ENVIADO = "comando_enviado"
LOG_EQUIPAMENTO = "equipamento"
LOG_CADASTRO = "cadastro"


def registrar(tipo, descricao, detalhes=None, usuario_id=None):
    """Grava um log; falhas são registradas mas não interrompem a operação."""
    if usuario_id is None and has_request_context():
        usuario = getattr(g, "usuario", None)
        usuario_id = usuario["id"] if usuario else None
    try:
        return repository.inserir_log(usuario_id, tipo, descricao, detalhes)
    except Exception:
        logger.exception("Não foi possível registrar o log '%s'", tipo)
        return None

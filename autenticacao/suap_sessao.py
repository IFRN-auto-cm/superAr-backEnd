"""Tokens do SUAP guardados para o administrador pesquisar pessoas.

Ao entrar pelo SUAP, o administrador tem os tokens (access/refresh) guardados no
Redis, cifrados com uma chave derivada de JWT_SECRET_KEY, pelo mesmo tempo da
sessão JWT. Opcionalmente, uma conta de serviço (SUAP_SERVICO_USUARIO /
SUAP_SERVICO_SENHA) é usada quando o administrador não tem sessão no SUAP
(ex.: usuário local de teste).
"""
import base64
import hashlib
import json
import os

from cryptography.fernet import Fernet, InvalidToken

import redisAccess

from . import suap_client

PREFIXO = "superar:suap:tokens:"
CHAVE_SERVICO = "servico"


class SemSessaoSuapError(Exception):
    """Não há token do SUAP disponível para a pesquisa."""


def _fernet():
    segredo = os.getenv("JWT_SECRET_KEY") or "chave-insegura-somente-para-desenvolvimento"
    return Fernet(base64.urlsafe_b64encode(hashlib.sha256(segredo.encode()).digest()))


def _ttl():
    return int(os.getenv("JWT_EXPIRACAO_MINUTOS", "480")) * 60


def guardar(chave, tokens):
    dados = _fernet().encrypt(json.dumps(tokens).encode()).decode()
    redisAccess.redis_client.set(f"{PREFIXO}{chave}", dados, ex=_ttl())


def obter(chave):
    dados = redisAccess.redis_client.get(f"{PREFIXO}{chave}")
    if not dados:
        return None
    try:
        return json.loads(_fernet().decrypt(dados.encode()))
    except (InvalidToken, ValueError):
        return None


def remover(chave):
    redisAccess.redis_client.delete(f"{PREFIXO}{chave}")


def _conta_servico():
    usuario = os.getenv("SUAP_SERVICO_USUARIO")
    senha = os.getenv("SUAP_SERVICO_SENHA")
    return (usuario, senha) if usuario and senha else None


def _tokens_para(usuario_id):
    tokens = obter(usuario_id)
    if tokens:
        return usuario_id, tokens
    if _conta_servico():
        tokens = obter(CHAVE_SERVICO)
        if not tokens:
            tokens = suap_client.autenticar(*_conta_servico())
            guardar(CHAVE_SERVICO, tokens)
        return CHAVE_SERVICO, tokens
    raise SemSessaoSuapError(
        "Para pesquisar no SUAP, saia e entre novamente com sua matrícula e senha do SUAP"
    )


def executar(usuario_id, consulta):
    """Executa consulta(access) renovando o token uma vez se ele tiver expirado."""
    chave, tokens = _tokens_para(usuario_id)
    try:
        return consulta(tokens["access"])
    except suap_client.SuapTokenExpiradoError:
        try:
            if not tokens.get("refresh"):
                raise suap_client.SuapTokenExpiradoError("sem refresh")
            tokens = suap_client.renovar(tokens["refresh"])
        except suap_client.SuapTokenExpiradoError as erro:
            remover(chave)
            if chave == CHAVE_SERVICO:
                tokens = suap_client.autenticar(*_conta_servico())
            else:
                raise SemSessaoSuapError(
                    "A sessão do SUAP expirou; saia e entre novamente pelo SUAP"
                ) from erro
        guardar(chave, tokens)
        return consulta(tokens["access"])

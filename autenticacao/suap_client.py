"""Cliente da API do SUAP usado para autenticar e obter os dados do usuário.

As URLs são configuráveis por variáveis de ambiente porque a API do SUAP
mudou de versão ao longo do tempo:

- SUAP_URL               (padrão: https://suap.ifrn.edu.br)
- SUAP_TOKEN_PATH        (padrão: /api/token/pair)
- SUAP_MEUS_DADOS_PATH   (padrão: /api/rh/meus-dados/)
"""
import logging
import os

import requests

logger = logging.getLogger(__name__)

TIMEOUT_SEGUNDOS = 10


class SuapCredenciaisInvalidasError(Exception):
    """Matrícula ou senha recusadas pelo SUAP."""


class SuapIndisponivelError(Exception):
    """Falha de comunicação com o SUAP."""


def _url(variavel, padrao):
    base = os.getenv("SUAP_URL", "https://suap.ifrn.edu.br").rstrip("/")
    caminho = os.getenv(variavel, padrao)
    return f"{base}/{caminho.lstrip('/')}"


def autenticar(matricula, senha):
    """Retorna o token de acesso do SUAP para as credenciais informadas."""
    try:
        resposta = requests.post(
            _url("SUAP_TOKEN_PATH", "/api/token/pair"),
            json={"username": matricula, "password": senha},
            timeout=TIMEOUT_SEGUNDOS,
        )
    except requests.RequestException as erro:
        logger.error("Erro de comunicação com o SUAP: %s", type(erro).__name__)
        raise SuapIndisponivelError("SUAP indisponível") from erro

    if resposta.status_code in (400, 401, 403):
        raise SuapCredenciaisInvalidasError("Matrícula ou senha inválidas")
    if not resposta.ok:
        logger.error("SUAP respondeu %s ao autenticar", resposta.status_code)
        raise SuapIndisponivelError("SUAP indisponível")

    dados = resposta.json()
    # Versões novas devolvem "access"; a API v2 antiga devolvia "token".
    token = dados.get("access") or dados.get("token")
    if not token:
        raise SuapIndisponivelError("Resposta inesperada do SUAP")
    return token


def obter_meus_dados(token):
    """Consulta os dados do usuário autenticado no SUAP."""
    try:
        resposta = requests.get(
            _url("SUAP_MEUS_DADOS_PATH", "/api/rh/meus-dados/"),
            headers={"Authorization": f"Bearer {token}"},
            timeout=TIMEOUT_SEGUNDOS,
        )
        resposta.raise_for_status()
    except requests.RequestException as erro:
        logger.error("Erro ao obter dados do SUAP: %s", type(erro).__name__)
        raise SuapIndisponivelError("Não foi possível obter os dados do SUAP") from erro
    return normalizar_dados(resposta.json())


def _normalizar_vinculo(dados):
    tipo = str(dados.get("tipo_vinculo") or "").strip().lower()
    vinculo = dados.get("vinculo") or {}
    categoria = str(vinculo.get("categoria") or "").strip().lower()

    if tipo == "aluno":
        return "aluno"
    if "docente" in categoria or "professor" in categoria:
        return "docente"
    if "tecnico" in categoria or "técnico" in categoria or tipo == "servidor":
        return "tae"
    return tipo or None


def normalizar_dados(dados):
    """Converte a resposta do SUAP no formato usado pela tabela de usuários."""
    matricula = dados.get("matricula") or dados.get("identificacao")
    if not matricula:
        raise SuapIndisponivelError("O SUAP não informou a matrícula do usuário")
    foto = dados.get("url_foto_150x200") or dados.get("url_foto_75x100") or dados.get("foto")
    base = os.getenv("SUAP_URL", "https://suap.ifrn.edu.br").rstrip("/")
    if foto and foto.startswith("/"):
        foto = f"{base}{foto}"
    return {
        "matricula": str(matricula),
        "nome": dados.get("nome_usual") or dados.get("nome") or str(matricula),
        "email": dados.get("email") or dados.get("email_secundario"),
        "foto_url": foto,
        "vinculo": _normalizar_vinculo(dados),
    }

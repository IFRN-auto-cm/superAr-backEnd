"""Cliente da API do SUAP usado para autenticar e obter os dados do usuário.

Contrato conforme https://suap.ifrn.edu.br/api/openapi.json:

- POST /api/token/pair  {username, password} -> {username, access, refresh}
- GET  /api/rh/eu/              (Authorization: Bearer <access>) -> dados pessoais
- GET  /api/rh/meus-vinculos/   (Authorization: Bearer <access>) -> vínculos paginados

Caminhos configuráveis: SUAP_URL, SUAP_TOKEN_PATH, SUAP_EU_PATH, SUAP_VINCULOS_PATH.
"""
import logging
import os
import unicodedata

import requests

logger = logging.getLogger(__name__)

TIMEOUT_SEGUNDOS = 10


class SuapCredenciaisInvalidasError(Exception):
    """Matrícula ou senha recusadas pelo SUAP."""


class SuapIndisponivelError(Exception):
    """Falha de comunicação com o SUAP."""


def _base():
    return os.getenv("SUAP_URL", "https://suap.ifrn.edu.br").rstrip("/")


def _url(variavel, padrao):
    caminho = os.getenv(variavel) or padrao
    return f"{_base()}/{caminho.lstrip('/')}"


def _get(url, token):
    resposta = requests.get(
        url,
        headers={"Authorization": f"Bearer {token}"},
        timeout=TIMEOUT_SEGUNDOS,
    )
    resposta.raise_for_status()
    return resposta.json()


def autenticar(matricula, senha):
    """Retorna o token de acesso (access) do SUAP para as credenciais."""
    try:
        resposta = requests.post(
            _url("SUAP_TOKEN_PATH", "/api/token/pair"),
            json={"username": matricula, "password": senha},
            timeout=TIMEOUT_SEGUNDOS,
        )
    except requests.RequestException as erro:
        logger.error("Erro de comunicação com o SUAP: %s", type(erro).__name__)
        raise SuapIndisponivelError("SUAP indisponível") from erro

    if resposta.status_code in (400, 401, 403, 422):
        raise SuapCredenciaisInvalidasError("Matrícula ou senha inválidas")
    if not resposta.ok:
        logger.error("SUAP respondeu %s ao autenticar", resposta.status_code)
        raise SuapIndisponivelError("SUAP indisponível")

    token = (resposta.json() or {}).get("access")
    if not token:
        raise SuapIndisponivelError("Resposta inesperada do SUAP")
    return token


def obter_meus_dados(token, matricula):
    """Consulta os dados e os vínculos do usuário autenticado no SUAP."""
    try:
        eu = _get(_url("SUAP_EU_PATH", "/api/rh/eu/"), token)
    except (requests.RequestException, ValueError) as erro:
        logger.error("Erro ao obter dados do SUAP: %s", type(erro).__name__)
        raise SuapIndisponivelError("Não foi possível obter os dados do SUAP") from erro

    # Os vínculos só refinam o nível institucional; falha aqui não impede o login.
    try:
        vinculos = _get(_url("SUAP_VINCULOS_PATH", "/api/rh/meus-vinculos/"), token)
        vinculos = vinculos.get("results", []) if isinstance(vinculos, dict) else []
    except (requests.RequestException, ValueError) as erro:
        logger.warning("Não foi possível obter os vínculos do SUAP: %s", type(erro).__name__)
        vinculos = []

    return normalizar_dados(eu, vinculos, matricula)


def _sem_acentos(texto):
    texto = unicodedata.normalize("NFKD", str(texto or ""))
    return "".join(c for c in texto if not unicodedata.combining(c)).lower()


def _classificar(texto):
    """Converte um texto do SUAP (tipo/categoria) em aluno, docente ou tae."""
    texto = _sem_acentos(texto)
    if "docente" in texto or "professor" in texto:
        return "docente"
    if "tecnico" in texto or "administrativo" in texto:
        return "tae"
    if "aluno" in texto or "discente" in texto or "estudante" in texto:
        return "aluno"
    return None


def normalizar_vinculo(tipo_usuario, vinculos):
    # Prioriza a categoria detalhada do servidor, depois o tipo de cada vínculo.
    for vinculo in vinculos or []:
        detalhamento = vinculo.get("detalhamento") or {}
        classificado = _classificar(detalhamento.get("categoria"))
        if classificado:
            return classificado
    for vinculo in vinculos or []:
        classificado = _classificar(vinculo.get("tipo"))
        if classificado:
            return classificado
    return _classificar(tipo_usuario)


def _url_foto(foto):
    if not foto:
        return None
    return f"{_base()}{foto}" if str(foto).startswith("/") else foto


def normalizar_dados(eu, vinculos, matricula):
    """Converte a resposta do SUAP no formato da tabela de usuários.

    A matrícula gravada é a mesma usada no login (o username do SUAP).
    """
    eu = eu or {}
    matricula = str(matricula or eu.get("identificacao") or "").strip()
    if not matricula:
        raise SuapIndisponivelError("O SUAP não informou a matrícula do usuário")
    return {
        "matricula": matricula,
        "nome": eu.get("nome_usual") or eu.get("nome") or matricula,
        "email": (
            eu.get("email_preferencial")
            or eu.get("email")
            or eu.get("email_academico")
            or eu.get("email_secundario")
            or None
        ),
        "foto_url": _url_foto(eu.get("foto")),
        "vinculo": normalizar_vinculo(eu.get("tipo_usuario"), vinculos),
    }

"""Cliente da API do SUAP usado para autenticar e obter os dados do usuário.

Contrato conforme https://suap.ifrn.edu.br/api/openapi.json:

- POST /api/token/pair  {username, password} -> {username, access, refresh}
- GET  /api/rh/eu/              (Authorization: Bearer <access>) -> dados pessoais
- POST /api/token/refresh {refresh} -> {access, refresh}
- GET  /api/rh/eu/              (Authorization: Bearer <access>) -> dados pessoais
- GET  /api/rh/meus-vinculos/   (Authorization: Bearer <access>) -> vínculos paginados
- GET  /api/rh/servidores/?nome=&matricula=   -> servidores ativos (paginado)
- GET  /api/ensino/aluno-resumido/?matricula= -> [{aluno: {...}}]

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


class SuapTokenExpiradoError(Exception):
    """O SUAP recusou o token de acesso (401)."""


class SuapSemPermissaoError(Exception):
    """O usuário do SUAP não tem permissão para a consulta (403)."""


def _base():
    return os.getenv("SUAP_URL", "https://suap.ifrn.edu.br").rstrip("/")


def _url(variavel, padrao):
    caminho = os.getenv(variavel) or padrao
    return f"{_base()}/{caminho.lstrip('/')}"


def _get(url, token, params=None):
    resposta = requests.get(
        url,
        headers={"Authorization": f"Bearer {token}"},
        params=params,
        timeout=TIMEOUT_SEGUNDOS,
    )
    resposta.raise_for_status()
    return resposta.json()


def autenticar(matricula, senha):
    """Retorna os tokens {access, refresh} do SUAP para as credenciais."""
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

    dados = resposta.json() or {}
    if not dados.get("access"):
        raise SuapIndisponivelError("Resposta inesperada do SUAP")
    return {"access": dados["access"], "refresh": dados.get("refresh")}


def renovar(refresh):
    """Obtém um novo access a partir do refresh token."""
    try:
        resposta = requests.post(
            _url("SUAP_REFRESH_PATH", "/api/token/refresh"),
            json={"refresh": refresh},
            timeout=TIMEOUT_SEGUNDOS,
        )
    except requests.RequestException as erro:
        raise SuapIndisponivelError("SUAP indisponível") from erro
    if resposta.status_code in (400, 401, 403, 422):
        raise SuapTokenExpiradoError("Sessão do SUAP expirada")
    if not resposta.ok:
        raise SuapIndisponivelError("SUAP indisponível")
    dados = resposta.json() or {}
    if not dados.get("access"):
        raise SuapTokenExpiradoError("Sessão do SUAP expirada")
    return {"access": dados["access"], "refresh": dados.get("refresh") or refresh}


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


# ============================================================
# Pesquisa de pessoas (usada pelo administrador)
# ============================================================

def _consultar(variavel, padrao, token, params):
    try:
        return _get(_url(variavel, padrao), token, params)
    except requests.HTTPError as erro:
        status = erro.response.status_code if erro.response is not None else None
        if status == 401:
            raise SuapTokenExpiradoError("Sessão do SUAP expirada") from erro
        if status == 403:
            raise SuapSemPermissaoError("Sem permissão no SUAP para esta consulta") from erro
        if status == 404:
            return None
        raise SuapIndisponivelError("Erro ao consultar o SUAP") from erro
    except (requests.RequestException, ValueError) as erro:
        raise SuapIndisponivelError("Erro ao consultar o SUAP") from erro


def _pessoa_servidor(servidor):
    return {
        "matricula": str(servidor.get("matricula") or "").strip(),
        "nome": servidor.get("nome"),
        "email": servidor.get("email"),
        "foto_url": _url_foto(servidor.get("url_foto_75x100") or servidor.get("foto")),
        "vinculo": _classificar(servidor.get("categoria")) or "tae",
        "campus": servidor.get("campus"),
        "descricao": servidor.get("cargo") or servidor.get("setor_suap"),
    }


def _pessoa_aluno(aluno):
    return {
        "matricula": str(aluno.get("matricula") or "").strip(),
        "nome": aluno.get("nome"),
        "email": aluno.get("email_academico"),
        "foto_url": _url_foto(aluno.get("foto")),
        "vinculo": "aluno",
        "campus": aluno.get("campus"),
        "descricao": aluno.get("curso"),
    }


def pesquisar_servidores(token, nome=None, matricula=None):
    params = {"nome": nome} if nome else {"matricula": matricula}
    dados = _consultar("SUAP_SERVIDORES_PATH", "/api/rh/servidores/", token, params)
    resultados = dados.get("results", []) if isinstance(dados, dict) else (dados or [])
    return [_pessoa_servidor(s) for s in resultados if s.get("matricula")]


def pesquisar_aluno(token, matricula):
    dados = _consultar(
        "SUAP_ALUNO_PATH", "/api/ensino/aluno-resumido/", token, {"matricula": matricula}
    )
    itens = dados if isinstance(dados, list) else (dados or {}).get("results", [])
    alunos = [(item.get("aluno") or item) for item in itens if isinstance(item, dict)]
    return [_pessoa_aluno(a) for a in alunos if a.get("matricula")]

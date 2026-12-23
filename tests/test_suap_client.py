"""Cliente SUAP com respostas HTTP simuladas no formato de /api/openapi.json."""
import pytest
import requests

from autenticacao import suap_client


class Resposta:
    def __init__(self, status, corpo):
        self.status_code = status
        self.ok = 200 <= status < 300
        self._corpo = corpo

    def json(self):
        return self._corpo

    def raise_for_status(self):
        if not self.ok:
            raise requests.HTTPError(f"{self.status_code}")


EU = {
    "identificacao": "1234567", "nome_social": "", "nome_usual": "Maria Silva",
    "nome_registro": "Maria da Silva", "nome": "Maria da Silva", "primeiro_nome": "Maria",
    "ultimo_nome": "Silva", "email": "maria@ifrn.edu.br", "email_secundario": "",
    "email_google_classroom": "", "email_academico": "", "campus": "CM",
    "foto": "/media/fotos/150x200/abc.jpg", "tipo_usuario": "Servidor (Docente)",
    "email_preferencial": "maria.pref@ifrn.edu.br",
}
VINCULOS = {"count": 1, "next": None, "previous": None, "results": [{
    "id": 1, "identificador": "1234567", "tipo": "Servidor", "campus": "CM",
    "estrangeiro": False, "detalhamento": {"cargo": "Professor EBTT", "categoria": "docente"},
}]}


@pytest.fixture
def http(monkeypatch):
    chamadas = []
    respostas = {}

    def post(url, json=None, timeout=None):
        chamadas.append(("POST", url, json, None))
        return respostas[url]

    def get(url, headers=None, timeout=None):
        chamadas.append(("GET", url, None, headers))
        resposta = respostas[url]
        if isinstance(resposta, Exception):
            raise resposta
        return resposta

    monkeypatch.setenv("SUAP_URL", "https://suap.teste")
    monkeypatch.setattr(suap_client.requests, "post", post)
    monkeypatch.setattr(suap_client.requests, "get", get)
    return chamadas, respostas


def test_autenticar_envia_username_password_e_devolve_access(http):
    chamadas, respostas = http
    respostas["https://suap.teste/api/token/pair"] = Resposta(
        200, {"username": "1234567", "access": "AAA", "refresh": "RRR"})
    assert suap_client.autenticar("1234567", "s3nha") == "AAA"
    assert chamadas[0][2] == {"username": "1234567", "password": "s3nha"}


def test_autenticar_credenciais_invalidas(http):
    _, respostas = http
    respostas["https://suap.teste/api/token/pair"] = Resposta(401, {"detail": "x"})
    with pytest.raises(suap_client.SuapCredenciaisInvalidasError):
        suap_client.autenticar("1", "errada")


def test_meus_dados_usa_eu_e_vinculos_com_bearer(http):
    chamadas, respostas = http
    respostas["https://suap.teste/api/rh/eu/"] = Resposta(200, EU)
    respostas["https://suap.teste/api/rh/meus-vinculos/"] = Resposta(200, VINCULOS)
    dados = suap_client.obter_meus_dados("AAA", "1234567")
    assert dados == {
        "matricula": "1234567",
        "nome": "Maria Silva",
        "email": "maria.pref@ifrn.edu.br",
        "foto_url": "https://suap.teste/media/fotos/150x200/abc.jpg",
        "vinculo": "docente",
    }
    assert all(c[3] == {"Authorization": "Bearer AAA"} for c in chamadas)


def test_falha_nos_vinculos_usa_tipo_usuario(http):
    _, respostas = http
    respostas["https://suap.teste/api/rh/eu/"] = Resposta(
        200, {**EU, "tipo_usuario": "Servidor (Técnico-Administrativo)"})
    respostas["https://suap.teste/api/rh/meus-vinculos/"] = requests.ConnectionError()
    assert suap_client.obter_meus_dados("AAA", "1234567")["vinculo"] == "tae"


def test_falha_em_eu_impede_login(http):
    _, respostas = http
    respostas["https://suap.teste/api/rh/eu/"] = Resposta(500, {})
    with pytest.raises(suap_client.SuapIndisponivelError):
        suap_client.obter_meus_dados("AAA", "1")


@pytest.mark.parametrize("vinculos,tipo_usuario,esperado", [
    ([{"tipo": "Aluno", "detalhamento": {"curso": "Info"}}], "Aluno", "aluno"),
    ([{"tipo": "Servidor", "detalhamento": {"categoria": "tecnico_administrativo"}}], "", "tae"),
    ([], "Prestador de Serviço", None),
])
def test_classificacao_do_vinculo(vinculos, tipo_usuario, esperado):
    assert suap_client.normalizar_vinculo(tipo_usuario, vinculos) == esperado

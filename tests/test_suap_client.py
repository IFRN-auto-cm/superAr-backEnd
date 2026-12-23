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
            raise requests.HTTPError(f"{self.status_code}", response=self)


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

    def get(url, headers=None, params=None, timeout=None):
        chamadas.append(("GET", url, params, headers))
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
    assert suap_client.autenticar("1234567", "s3nha") == {"access": "AAA", "refresh": "RRR"}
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


def test_renovar_token(http):
    chamadas, respostas = http
    respostas["https://suap.teste/api/token/refresh"] = Resposta(
        200, {"access": "NOVO", "refresh": "R2"})
    assert suap_client.renovar("R1") == {"access": "NOVO", "refresh": "R2"}
    assert chamadas[0][2] == {"refresh": "R1"}


def test_pesquisar_servidores_por_nome(http):
    chamadas, respostas = http
    respostas["https://suap.teste/api/rh/servidores/"] = Resposta(200, {
        "count": 1, "next": None, "previous": None, "results": [{
            "matricula": "1234567", "nome": "Maria da Silva", "setor_suap": "DIAC/CM",
            "campus": "CM", "cargo": "Professor EBTT", "categoria": "docente",
            "url_foto_75x100": "/media/fotos/75x100/m.jpg", "funcao": [],
            "telefones_institucionais": [],
        }]})
    pessoas = suap_client.pesquisar_servidores("AAA", nome="maria")
    assert chamadas[0][2] == {"nome": "maria"}
    assert pessoas == [{
        "matricula": "1234567", "nome": "Maria da Silva", "email": None,
        "foto_url": "https://suap.teste/media/fotos/75x100/m.jpg", "vinculo": "docente",
        "campus": "CM", "descricao": "Professor EBTT",
    }]
    assert chamadas[0][3] == {"Authorization": "Bearer AAA"}


def test_pesquisar_aluno_por_matricula(http):
    _, respostas = http
    respostas["https://suap.teste/api/ensino/aluno-resumido/"] = Resposta(200, [{"aluno": {
        "matricula": "20231014040001", "nome": "João", "email_academico": "joao@escolar",
        "curso": "Informática", "campus": "CM", "foto": None, "situacao": "Matriculado",
    }}])
    pessoa = suap_client.pesquisar_aluno("AAA", "20231014040001")[0]
    assert pessoa["vinculo"] == "aluno" and pessoa["descricao"] == "Informática"


@pytest.mark.parametrize("status,erro", [
    (401, suap_client.SuapTokenExpiradoError),
    (403, suap_client.SuapSemPermissaoError),
    (500, suap_client.SuapIndisponivelError),
])
def test_pesquisa_traduz_erros_http(http, status, erro):
    _, respostas = http
    respostas["https://suap.teste/api/rh/servidores/"] = Resposta(status, {})
    with pytest.raises(erro):
        suap_client.pesquisar_servidores("AAA", nome="x")

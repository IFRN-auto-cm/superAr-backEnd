"""Regras da administração de usuários, papéis, vínculos e logs."""
from datetime import datetime

from autenticacao import suap_client, suap_sessao
from salas.models import Salas

from . import auditoria, repository
from .models import ORIGEM_SUAP, PAPEIS, PAPEL_ADMINISTRADOR, PAPEL_USUARIO, Predio

VINCULOS = ("aluno", "docente", "tae")


class NaoEncontradoError(Exception):
    """Registro inexistente (404)."""


class ConflitoError(Exception):
    """Operação conflita com o estado atual (409)."""


LIMITE_PESQUISA_SUAP = 20


def _descricao(usuario):
    return f"{usuario['nome']} ({usuario['matricula']})"


def _obter_usuario(usuario_id):
    usuario = repository.buscar_usuario_por_id(usuario_id)
    if usuario is None:
        raise NaoEncontradoError("Usuário não encontrado")
    return usuario


def _lista_ids(valor, campo):
    if not isinstance(valor, list):
        raise ValueError(f"{campo} deve ser uma lista de ids")
    try:
        return sorted({int(item) for item in valor})
    except (TypeError, ValueError) as erro:
        raise ValueError(f"{campo} deve conter apenas números") from erro


# ============================================================
# Usuários
# ============================================================

def listar_usuarios(filtros):
    papel = filtros.get("papel") or None
    if papel and papel not in PAPEIS:
        raise ValueError("papel inválido")
    usuarios = repository.listar_usuarios(
        busca=(filtros.get("busca") or "").strip() or None,
        papel=papel,
        vinculo=filtros.get("vinculo") or None,
    )
    for usuario in usuarios:
        usuario["salas"] = repository.listar_salas_do_supervisor(usuario["id"])
        usuario["predios"] = repository.listar_predios_do_gerente(usuario["id"])
    return usuarios


def criar_usuario(dados):
    """Pré-cadastra um usuário do SUAP; os dados são completados no 1º login."""
    if not isinstance(dados, dict):
        raise ValueError("Corpo da requisição deve ser um JSON")
    matricula = str(dados.get("matricula") or "").strip()
    nome = str(dados.get("nome") or "").strip()
    papel = dados.get("papel") or PAPEL_USUARIO
    vinculo = dados.get("vinculo") or None
    email = str(dados.get("email") or "").strip()[:200] or None
    foto_url = str(dados.get("foto_url") or "").strip() or None
    if foto_url and (not foto_url.startswith("https://") or len(foto_url) > 500):
        raise ValueError("foto_url deve ser um endereço https")
    via_suap = bool(dados.get("via_suap"))
    if not matricula or not nome:
        raise ValueError("matrícula e nome são obrigatórios")
    if papel not in PAPEIS:
        raise ValueError("papel inválido")
    if vinculo is not None and vinculo not in VINCULOS:
        raise ValueError("vínculo inválido")
    if repository.buscar_usuario_por_matricula(matricula):
        raise ConflitoError("Já existe um usuário com essa matrícula")

    novo_id = repository.inserir_usuario(
        matricula=matricula, nome=nome, papel=papel,
        origem=ORIGEM_SUAP, vinculo=vinculo, email=email, foto_url=foto_url,
    )
    auditoria.registrar(
        auditoria.LOG_USUARIO_CRIADO,
        f"Usuário {nome} ({matricula}) cadastrado como {papel}"
        + (" a partir da pesquisa no SUAP" if via_suap else ""),
        {"usuario_alvo_id": novo_id, "matricula": matricula, "papel": papel,
         "via_suap": via_suap},
    )
    return novo_id


def atualizar_usuario(usuario_id, dados, administrador):
    if not isinstance(dados, dict):
        raise ValueError("Corpo da requisição deve ser um JSON")
    usuario = _obter_usuario(usuario_id)
    alteracoes = {}

    if "papel" in dados and dados["papel"] != usuario["papel"]:
        if dados["papel"] not in PAPEIS:
            raise ValueError("papel inválido")
        if usuario_id == administrador["id"]:
            raise ConflitoError("Você não pode alterar o seu próprio papel")
        alteracoes["papel"] = dados["papel"]

    if "ativo" in dados and bool(dados["ativo"]) != bool(usuario["ativo"]):
        if usuario_id == administrador["id"]:
            raise ConflitoError("Você não pode desativar o seu próprio usuário")
        alteracoes["ativo"] = bool(dados["ativo"])

    if "vinculo" in dados and dados["vinculo"] != usuario["vinculo"]:
        if dados["vinculo"] is not None and dados["vinculo"] not in VINCULOS:
            raise ValueError("vínculo inválido")
        alteracoes["vinculo"] = dados["vinculo"]

    if not alteracoes:
        return usuario

    repository.atualizar_usuario(usuario_id, **alteracoes)

    if "papel" in alteracoes:
        auditoria.registrar(
            auditoria.LOG_PAPEL_ALTERADO,
            f"Papel de {_descricao(usuario)} alterado de "
            f"{usuario['papel']} para {alteracoes['papel']}",
            {"usuario_alvo_id": usuario_id, "de": usuario["papel"],
             "para": alteracoes["papel"]},
        )
    outras = {k: v for k, v in alteracoes.items() if k != "papel"}
    if outras:
        auditoria.registrar(
            auditoria.LOG_USUARIO_ALTERADO,
            f"Dados de {_descricao(usuario)} alterados: "
            + ", ".join(f"{k}={v}" for k, v in outras.items()),
            {"usuario_alvo_id": usuario_id, **outras},
        )
    return repository.buscar_usuario_por_id(usuario_id)


def definir_salas_supervisor(usuario_id, dados):
    usuario = _obter_usuario(usuario_id)
    sala_ids = _lista_ids((dados or {}).get("sala_ids"), "sala_ids")
    inexistentes = set(sala_ids) - repository.ids_existentes(Salas, sala_ids)
    if inexistentes:
        raise ValueError(f"Salas inexistentes: {sorted(inexistentes)}")
    repository.definir_salas_do_supervisor(usuario_id, sala_ids)
    auditoria.registrar(
        auditoria.LOG_VINCULO_ALTERADO,
        f"Salas supervisionadas por {_descricao(usuario)} definidas: {sala_ids}",
        {"usuario_alvo_id": usuario_id, "sala_ids": sala_ids},
    )
    return sala_ids


def definir_predios_gerente(usuario_id, dados):
    usuario = _obter_usuario(usuario_id)
    predio_ids = _lista_ids((dados or {}).get("predio_ids"), "predio_ids")
    inexistentes = set(predio_ids) - repository.ids_existentes(Predio, predio_ids)
    if inexistentes:
        raise ValueError(f"Prédios inexistentes: {sorted(inexistentes)}")
    repository.definir_predios_do_gerente(usuario_id, predio_ids)
    auditoria.registrar(
        auditoria.LOG_VINCULO_ALTERADO,
        f"Prédios gerenciados por {_descricao(usuario)} definidos: {predio_ids}",
        {"usuario_alvo_id": usuario_id, "predio_ids": predio_ids},
    )
    return predio_ids


# ============================================================
# Pesquisa de pessoas no SUAP
# ============================================================

def pesquisar_suap(termo, usuario):
    """Pesquisa servidores (nome ou matrícula) e alunos (matrícula) no SUAP."""
    termo = str(termo or "").strip()
    if len(termo) < 3:
        raise ValueError("Informe ao menos 3 caracteres do nome ou da matrícula")

    por_matricula = termo.isdigit() or any(c.isdigit() for c in termo)
    if por_matricula:
        consultas = [
            ("servidores", lambda t: suap_client.pesquisar_servidores(t, matricula=termo)),
            ("alunos", lambda t: suap_client.pesquisar_aluno(t, termo)),
        ]
        avisos = []
    else:
        consultas = [
            ("servidores", lambda t: suap_client.pesquisar_servidores(t, nome=termo)),
        ]
        avisos = ["Alunos só podem ser pesquisados pela matrícula."]

    pessoas = {}
    negadas = 0
    for nome, consulta in consultas:
        try:
            for pessoa in suap_sessao.executar(usuario["id"], consulta):
                pessoas.setdefault(pessoa["matricula"], pessoa)
        except suap_client.SuapSemPermissaoError:
            negadas += 1
            avisos.append(f"Sua conta do SUAP não tem permissão para consultar {nome}.")
    if negadas == len(consultas):
        raise PermissionError("Sua conta do SUAP não tem permissão para estas consultas")

    resultado = sorted(pessoas.values(), key=lambda p: p["nome"] or "")[:LIMITE_PESQUISA_SUAP]
    cadastradas = repository.matriculas_cadastradas([p["matricula"] for p in resultado])
    for pessoa in resultado:
        pessoa["ja_cadastrado"] = pessoa["matricula"] in cadastradas
    return {"dados": resultado, "avisos": avisos}


# ============================================================
# Prédios e salas
# ============================================================

def listar_predios(permitidos=None):
    predios = repository.listar_predios()
    if permitidos is not None:
        predios = [p for p in predios if p["id"] in permitidos]
    return predios


def criar_predio(dados):
    nome = str((dados or {}).get("nome") or "").strip()
    if not nome:
        raise ValueError("nome é obrigatório")
    if any(p["nome"] == nome for p in repository.listar_predios()):
        raise ConflitoError("Já existe um prédio com esse nome")
    predio_id = repository.obter_ou_criar_predio(nome)
    auditoria.registrar(
        auditoria.LOG_CADASTRO, f"Prédio {nome} cadastrado",
        {"predio_id": predio_id},
    )
    return predio_id


def listar_salas():
    return repository.listar_salas_resumo()


# ============================================================
# Logs
# ============================================================

def _data(valor, campo):
    if not valor:
        return None
    try:
        return datetime.fromisoformat(valor)
    except ValueError as erro:
        raise ValueError(f"{campo} deve estar no formato ISO (AAAA-MM-DDTHH:MM)") from erro


def listar_logs(filtros):
    try:
        limite = min(max(int(filtros.get("limite", 100)), 1), 500)
        pagina = max(int(filtros.get("pagina", 1)), 1)
    except ValueError as erro:
        raise ValueError("limite e pagina devem ser números") from erro
    logs, total = repository.listar_logs(
        busca=(filtros.get("busca") or "").strip() or None,
        tipo=filtros.get("tipo") or None,
        inicio=_data(filtros.get("inicio"), "inicio"),
        fim=_data(filtros.get("fim"), "fim"),
        limite=limite,
        deslocamento=(pagina - 1) * limite,
    )
    for log in logs:
        log["criado_em"] = log["criado_em"].isoformat() if log["criado_em"] else None
    return {"dados": logs, "total": total, "pagina": pagina, "limite": limite}


def opcoes():
    return {
        "papeis": list(PAPEIS),
        "vinculos": list(VINCULOS),
        "tipos_log": repository.listar_tipos_log(),
        "papel_administrador": PAPEL_ADMINISTRADOR,
    }

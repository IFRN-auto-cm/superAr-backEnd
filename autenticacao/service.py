"""Regras de login: SUAP, usuários locais de teste e emissão do JWT."""
import logging

from flask_jwt_extended import create_access_token
from werkzeug.security import check_password_hash, generate_password_hash

from administracao import auditoria
from administracao import repository as usuarios_repository
from administracao.models import (
    ORIGEM_LOCAL,
    ORIGEM_SUAP,
    PAPEIS,
    PAPEL_ADMINISTRADOR,
    PAPEL_USUARIO,
)

from . import config, permissoes, suap_client, suap_sessao

logger = logging.getLogger(__name__)


class CredenciaisInvalidasError(Exception):
    """Login recusado (401)."""


class UsuarioDesativadoError(Exception):
    """Usuário existe mas foi desativado (403)."""


def _sem_senha(usuario):
    usuario = dict(usuario)
    usuario.pop("senha_hash", None)
    return usuario


def _login_local(usuario, senha):
    if not config.modo_desenvolvimento():
        raise CredenciaisInvalidasError(
            "Usuários de teste só podem entrar em modo de desenvolvimento"
        )
    if not senha or not usuario.get("senha_hash") or not check_password_hash(
        usuario["senha_hash"], senha
    ):
        raise CredenciaisInvalidasError("Matrícula ou senha inválidas")
    return usuario


def _login_suap(matricula, senha, existente):
    if not senha:
        raise CredenciaisInvalidasError("Senha é obrigatória")
    try:
        tokens = suap_client.autenticar(matricula, senha)
    except suap_client.SuapCredenciaisInvalidasError as erro:
        raise CredenciaisInvalidasError(str(erro)) from erro
    dados = suap_client.obter_meus_dados(tokens["access"], matricula)

    if existente is None:
        existente = usuarios_repository.buscar_usuario_por_matricula(dados["matricula"])

    if existente is None:
        # Todo usuário novo vindo do SUAP entra como usuário comum.
        novo_id = usuarios_repository.inserir_usuario(
            papel=PAPEL_USUARIO, origem=ORIGEM_SUAP, **dados,
        )
        auditoria.registrar(
            auditoria.LOG_USUARIO_CRIADO,
            f"Usuário {dados['nome']} ({dados['matricula']}) cadastrado "
            "automaticamente no primeiro login pelo SUAP",
            {"matricula": dados["matricula"], "papel": PAPEL_USUARIO},
            usuario_id=novo_id,
        )
        return usuarios_repository.buscar_usuario_por_id(novo_id), tokens

    # Atualiza os dados cadastrais, preservando o papel atribuído.
    usuarios_repository.atualizar_usuario(existente["id"], origem=ORIGEM_SUAP, **{
        chave: valor for chave, valor in dados.items()
        if chave != "matricula" and valor is not None
    })
    return usuarios_repository.buscar_usuario_por_id(existente["id"]), tokens


def _guardar_sessao_suap(usuario, tokens):
    """Guarda os tokens do SUAP de administradores para a pesquisa de pessoas."""
    try:
        if tokens and usuario["papel"] == PAPEL_ADMINISTRADOR:
            suap_sessao.guardar(usuario["id"], tokens)
        else:
            suap_sessao.remover(usuario["id"])
    except Exception:
        logger.exception("Não foi possível guardar a sessão do SUAP")


def login(dados):
    if not isinstance(dados, dict):
        raise ValueError("Corpo da requisição deve ser um JSON")
    matricula = str(dados.get("matricula") or "").strip()
    senha = dados.get("senha") or ""
    if not matricula:
        raise ValueError("matrícula é obrigatória")

    existente = usuarios_repository.buscar_usuario_por_matricula(
        matricula, incluir_senha=True
    )
    if existente is not None and not existente["ativo"]:
        raise UsuarioDesativadoError("Usuário desativado")

    tokens_suap = None
    if existente is not None and existente["origem"] == ORIGEM_LOCAL:
        usuario = _login_local(existente, senha)
        modo = "local"
    elif existente is not None and not senha and config.login_suap_sem_senha():
        usuario = existente
        modo = "desenvolvimento_sem_senha"
    else:
        usuario, tokens_suap = _login_suap(matricula, senha, existente)
        modo = "suap"

    if not usuario["ativo"]:
        raise UsuarioDesativadoError("Usuário desativado")

    usuarios_repository.registrar_login(usuario["id"])
    _guardar_sessao_suap(usuario, tokens_suap)
    auditoria.registrar(
        auditoria.LOG_LOGIN,
        f"Login de {usuario['nome']} ({usuario['matricula']})",
        {"modo": modo},
        usuario_id=usuario["id"],
    )
    token = create_access_token(
        identity=str(usuario["id"]),
        additional_claims={"papel": usuario["papel"]},
    )
    return {"token": token, "usuario": perfil(_sem_senha(usuario))}


def perfil(usuario):
    """Dados do usuário com o escopo de salas/prédios que ele alcança."""
    salas = permissoes.salas_permitidas(usuario)
    predios = permissoes.predios_permitidos(usuario)
    return {
        "id": usuario["id"],
        "matricula": usuario["matricula"],
        "nome": usuario["nome"],
        "email": usuario.get("email"),
        "foto_url": usuario.get("foto_url"),
        "vinculo": usuario.get("vinculo"),
        "papel": usuario["papel"],
        "origem": usuario.get("origem"),
        "acesso_total": salas is None,
        "salas": sorted(salas) if salas is not None else None,
        "predios": sorted(predios) if predios is not None else None,
    }


def configuracao_publica():
    return {
        "modo_desenvolvimento": config.modo_desenvolvimento(),
        "login_suap_sem_senha": config.login_suap_sem_senha(),
    }


def criar_usuario_local(matricula, nome, senha, papel):
    if papel not in PAPEIS:
        raise ValueError(f"papel inválido; use um de: {', '.join(PAPEIS)}")
    if usuarios_repository.buscar_usuario_por_matricula(matricula):
        raise ValueError("Já existe um usuário com essa matrícula")
    return usuarios_repository.inserir_usuario(
        matricula=matricula,
        nome=nome,
        papel=papel,
        origem=ORIGEM_LOCAL,
        senha_hash=generate_password_hash(senha),
    )
